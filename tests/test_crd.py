"""The CRD-style "is prior authorization needed?" check (crd.py) with the FHIR server replaced: the insurer on the
patient's newest claim, the rules and their order, and the CDS Hooks reply. Needs the venv."""
import copy
import importlib.util
import json
import tempfile
import unittest
import urllib.parse
from datetime import date
from pathlib import Path
from unittest import mock

READY = importlib.util.find_spec("mcp")
SR = {"resourceType": "ServiceRequest", "id": "r1", "status": "active", "intent": "order",
      "subject": {"reference": "Patient/p1"}, "authoredOn": "2026-12-01",
      "code": {"coding": [{"system": "http://www.ama-assn.org/go/cpt", "code": "72148"}]}}


@unittest.skipUnless(READY, "needs the venv")
class CrdTests(unittest.TestCase):
    def setUp(self):
        from pa_packet import crd
        self.crd, self.asked = crd, []

    def claims(self, payer):
        """The FHIR server, with one claim from payer (None: no claims), recording each search."""
        def get(path):
            self.asked.append(path)
            return {"resourceType": "Bundle", "entry": [{"resource": {
                "resourceType": "ExplanationOfBenefit", "created": "2026-01-27T22:33:05+00:00",
                "insurer": {"display": payer}}}] if payer else []}
        return mock.patch.object(self.crd.mcp_server, "_get", get)

    def test_the_insurer_is_on_the_newest_claim_before_the_request(self):
        with self.claims("Blue Cross Blue Shield"):
            self.assertEqual(self.crd.insurer(SR), ("Blue Cross Blue Shield", "2026-01-27"))
        path, query = self.asked[0].split("?")
        q = dict(urllib.parse.parse_qsl(query))
        self.assertEqual(path, "ExplanationOfBenefit")
        self.assertEqual((q["patient"], q["created"], q["_sort"], q["_count"]), ("Patient/p1", "le2026-12-01", "-created", "1"))

    def test_self_pay_needs_none_an_insurer_needs_one_and_no_claims_is_unknown(self):
        for payer, needed in (("NO_INSURANCE", "no"), ("Aetna", "yes"), (None, "unknown")):
            with self.subTest(payer), self.claims(payer):
                r = self.crd.check(SR, "72148")
                self.assertEqual((r["pa_needed"], r["payer"], r["cpt"]), (needed, payer, "72148"))
                self.assertTrue(r["why"])
        with self.claims("Aetna"):
            self.assertIn("Demo", self.crd.check(SR, "72148")["source"])  # the shipped rules say they are made up

    def test_the_first_matching_rule_wins_and_bad_rules_are_refused(self):
        rules = Path(tempfile.mkdtemp()) / "rules.json"
        rules.write_text(json.dumps({"rules": [
            {"payer": "Aetna", "cpt": "73721", "pa_needed": "no", "why": "not on its list", "source": "test"},
            {"payer": "Aetna", "cpt": "*", "pa_needed": "yes", "why": "on its list", "source": "test",
             "reviewed_by": "A review company"}]}))
        with mock.patch.object(self.crd, "RULES", rules), self.claims("Aetna"):
            self.assertEqual(self.crd.check(SR, "73721")["pa_needed"], "no")
            r = self.crd.check(SR, "72148")
            self.assertEqual((r["pa_needed"], r["reviewed_by"]), ("yes", "A review company"))
        with mock.patch.object(self.crd, "RULES", rules), self.claims("Cigna Health"):
            self.assertEqual(self.crd.check(SR, "72148")["pa_needed"], "unknown")  # no rule for this insurer
        rules.write_text(json.dumps({"rules": [{"payer": "*", "cpt": "*", "pa_needed": "maybe", "why": "x", "source": "x"}]}))
        with mock.patch.object(self.crd, "RULES", rules), self.assertRaisesRegex(ValueError, "pa_needed"):
            self.crd.rules()

    def test_the_shipped_rules_end_with_a_rule_for_every_insurer(self):
        self.assertEqual({k: self.crd.rules()[-1][k] for k in ("payer", "cpt")}, {"payer": "*", "cpt": "*"})

    def test_the_cds_hooks_reply(self):
        canonical = "http://example.org/pa-packet/Questionnaire/72148|1"
        before = copy.deepcopy(SR)
        with self.claims("Aetna"):
            reply = self.crd.cds_hooks(SR, self.crd.check(SR, "72148"), canonical, date(2026, 12, 15))
        card, action = reply["cards"][0], reply["systemActions"][0]
        self.assertEqual((card["summary"], card["indicator"]), ("Prior authorization needed (Aetna)", "info"))
        self.assertLess(len(card["summary"]), 140)
        self.assertEqual((action["type"], action["resource"]["id"]), ("update", "r1"))
        info = {e["url"]: e for e in action["resource"]["extension"][0]["extension"]}
        self.assertEqual(action["resource"]["extension"][0]["url"], self.crd.COVERAGE_INFO)
        self.assertEqual((info["pa-needed"]["valueCode"], info["questionnaire"]["valueCanonical"], info["date"]["valueDate"]),
                         ("auth-needed", canonical, "2026-12-15"))
        self.assertTrue(info["coverage-assertion-id"]["valueString"])
        self.assertEqual(SR, before)  # the order itself is not changed
        with self.claims("NO_INSURANCE"):
            reply = self.crd.cds_hooks(SR, self.crd.check(SR, "72148"), canonical)
        info = {e["url"]: e for e in reply["systemActions"][0]["resource"]["extension"][0]["extension"]}
        self.assertEqual(info["pa-needed"]["valueCode"], "no-auth")
        self.assertNotIn("questionnaire", info)  # nothing to fill in


if __name__ == "__main__":
    unittest.main()
