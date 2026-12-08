"""Sign-in, roles, user admin, the review rules and the audit log. Needs the venv (pip install -r requirements.txt)
and the built cases (output/cases/manifest.json); skipped otherwise. Does not need the FHIR server or Claude."""
import copy
import importlib.util
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
READY = importlib.util.find_spec("starlette") and importlib.util.find_spec("mcp") \
    and (ROOT / "output/cases/manifest.json").exists()

ANSWERS = {c: {"status": s, "citations": [f"Encounter/{c}"], "reason": "", "problems": []} for c, s in
           {"pain_duration": "met", "conservative_care": "met", "recent_evaluation": "met", "red_flag": "not_met"}.items()}
PATIENT = "Patient/8256422f-56a7-3d75-3013-a2d650d66fab"  # case c01's patient: a locked test-case patient
PASSWORD = "correct horse 1"


@unittest.skipUnless(READY, "needs the venv and output/cases/manifest.json")
class WebTests(unittest.TestCase):
    def setUp(self):
        from starlette.testclient import TestClient
        from pa_packet import web
        self.web, tmp = web, Path(tempfile.mkdtemp())
        (tmp / "runs" / "t").mkdir(parents=True)
        (tmp / "runs" / "t" / "c01-mri.json").write_text(json.dumps(
            {"answers": ANSWERS, "decision": "meets_criteria", "created": "2026-01-01T00:00:00+00:00"}))
        for p in (mock.patch.object(web, "DB", tmp / "app.db"), mock.patch.object(web.agent, "RUNS", tmp / "runs"),
                  mock.patch.object(web, "packet_patient", lambda pid: PATIENT),
                  mock.patch.object(web.policies, "DIR", tmp / "policies"),
                  mock.patch.object(web.evaluation, "APP", tmp / "test_cases.json")):
            p.start()
            self.addCleanup(p.stop)
        web.init_db()
        for user, role in (("alice", "admin"), ("rita", "reviewer"), ("sam", "staff"), ("val", "viewer")):
            web.query("INSERT INTO users (username, salt, hash, role) VALUES (?, ?, ?, ?)",
                      (user, b"s" * 16, web.password_hash(PASSWORD, b"s" * 16), role))
        self.client = TestClient(web.app)
        self.draft = web.current_draft("c01-mri")["id"]

    def login(self, user="alice", password=PASSWORD):
        return self.client.post("/api/login", json={"username": user, "password": password})

    def review(self, crit, status, note=""):
        return self.client.post("/api/packets/c01-mri/review",
                                json={"draft": self.draft, "criterion": crit, "status": status, "note": note})

    def decide(self, action, note=""):
        return self.client.post("/api/packets/c01-mri/decision", json={"draft": self.draft, "action": action, "note": note})

    def test_sign_in_required_and_wrong_password_rejected(self):
        self.assertEqual(self.client.get("/api/packets/c01-mri").status_code, 401)
        self.assertEqual(self.client.get("/app", follow_redirects=False).status_code, 303)
        self.assertEqual(self.login(password="wrong password").status_code, 401)
        self.assertEqual(self.login().status_code, 200)
        me = self.client.get("/api/me").json()
        self.assertEqual((me["username"], me["role"], me["must_change"]), ("alice", "admin", False))
        self.assertIn("manage_users", me["can"])

    def test_five_failures_lock_the_account_for_a_while(self):
        for _ in range(5):
            self.login(password="wrong password")
        self.assertEqual(self.login().status_code, 429)

    def test_writes_must_be_json(self):
        self.login()
        self.assertEqual(self.client.post("/api/packets/c01-mri/review", data={"criterion": "red_flag"}).status_code, 415)

    def test_review_then_decide(self):
        self.login()
        self.assertEqual(self.review("red_flag", "met").status_code, 400)  # changing Claude's answer needs a reason
        self.assertEqual(self.review("red_flag", "not_met").status_code, 200)
        self.assertEqual(self.decide("approve_packet").status_code, 400)  # not every answer reviewed yet
        for crit in ("pain_duration", "conservative_care"):
            self.review(crit, "met")
        self.assertEqual(self.review("recent_evaluation", "insufficient", "visit was by phone").status_code, 200)
        self.assertEqual(self.client.post("/api/packets/c01-mri/review", json={
            "draft": "stale", "criterion": "red_flag", "status": "met", "note": "x"}).status_code, 409)
        self.assertEqual(self.decide("send_back_packet").status_code, 400)  # sending back needs a note
        self.assertEqual(self.decide("send_back_packet", "need an in-person visit").status_code, 200)
        self.assertEqual(self.decide("approve_packet").status_code, 409)  # already decided
        state = self.web.review_state(self.web.packet_events("c01-mri"), self.web.current_draft("c01-mri"))
        self.assertEqual(state["decision"]["outcome"], "needs_more_information")
        self.assertEqual(state["answers"]["recent_evaluation"]["status"], "insufficient")

    def test_chart_change_after_draft_blocks_approval_and_self_entry_is_labelled(self):
        self.login()
        for crit, a in ANSWERS.items():
            self.review(crit, a["status"])
        self.web.log("alice", "add_record", patient=PATIENT, record="Procedure/x", name="Physical therapy")
        self.assertEqual(self.decide("approve_packet").status_code, 409)  # the draft predates the change
        self.assertEqual(self.decide("send_back_packet", "redraft first").status_code, 200)
        decision = self.web.review_state(self.web.packet_events("c01-mri"), self.web.current_draft("c01-mri"))["decision"]
        self.assertEqual(decision["action"], "send_back_packet")
        last = self.web.query("SELECT detail FROM audit WHERE action = 'send_back_packet'")[-1]
        self.assertTrue(json.loads(last["detail"])["self_entered"])

    def test_roles_are_checked_on_the_server(self):
        self.login("val")  # viewer: reads only
        self.assertEqual(self.client.get("/api/me").json()["can"], [])
        self.assertEqual(self.review("red_flag", "not_met").status_code, 403)
        self.assertEqual(self.client.post("/api/patients", json={}).status_code, 403)
        self.assertEqual(self.client.post("/api/packets/c01-mri/run", json={}).status_code, 403)
        self.assertEqual(self.client.get("/api/users").status_code, 403)
        self.login("sam")  # staff: charts and drafts, no reviews
        self.assertEqual(self.review("red_flag", "not_met").status_code, 403)
        self.assertEqual(self.client.post("/api/users", json={"username": "x1", "role": "admin"}).status_code, 403)
        self.login("rita")  # reviewer: reviews, no chart changes
        self.assertEqual(self.client.post("/api/patients", json={}).status_code, 403)
        self.assertEqual(self.review("red_flag", "not_met").status_code, 200)

    def test_test_case_patients_are_locked(self):
        self.login("sam")
        with mock.patch.object(self.web.mcp_server, "_read", lambda ref: {"resourceType": "Patient", "id": PATIENT[8:]}):
            r = self.client.post(f"/api/patients/{PATIENT[8:]}/records", json={"type": "Condition", "form": {}})
        self.assertEqual(r.status_code, 403)

    def test_new_user_must_choose_a_password_and_disabled_users_cannot_sign_in(self):
        self.login()
        added = self.client.post("/api/users", json={"username": "nina", "role": "staff"}).json()
        self.assertEqual(self.client.post("/api/users", json={"username": "nina", "role": "staff"}).status_code, 409)
        self.assertEqual(self.client.post("/api/users", json={"username": "Bad Name!", "role": "staff"}).status_code, 400)
        self.assertTrue(self.login("nina", added["temp_password"]).json()["must_change"])
        self.assertEqual(self.client.get("/api/packets").status_code, 403)  # new password first
        change = lambda cur, new: self.client.post("/api/account/password", json={"current": cur, "new": new})
        self.assertEqual(change("wrong", "a long new password").status_code, 400)
        self.assertEqual(change(added["temp_password"], "short").status_code, 400)
        self.assertEqual(change(added["temp_password"], "a long new password").status_code, 200)
        self.assertFalse(self.client.get("/api/me").json()["must_change"])
        nina = dict(self.client.cookies)

        self.login()
        users = lambda body, who="nina": self.client.post(f"/api/users/{who}", json=body)
        self.assertEqual(users({"action": "role", "role": "reviewer"}).status_code, 200)
        self.assertEqual(users({"action": "disable"}).status_code, 200)
        self.assertEqual(self.login("nina", "a long new password").status_code, 403)
        self.client.cookies.clear()
        self.client.cookies.update(nina)
        self.assertEqual(self.client.get("/api/me").status_code, 401)  # disabling signed her out

        self.login()
        self.assertEqual(users({"action": "disable"}, "alice").status_code, 400)  # not yourself
        self.assertEqual(users({"action": "role", "role": "viewer"}, "alice").status_code, 400)
        self.assertEqual(users({"action": "enable"}).status_code, 200)
        temp = users({"action": "reset_password"}).json()["temp_password"]
        self.assertTrue(self.login("nina", temp).json()["must_change"])
        actions = [e["action"] for e in self.web.query("SELECT action FROM audit")]
        for a in ("user_added", "password_changed", "role_changed", "user_disabled", "user_enabled", "password_reset"):
            self.assertIn(a, actions)

    def test_old_databases_get_roles(self):
        old = sqlite3.connect(self.web.DB.parent / "old.db")
        old.execute("CREATE TABLE users (username TEXT PRIMARY KEY, salt BLOB NOT NULL, hash BLOB NOT NULL)")
        old.execute("INSERT INTO users VALUES ('reviewer', x'00', x'00')")
        old.commit()
        old.close()
        with mock.patch.object(self.web, "DB", self.web.DB.parent / "old.db"):
            self.web.init_db()
            self.assertEqual(self.web.query("SELECT role, must_change, disabled FROM users"),
                             [{"role": "admin", "must_change": 0, "disabled": 0}])

    def test_policy_roles_versions_and_stale_drafts(self):
        lumbar = json.loads((ROOT / "criteria/lumbar_mri_sample.json").read_text(encoding="utf-8"))
        changed = copy.deepcopy(lumbar)
        changed["criteria"][2]["met"] = "An in-person visit for the back pain 0 to 30 days before the request."
        save = lambda base: self.client.post("/api/policies", json={"policy": changed, "base_version": base})
        self.login("sam")
        self.assertEqual(save(1).status_code, 403)  # staff do not write policies
        self.login("rita")
        self.assertEqual(save(None).status_code, 409)  # a policy for 72148 already exists
        self.assertEqual(save(1).json(), {"cpt": "72148", "version": 2})
        self.assertEqual(self.client.post("/api/policies/72148/2/approve", json={}).status_code, 403)
        self.assertEqual(self.client.post("/api/policies", json={"policy": changed | {"sources": []}}).status_code, 400)
        for crit, a in ANSWERS.items():
            self.review(crit, a["status"])
        self.login()
        self.assertEqual(self.client.post("/api/policies/72148/2/approve", json={}).status_code, 200)
        self.assertEqual(self.client.post("/api/policies/72148/2/approve", json={}).status_code, 409)  # not a draft
        listed = {p["cpt"]: p for p in self.client.get("/api/policies").json()["policies"]}
        self.assertEqual((listed["72148"]["active"], listed["73721"]["active"]), (2, 1))
        self.assertEqual(self.client.get("/api/policies/72148/1").json()["policy"], lumbar)
        self.assertEqual(self.client.get("/api/policies/72148/9").status_code, 404)
        self.assertEqual([s[0] for s in self.client.get("/api/options").json()["services"]], ["72148", "73721"])
        r = self.decide("approve_packet")  # drafted under version 1
        self.assertEqual(r.status_code, 409)
        self.assertIn("Version 2 of the policy", r.json()["error"])
        approval = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'approve_policy'")[0]["detail"])
        self.assertEqual((approval["version"], approval["self_approved"]), (2, False))

    def test_test_cases_are_labelled_checked_and_lock_the_chart(self):
        def read(ref):
            if ref.startswith("ServiceRequest/"):
                return {"resourceType": "ServiceRequest", "id": ref[15:], "authoredOn": "2026-12-01",
                        "code": {"coding": [{"code": "72148"}]}, "subject": {"reference": "Patient/p-1"}}
            return {"resourceType": "Patient", "id": ref[8:]}

        def check(request_id, criterion, status, cites):
            return {"problems": [f"cited record does not exist: {c}" for c in cites if c == "Condition/nope"]}

        label = lambda pid, body: self.client.post(f"/api/packets/{pid}/test-case", json=body)
        good = {"summary": "Classic approval", "expected": {c: {"status": a["status"], "citations": a["citations"]}
                                                            for c, a in ANSWERS.items()}}
        with mock.patch.object(self.web.mcp_server, "_read", read), \
                mock.patch.object(self.web.mcp_server, "check_answer", check):
            self.login("sam")
            self.assertEqual(label("r-1", good).status_code, 403)  # labelling is a reviewer's job
            self.login("rita")
            self.assertEqual(label("c01-mri", good).status_code, 400)  # the 44 live in eval/cases.json
            self.assertEqual(label("r-1", good | {"summary": ""}).status_code, 400)
            missing = copy.deepcopy(good)
            del missing["expected"]["red_flag"]
            self.assertIn("red_flag", label("r-1", missing).json()["error"])
            made_up = copy.deepcopy(good)
            made_up["expected"]["red_flag"]["citations"] = ["Condition/nope"]
            self.assertIn("does not exist", label("r-1", made_up).json()["error"])
            self.assertEqual(label("r-1", good).status_code, 200)
            self.assertEqual(label("r-1", good | {"summary": "Changed"}).status_code, 200)  # relabel, not a copy
            cases = self.web.evaluation.app_cases()
            self.assertEqual([(c["id"], c["summary"], c["policy"]) for c in cases],
                             [("r-1", "Changed", {"cpt": "72148", "version": 1})])
            self.assertIn("Patient/p-1", self.web.locked_patients())
            self.login("sam")
            self.assertEqual(self.client.post("/api/patients/p-1/records", json={"type": "Condition"}).status_code, 403)
            self.login("rita")
            self.assertEqual(self.client.post("/api/packets/r-1/test-case/remove", json={}).status_code, 200)
            self.assertNotIn("Patient/p-1", self.web.locked_patients())
            self.assertEqual(self.client.post("/api/packets/r-1/test-case/remove", json={}).status_code, 404)

    def test_evaluation_runs_from_the_app(self):
        release, calls = threading.Event(), []

        def fake_run(name, cases, model, stop=None, progress=None):
            calls.append((name, len(cases)))
            progress(cases[0], {})
            release.wait(5)
            return {"cases_scored": 1, "not_scored": [c["id"] for c in cases[1:]], "answers": {"accuracy": 1.0}}

        with mock.patch.object(self.web.evaluation, "run", fake_run):
            self.login("sam")
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "all"}).status_code, 403)
            self.login("rita")
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "app"}).status_code, 400)  # none yet
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "x"}).status_code, 400)
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "file"}).status_code, 200)
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "file"}).status_code, 409)
            running = self.client.get("/api/eval").json()["running"]
            self.assertEqual((running["total"], running["by"]), (44, "rita"))
            self.assertEqual(self.client.post("/api/eval/stop", json={}).status_code, 200)
            release.set()
            for _ in range(50):
                if not self.web.EVAL:
                    break
                time.sleep(0.05)
        self.assertEqual(calls[0][1], 44)
        self.assertIsNone(self.client.get("/api/eval").json()["running"])
        finished = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'eval_finished'")[0]["detail"])
        self.assertTrue(finished["stopped"])
        self.assertEqual(len(self.client.get("/api/eval").json()["cases"]), 44)

    def test_a_draft_from_the_packet_page_beats_a_newer_evaluation_draft(self):
        runs = self.web.agent.RUNS
        for run in ("app", "eval-1"):
            (runs / run).mkdir()
            (runs / run / "c01-mri.json").write_text(json.dumps({"answers": ANSWERS, "decision": "meets_criteria"}))
            time.sleep(0.02)  # eval-1 is newer
        self.assertEqual(self.web.current_draft("c01-mri")["run"], "app")
        (runs / "app" / "c01-mri.json").unlink()
        self.assertEqual(self.web.current_draft("c01-mri")["run"], "eval-1")

    def test_audit_log_is_append_only(self):
        self.login()
        with self.assertRaises(sqlite3.DatabaseError):
            self.web.query("UPDATE audit SET action = 'nothing'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.web.query("DELETE FROM audit")


if __name__ == "__main__":
    unittest.main()
