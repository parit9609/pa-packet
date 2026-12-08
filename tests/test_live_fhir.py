"""The chart pages against the real FHIR server: create a patient, records and a request in the app, then check
what Claude's tools see. Skipped when the FHIR server is not running (docker compose up -d). Everything it
creates is deleted again at the end."""
import importlib.util
import json
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
FHIR = "http://127.0.0.1:8080/fhir"


def fhir_up():
    try:
        with urllib.request.urlopen(f"{FHIR}/metadata", timeout=3):
            return True
    except OSError:
        return False


READY = importlib.util.find_spec("starlette") and (ROOT / "output/cases/manifest.json").exists() and fhir_up()


@unittest.skipUnless(READY, "needs the venv, the built cases and the FHIR server")
class LiveChartTests(unittest.TestCase):
    def setUp(self):
        from starlette.testclient import TestClient
        from pa_packet import web
        self.web, tmp = web, Path(tempfile.mkdtemp())
        for p in (mock.patch.object(web, "DB", tmp / "app.db"), mock.patch.object(web.agent, "RUNS", tmp / "runs"),
                  mock.patch.object(web.evaluation, "APP", tmp / "test_cases.json")):
            p.start()
            self.addCleanup(p.stop)
        web.init_db()
        web.query("INSERT INTO users (username, salt, hash, role) VALUES ('sam', ?, ?, 'staff')",
                  (b"s" * 16, web.password_hash("correct horse 1", b"s" * 16)))
        self.client = TestClient(web.app)
        self.client.post("/api/login", json={"username": "sam", "password": "correct horse 1"})
        self.created = []
        self.addCleanup(self.delete_created)

    def delete_created(self):
        for ref in reversed(self.created):  # newest first, so nothing still points at what is deleted
            urllib.request.urlopen(urllib.request.Request(f"{FHIR}/{ref}", method="DELETE"), timeout=30).close()

    def post(self, path, body):
        r = self.client.post(path, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def add(self, pid, rtype, form):
        ref = self.post(f"/api/patients/{pid}/records", {"type": rtype, "form": form})["id"]
        self.created.append(ref)
        return ref

    def test_chart_entry_and_entered_in_error(self):
        from pa_packet import mcp_server
        self.assertEqual(self.client.post("/api/patients", json={"given": "A", "family": "B", "gender": "male",
                                                                 "birth_date": "1980-01-01"}).status_code, 400)
        pid = self.post("/api/patients", {"given": "Test", "family": "Chartentry", "gender": "female",
                                          "birth_date": "1975-04-02", "synthetic": True})["id"]
        self.created.append(f"Patient/{pid}")
        lbp = self.add(pid, "Condition", {"code": "low_back_pain", "onset": "2026-09-08", "recorded": "2026-09-08"})
        pt = self.add(pid, "Procedure", {"code": "physical_therapy", "start": "2026-09-22", "end": "2026-11-17",
                                         "reason": lbp})
        visit = self.add(pid, "Encounter", {"date": "2026-11-21", "kind": "symptom_visit", "reason": lbp})
        note = self.add(pid, "DocumentReference", {"date": "2026-11-21", "encounter": visit,
                                                   "text": "Low back pain since September."})
        req = self.add(pid, "ServiceRequest", {"service": "72148", "date": "2026-12-01", "reason": lbp})
        knee = self.add(pid, "ServiceRequest", {"service": "73721", "date": "2026-12-01"})
        self.assertEqual((mcp_server.get_policy(req)["cpt"], mcp_server.get_policy(knee)["cpt"]), ("72148", "73721"))
        bad = self.client.post(f"/api/patients/{pid}/records", json={"type": "Procedure", "form": {
            "code": "physical_therapy", "start": "2026-09-22", "reason": "Condition/someone-else"}})
        self.assertEqual(bad.status_code, 400)

        # an edit is a new version of the same record
        self.post(f"/api/patients/{pid}/records/{note}", {"form": {"date": "2026-11-21", "encounter": visit, "text": "Edited."}})
        self.assertEqual(mcp_server._read(note)["meta"]["versionId"], "2")

        packets = {p["id"]: p for p in self.client.get("/api/packets").json()["packets"]}
        self.assertEqual(packets[req.split("/")[1]]["status"], "no_draft")
        self.assertEqual(packets[knee.split("/")[1]]["cpt"], "73721")
        found = mcp_server.search_records(req, "Procedure")["records"]
        self.assertEqual([r["id"] for r in found], [pt])

        # entered in error: hidden from Claude's tools, flagged if cited, kept in the chart as removed
        self.assertEqual(self.client.post(f"/api/patients/{pid}/records/{pt}/remove", json={}).status_code, 400)
        self.post(f"/api/patients/{pid}/records/{pt}/remove", {"reason": "wrong patient"})
        self.assertEqual(mcp_server.search_records(req, "Procedure")["records"], [])
        problems = mcp_server.check_answer(req, "conservative_care", "met", [pt])["problems"]
        self.assertTrue(any("entered in error" in p for p in problems), problems)
        chart = self.client.get(f"/api/patients/{pid}").json()
        self.assertEqual([r["removed"] for r in chart["sections"]["Procedure"]], [True])
        self.assertEqual(len(chart["requests"]), 2)
        self.assertEqual(self.client.post(f"/api/patients/{pid}/records/{pt}", json={"form": {}}).status_code, 400)

        # a test case: labels are checked against the real records, and the chart is locked while it exists
        labels = {"pain_duration": {"status": "met", "citations": [lbp]}, "conservative_care": {"status": "insufficient"},
                  "recent_evaluation": {"status": "met", "citations": [visit]}, "red_flag": {"status": "insufficient"}}
        bad = labels | {"conservative_care": {"status": "met", "citations": [pt]}}  # entered in error above
        label = lambda expected: self.client.post(f"/api/packets/{req.split('/')[1]}/test-case",
                                                  json={"summary": "PT removed", "expected": expected})
        self.assertEqual(label(labels).status_code, 403)  # staff do not label test cases
        self.web.query("UPDATE users SET role = 'admin' WHERE username = 'sam'")  # the role is read on every request
        self.assertIn("entered in error", label(bad).json()["error"])
        self.assertEqual(label(labels).status_code, 200)
        self.assertTrue(self.client.get(f"/api/patients/{pid}").json()["patient"]["locked"])
        self.assertEqual(self.client.post(f"/api/patients/{pid}/records", json={"type": "Condition", "form": {}}).status_code, 403)
        self.assertEqual(self.client.get(f"/api/packets/{req.split('/')[1]}").json()["test_case"]["summary"], "PT removed")
        self.post(f"/api/packets/{req.split('/')[1]}/test-case/remove", {})
        self.assertFalse(self.client.get(f"/api/patients/{pid}").json()["patient"]["locked"])

        actions = [e["action"] for e in self.web.query("SELECT action FROM audit")]
        for a in ("create_patient", "add_record", "create_request", "edit_record", "remove_record", "label_test_case"):
            self.assertIn(a, actions)
        removal = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'remove_record'")[0]["detail"])
        self.assertEqual(removal["reason"], "wrong patient")


if __name__ == "__main__":
    unittest.main()
