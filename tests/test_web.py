"""Sign-in, roles, user admin, the review rules and the audit log. Needs the venv (pip install -r requirements.txt)
and the built cases (output/cases/manifest.json); skipped otherwise. Does not need the FHIR server or Claude."""
import importlib.util
import json
import sqlite3
import tempfile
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
                  mock.patch.object(web, "packet_patient", lambda pid: PATIENT)):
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

    def test_audit_log_is_append_only(self):
        self.login()
        with self.assertRaises(sqlite3.DatabaseError):
            self.web.query("UPDATE audit SET action = 'nothing'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.web.query("DELETE FROM audit")


if __name__ == "__main__":
    unittest.main()
