"""The DTR-shaped export (dtr.py): a policy as a FHIR Questionnaire and a packet as the QuestionnaireResponse that
answers it. The last test has the FHIR server check both, the response against the questionnaire; it is skipped
when the FHIR server is not running, and deletes the questionnaire it stores."""
import json
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from test_live_fhir import FHIR, fhir_up

from pa_packet import dtr

ROOT = Path(__file__).resolve().parent.parent
POLICY = json.loads((ROOT / "criteria/lumbar_mri_sample.json").read_text(encoding="utf-8"))
VERSION = {"version": 1, "status": "approved", "created_at": "2026-12-10T00:00:00+00:00",
           "approved_at": "2026-12-10T00:00:00+00:00", "policy": POLICY}
DRAFT = {"id": "d1", "model": "sonnet", "created": "2026-12-11T10:00:00+00:00", "answers": {
    "pain_duration": {"status": "met", "citations": ["Condition/lbp", "Condition/made-up"], "reason": "8 weeks",
                      "problems": ["cited record does not exist: Condition/made-up"]},
    "conservative_care": {"status": "not_met", "citations": ["Procedure/pt"], "reason": "no therapy", "problems": []},
    "recent_evaluation": {"status": "met", "citations": ["Encounter/e1"], "reason": "seen 10 days ago", "problems": []}}}
REVIEWED = {"answers": {"conservative_care": {"status": "met", "note": "therapy in the scanned note", "by": "rita",
                                              "at": "2026-12-12T09:00:00+00:00"}}, "decision": None}
APPROVED = REVIEWED | {"decision": {"action": "approve_packet", "by": "alice", "at": "2026-12-12T10:00:00+00:00",
                                    "outcome": "meets_criteria", "note": ""}}


def items(resource):
    """{linkId: item} for every item at any depth, including those under answers."""
    out = {}
    for i in resource.get("item", []):
        out[i["linkId"]] = i
        out |= items(i)
    return out


class DtrTests(unittest.TestCase):
    def test_a_policy_becomes_a_questionnaire(self):
        q = dtr.questionnaire(VERSION)
        self.assertEqual((q["url"], q["version"], q["status"], q["name"]),
                         ("http://example.org/pa-packet/Questionnaire/72148", "1", "active", "PAPacket72148"))
        self.assertEqual([i["linkId"] for i in q["item"]],
                         ["pain_duration", "conservative_care", "recent_evaluation", "red_flag", "outcome"])
        found = items(q)
        self.assertEqual([o["valueCoding"]["code"] for o in found["red_flag.answer"]["answerOption"]],
                         ["met", "not_met", "insufficient"])
        self.assertEqual((found["red_flag.evidence"]["type"], found["red_flag.evidence"]["repeats"]), ("reference", True))
        red_flag = next(c for c in POLICY["criteria"] if c["id"] == "red_flag")
        self.assertIn(red_flag["met"], found["red_flag.guide"]["text"])  # the policy's own words
        self.assertIn(red_flag["red_flags"][0], found["red_flag.guide"]["text"])
        self.assertIn(POLICY["approve_if"], found["outcome"]["text"])
        self.assertEqual(dtr.questionnaire(VERSION | {"status": "draft"})["status"], "draft")
        self.assertEqual(dtr.questionnaire(VERSION | {"status": "discarded"})["status"], "retired")

    def test_a_packet_becomes_a_questionnaire_response(self):
        r = dtr.response("c01-mri", POLICY | {"version": 1}, DRAFT, REVIEWED, "Patient/p1")
        self.assertEqual((r["questionnaire"], r["status"], r["subject"], r["basedOn"]),
                         ("http://example.org/pa-packet/Questionnaire/72148|1", "in-progress", {"reference": "Patient/p1"},
                          [{"reference": "ServiceRequest/c01-mri"}]))
        found = items(r)
        answer = lambda c: found[f"{c}.answer"]["answer"][0]["valueCoding"]["code"]  # noqa: E731
        self.assertEqual([answer(c) for c in ("pain_duration", "conservative_care", "recent_evaluation", "red_flag")],
                         ["insufficient",  # a failed citation counts as insufficient, as in the decision
                          "met",  # the reviewer's answer wins
                          "met", "insufficient"])  # red_flag: Claude gave no answer
        self.assertEqual([a["valueReference"]["reference"] for a in found["pain_duration.evidence"]["answer"]],
                         ["Condition/lbp"])  # the made-up record is left out
        self.assertEqual(found["conservative_care.reason"]["answer"][0]["valueString"],
                         "no therapy Reviewer rita: therapy in the scanned note")
        self.assertNotIn("red_flag.evidence", found)
        self.assertEqual(found["outcome"]["answer"][0]["valueCoding"]["code"], "needs_more_information")
        self.assertEqual((r["authored"], r["author"]["display"]), ("2026-12-11T10:00:00+00:00", "Drafted by sonnet, reviewed by rita"))

        r = dtr.response("c01-mri", POLICY | {"version": 1}, DRAFT, APPROVED, "Patient/p1")
        self.assertEqual((r["status"], r["authored"]), ("completed", "2026-12-12T10:00:00+00:00"))
        self.assertEqual(items(r)["outcome"]["answer"][0]["valueCoding"]["code"], "meets_criteria")  # as decided
        self.assertEqual(r["author"]["display"], "Drafted by sonnet, reviewed by alice, rita")

    @unittest.skipUnless(fhir_up(), "needs the FHIR server")
    def test_the_fhir_server_finds_no_errors(self):
        def call(method, path, body=None):
            req = urllib.request.Request(f"{FHIR}/{path}", data=json.dumps(body).encode() if body else None,
                                         method=method, headers={"Content-Type": "application/fhir+json",
                                                                 "Accept": "application/fhir+json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as err:  # $validate answers 412 with the errors
                return json.loads(err.read() or b"{}")

        for name in ("lumbar_mri_sample", "knee_mri_sample"):
            policy = json.loads((ROOT / f"criteria/{name}.json").read_text(encoding="utf-8"))
            q = dtr.questionnaire(VERSION | {"policy": policy})
            first, second = (c["id"] for c in policy["criteria"][:2])
            draft = DRAFT | {"answers": {first: DRAFT["answers"]["pain_duration"],
                                         second: DRAFT["answers"]["conservative_care"]}}
            review = APPROVED | {"answers": {second: REVIEWED["answers"]["conservative_care"]}}
            r = dtr.response("c01-mri", policy | {"version": 1}, draft, review, "Patient/p1")
            call("PUT", f"Questionnaire/{q['id']}", q)  # so the response is checked against it
            try:
                for resource in (q, r):
                    issues = call("POST", f"{resource['resourceType']}/$validate", resource).get("issue", [])
                    with self.subTest(name, resource=resource["resourceType"]):
                        self.assertEqual([i["diagnostics"] for i in issues if i["severity"] in ("error", "fatal")], [])
                        self.assertFalse([i for i in issues if "could not be resolved" in i.get("diagnostics", "")])
            finally:
                call("DELETE", f"Questionnaire/{q['id']}")


if __name__ == "__main__":
    unittest.main()
