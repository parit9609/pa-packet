"""The MCP tools Claude reads the chart with, against a small fake FHIR server in memory: what each tool returns,
what it refuses, and the citation check. No FHIR server, Docker or Claude needed (tests/test_live_fhir.py and
scripts/check_mcp_server.py run them against the real one). Needs the venv."""
import asyncio
import base64
import copy
import importlib.util
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

READY = importlib.util.find_spec("mcp")

P1, P2 = {"reference": "Patient/p1"}, {"reference": "Patient/p2"}


def note(rid, subject, text, day):
    return {"resourceType": "DocumentReference", "id": rid, "status": "current", "subject": subject, "date": day,
            "content": [{"attachment": {"contentType": "text/plain", "data": base64.b64encode(text.encode()).decode()}}]}


def chart():
    from pa_packet.records import cc
    return [
        {"resourceType": "Patient", "id": "p1", "gender": "female", "birthDate": "1980-01-01"},
        {"resourceType": "Patient", "id": "p2"},
        {"resourceType": "ServiceRequest", "id": "r1-mri", "status": "active", "intent": "order",
         "code": cc("mri_lumbar"), "subject": P1, "authoredOn": "2026-12-01"},
        {"resourceType": "ServiceRequest", "id": "r1-pt", "status": "active", "intent": "order",
         "code": cc("physical_therapy"), "subject": P1, "authoredOn": "2026-11-01"},  # a referral: no policy
        {"resourceType": "Condition", "id": "lbp", "code": {"text": "Low back pain"}, "subject": P1,
         "onsetDateTime": "2026-10-02"},
        {"resourceType": "Condition", "id": "old", "code": {"text": "Sprain"}, "subject": P1,
         "onsetDateTime": "2020-01-01"},
        {"resourceType": "Condition", "id": "oops", "code": {"text": "Back pain"}, "subject": P1,
         "onsetDateTime": "2026-11-20", "verificationStatus": {"coding": [{"code": "entered-in-error"}]}},
        {"resourceType": "Encounter", "id": "e1", "status": "finished", "class": {"code": "AMB"}, "subject": P1,
         "period": {"start": "2026-11-21T10:00:00-05:00"}},
        note("n1", P1, "Back pain for 8 weeks. No fever.", "2026-11-21T10:20:00-05:00"),
        {"resourceType": "Condition", "id": "c2", "code": {"text": "Low back pain"}, "subject": P2,
         "onsetDateTime": "2026-10-02"},
        note("n2", P2, "Another patient's note.", "2026-11-21"),
    ]


class FakeFhir:
    """Stands in for mcp_server._get: reads by "Type/id", searches by patient, in pages of `page` records."""

    def __init__(self, resources, page=200):
        self.by_ref, self.page = {f"{r['resourceType']}/{r['id']}": r for r in resources}, page

    def __call__(self, path):
        if "?" not in path:
            if path not in self.by_ref:
                raise urllib.error.HTTPError(path, 404, "Not Found", None, None)  # type: ignore[arg-type]
            return copy.deepcopy(self.by_ref[path])
        rtype, query = path.split("?", 1)
        q = urllib.parse.parse_qs(query)
        offset = int(q.get("_offset", ["0"])[0])
        found = [r for r in self.by_ref.values() if r["resourceType"] == rtype
                 and (r.get("subject") or r.get("patient") or {}).get("reference") == q["patient"][0]]
        links = ([{"relation": "next", "url": f"{rtype}?patient={q['patient'][0]}&_offset={offset + self.page}"}]
                 if offset + self.page < len(found) else [])
        return {"entry": [{"resource": copy.deepcopy(r)} for r in found[offset:offset + self.page]], "link": links}


@unittest.skipUnless(READY, "needs the venv")
class McpToolTests(unittest.TestCase):
    def setUp(self):
        from pa_packet import mcp_server
        self.m, self.fhir, self.real_get = mcp_server, FakeFhir(chart()), mcp_server._get
        for p in (mock.patch.object(mcp_server, "_get", self.fhir),
                  mock.patch.object(mcp_server.policies, "DIR", Path(tempfile.mkdtemp()) / "policies")):
            p.start()
            self.addCleanup(p.stop)

    def refused(self, tool, *args, match=""):
        with self.assertRaisesRegex(self.m.ToolError, match):
            getattr(self.m, tool)(*args)

    def test_five_tools_all_read_only(self):
        from mcp import Client

        async def tools():
            async with Client(self.m.server) as c:
                return (await c.list_tools()).tools
        found = asyncio.run(tools())
        self.assertEqual(sorted(t.name for t in found),
                         ["check_answer", "get_policy", "get_request", "read_note", "search_records"])
        self.assertTrue(all(t.annotations and t.annotations.read_only_hint for t in found))

    def test_only_prior_auth_requests_are_served(self):
        self.assertEqual(self.m.get_policy("ServiceRequest/r1-mri")["cpt"], "72148")
        self.refused("get_policy", "ServiceRequest/r1-pt", match="no prior-authorization request")  # a referral
        self.refused("get_request", "Condition/lbp", match="no prior-authorization request")
        self.refused("get_request", "ServiceRequest/nope", match="no prior-authorization request")
        for bad in ("ServiceRequest/../Patient", "ServiceRequest/a b", "http://evil/x", ""):
            self.refused("get_request", bad, match="not a record ID")

    def test_get_request(self):
        r = self.m.get_request("ServiceRequest/r1-mri")
        self.assertEqual((r["request_date"], r["patient"], r["patient_gender"]), ("2026-12-01", "Patient/p1", "female"))
        self.assertEqual(r["record_counts"]["Condition"], 2)  # the one entered in error is not counted
        self.assertEqual(r["record_counts"]["DocumentReference"], 1)  # the other patient's note is not counted

    def test_search_records(self):
        found = self.m.search_records("ServiceRequest/r1-mri", "Condition")
        self.assertEqual([s["id"] for s in found["records"]], ["Condition/lbp", "Condition/old"])  # newest first
        self.assertEqual(found["records"][0]["onset_days_before_request"], 60)
        recent = self.m.search_records("ServiceRequest/r1-mri", "Condition", within_days=90)
        self.assertEqual([s["id"] for s in recent["records"]], ["Condition/lbp"])
        named = self.m.search_records("ServiceRequest/r1-mri", "Condition", name_contains="SPRAIN")
        self.assertEqual([s["id"] for s in named["records"]], ["Condition/old"])
        self.refused("search_records", "ServiceRequest/r1-mri", "Claim", match="resource_type must be one of")

    def test_every_page_is_read_and_long_lists_are_cut(self):
        self.fhir.page = 1  # one record a page: the second Condition is only on page two
        self.assertEqual(self.m.search_records("ServiceRequest/r1-mri", "Condition")["total"], 2)
        with mock.patch.object(self.m, "MAX_RESULTS", 1):
            found = self.m.search_records("ServiceRequest/r1-mri", "Condition")
        self.assertEqual((found["total"], len(found["records"])), (2, 1))
        self.assertIn("narrow with within_days", found["truncated"])

    def test_read_note(self):
        n = self.m.read_note("ServiceRequest/r1-mri", "DocumentReference/n1")
        self.assertEqual(n["text"], "Back pain for 8 weeks. No fever.")
        self.assertNotIn("preview", n)
        self.refused("read_note", "ServiceRequest/r1-mri", "DocumentReference/n2", match="is not a note of Patient/p1")
        self.refused("read_note", "ServiceRequest/r1-mri", "Condition/lbp", match="is not a note of")
        self.refused("read_note", "ServiceRequest/r1-mri", "DocumentReference/gone", match="is not a note of")

    def test_check_answer(self):
        def problems(criterion, status, citations):
            return self.m.check_answer("ServiceRequest/r1-mri", criterion, status, citations)["problems"]
        self.assertEqual(self.m.check_answer("ServiceRequest/r1-mri", "pain_duration", "met",
                                             ["Condition/lbp", "DocumentReference/n1"]), {"ok": True, "problems": []})
        self.assertEqual(problems("pain_duration", "insufficient", []), [])
        self.assertEqual(problems("pain_duration", "met", ["Condition/made-up"]),
                         ["cited record does not exist: Condition/made-up"])
        self.assertEqual(problems("pain_duration", "met", ["Condition/c2"]),
                         ["cited record is not in this patient's records: Condition/c2"])
        self.assertEqual(problems("pain_duration", "met", ["Condition/oops"]),
                         ["cited record was entered in error: Condition/oops"])
        self.assertEqual(problems("red_flag", "not_met", []), ["answer has no citation"])
        self.assertEqual(problems("red_flag", "probably", []), ["unknown status: probably"])
        self.assertEqual(problems("age", "insufficient", []), ["unknown criterion: age"])
        self.assertIn("cited record does not exist: ../etc", problems("pain_duration", "met", ["../etc"]))

    def test_a_server_that_is_down_is_explained(self):
        with mock.patch.object(self.m, "_get", self.real_get), mock.patch.object(self.m, "FHIR", "http://127.0.0.1:9/fhir"):
            self.refused("get_request", "ServiceRequest/r1-mri", match="cannot reach the FHIR server")


if __name__ == "__main__":
    unittest.main()
