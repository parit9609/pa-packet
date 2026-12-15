"""Sign-in, roles, user admin, the review rules and the audit log. Needs the venv (pip install -r requirements.txt);
skipped otherwise. Does not need the FHIR server, the built test patients or Claude."""
import base64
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

import testdb

ROOT = Path(__file__).resolve().parent.parent
READY = all(importlib.util.find_spec(m) for m in ("starlette", "mcp", "pyotp"))

ANSWERS = {c: {"status": s, "citations": [f"Encounter/{c}"], "reason": "", "problems": []} for c, s in
           {"pain_duration": "met", "conservative_care": "met", "recent_evaluation": "met", "red_flag": "not_met"}.items()}
PATIENT = "Patient/8256422f-56a7-3d75-3013-a2d650d66fab"  # case c01's patient: a locked test-case patient
PASSWORD = "correct horse 1"


@unittest.skipUnless(READY, "needs the venv")
class WebTests(unittest.TestCase):
    def setUp(self):
        from starlette.testclient import TestClient
        from pa_packet import web
        self.web, tmp = web, Path(tempfile.mkdtemp())
        for p in (mock.patch.object(web, "packet_patient", lambda pid: PATIENT),
                  mock.patch.object(web, "FILE_TEST_PATIENTS", {PATIENT}),  # as output/cases/manifest.json says
                  mock.patch.object(web, "LOGIN_LIMIT", web.RateLimit(20)),  # fresh counts: tests do not add up
                  mock.patch.object(web, "WRITE_LIMIT", web.RateLimit(120))):
            p.start()
            self.addCleanup(p.stop)
        testdb.use(self, tmp / "app.db")
        web.agent.save("t", "c01-mri", json.dumps(
            {"answers": ANSWERS, "decision": "meets_criteria", "created": "2026-01-01T00:00:00+00:00"}))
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

    def test_sign_in_attempts_are_rate_limited_by_address(self):
        with mock.patch.object(self.web, "LOGIN_LIMIT", self.web.RateLimit(3)):
            for name in ("x1", "x2", "x3"):  # three different accounts, so no per-account lock starts
                self.assertEqual(self.login(name, "wrong password").status_code, 401)
            r = self.login()  # right password, but the address used up its attempts
            self.assertEqual(r.status_code, 429)
            self.assertIn("Too many sign-in attempts", r.json()["error"])

    def test_writes_are_rate_limited_per_user(self):
        self.login()
        with mock.patch.object(self.web, "WRITE_LIMIT", self.web.RateLimit(2)):
            codes = [self.review("red_flag", "not_met").status_code for _ in range(3)]
        self.assertNotIn(429, codes[:2])
        self.assertEqual(codes[2], 429)
        self.assertEqual(self.client.get("/api/me").status_code, 200)  # reading is not limited

    def test_rate_limit_window_starts_again(self):
        limit = self.web.RateLimit(1, window=60)
        with mock.patch.object(self.web.time, "monotonic", side_effect=[0, 1, 61]):
            self.assertEqual([limit.allow("a"), limit.allow("a"), limit.allow("a")], [True, False, True])

    def test_idle_sessions_end_after_30_minutes(self):
        self.login()
        back = lambda minutes: self.web.query("UPDATE sessions SET last_seen = last_seen - ?", (minutes * 60,))
        back(29)
        self.assertEqual(self.client.get("/api/me").status_code, 200)  # still active, and this counts as activity
        back(29)
        self.assertEqual(self.client.get("/api/me").status_code, 200)  # 58 minutes in, but never 30 idle
        back(31)
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        self.assertEqual(self.client.get("/app", follow_redirects=False).status_code, 303)

    def test_the_session_cookie_is_secure_over_https_only(self):
        from starlette.testclient import TestClient

        def flags(base):
            r = TestClient(self.web.app, base_url=base).post("/api/login", json={"username": "alice", "password": PASSWORD})
            return {f.strip().lower() for f in r.headers["set-cookie"].split(";")[1:]}
        self.assertIn("secure", flags("https://testserver"))
        self.assertNotIn("secure", flags("http://testserver"))  # local http://127.0.0.1 keeps working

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

    @unittest.skipIf(testdb.PG, "SQLite's own history")
    def test_old_accounts_are_not_made_admins(self):
        old = sqlite3.connect(self.web.db.DB.parent / "old.db")
        old.execute("CREATE TABLE users (username TEXT PRIMARY KEY, salt BLOB NOT NULL, hash BLOB NOT NULL)")
        old.execute("INSERT INTO users VALUES ('reviewer', x'00', x'00')")
        old.commit()
        old.close()
        with mock.patch.object(self.web.db, "DB", self.web.db.DB.parent / "old.db"):
            self.web.init_db()
            self.assertEqual(self.web.query("SELECT role, must_change, disabled FROM users"),
                             [{"role": "viewer", "must_change": 0, "disabled": 0}])  # an admin must promote it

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
        self.assertEqual(approval["version"], 2)
        self.assertEqual(save(2).json(), {"cpt": "72148", "version": 3})  # alice writes version 3...
        r = self.client.post("/api/policies/72148/3/approve", json={})
        self.assertEqual(r.status_code, 400)  # ...so she cannot approve it
        self.assertIn("another admin must approve it", r.json()["error"])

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
            self.assertEqual(label("c01-mri", good).status_code, 400)  # these live in eval/cases.json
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
        release, calls, n = threading.Event(), [], len(self.web.evaluation.file_cases())

        def fake_run(name, cases, model, stop=None, progress=None):
            calls.append((name, len(cases)))
            progress(cases[0], {})
            release.wait(5)
            return {"cases_scored": len(cases), "failed": [], "not_run": [c["id"] for c in cases[1:]], "answers": {"accuracy": 0.1}}

        with mock.patch.object(self.web.evaluation, "run", fake_run):
            self.login("sam")
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "all"}).status_code, 403)
            self.login("rita")
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "app"}).status_code, 400)  # none yet
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "x"}).status_code, 400)
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "file"}).status_code, 200)
            self.assertEqual(self.client.post("/api/eval/start", json={"cases": "file"}).status_code, 409)
            running = self.client.get("/api/eval").json()["running"]
            self.assertEqual((running["total"], running["by"]), (n, "rita"))
            self.assertEqual(self.client.post("/api/eval/stop", json={}).status_code, 200)
            release.set()
            for _ in range(50):
                if not self.web.EVAL:
                    break
                time.sleep(0.05)
        self.assertEqual(calls[0][1], n)
        self.assertIsNone(self.client.get("/api/eval").json()["running"])
        finished = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'eval_finished'")[0]["detail"])
        self.assertTrue(finished["stopped"])
        self.assertEqual(len(self.client.get("/api/eval").json()["cases"]), n)

    def order(self, payer):
        """The FHIR server, with packet c01-mri ordered for case c01's patient, whose newest claim is from payer."""
        sr = {"resourceType": "ServiceRequest", "id": "c01-mri", "status": "active", "intent": "order",
              "subject": {"reference": PATIENT}, "authoredOn": "2026-12-01",
              "code": {"coding": [{"system": "http://www.ama-assn.org/go/cpt", "code": "72148"}]}}
        eob = {"resourceType": "Bundle", "entry": [{"resource": {"resourceType": "ExplanationOfBenefit",
                                                                 "created": "2026-01-27", "insurer": {"display": payer}}}]}
        return mock.patch.multiple(self.web.mcp_server, _read=lambda ref: sr, _get=lambda path: eob)

    def test_drafts_are_queued_after_the_coverage_check(self):
        run = lambda body=None: self.client.post("/api/packets/c01-mri/run", json=body or {})  # noqa: E731
        self.login("sam")
        with self.order("Aetna"):
            r = run()
            self.assertEqual((r.status_code, r.json()["queue"]), (200, {"state": "queued", "ahead": 0}))
            self.assertEqual(run().status_code, 409)  # already waiting
        asked = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'run_agent'")[-1]["detail"])
        self.assertEqual((asked["pa_needed"], asked["payer"], asked["model"]), ("yes", "Aetna", "sonnet"))
        self.assertEqual(self.web.jobs.waiting(), {"c01-mri": {"state": "queued", "ahead": 0}})  # in the database
        self.web.query("UPDATE jobs SET state = 'done'")
        with self.order("NO_INSURANCE"):
            r = run()
            self.assertEqual(r.status_code, 409)  # self-pay: a packet would be wasted work...
            self.assertIn("no prior authorization is needed", r.json()["error"])
            self.assertEqual(run({"anyway": True}).status_code, 200)  # ...unless a person says to draft anyway
        asked = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'run_agent'")[-1]["detail"])
        self.assertEqual((asked["pa_needed"], asked["anyway"]), ("no", True))

    def test_fhir_exports(self):
        self.login("val")  # a viewer may download
        q = self.client.get("/api/policies/72148/1/questionnaire")
        self.assertEqual((q.status_code, q.headers["content-type"], q.json()["resourceType"]),
                         (200, "application/fhir+json", "Questionnaire"))
        self.assertIn('attachment; filename="questionnaire-72148-v1.json"', q.headers["content-disposition"])
        self.assertEqual(self.client.get("/api/policies/72148/9/questionnaire").status_code, 404)
        with self.order("Aetna"):
            r = self.client.get("/api/packets/c01-mri/questionnaire-response")
            self.assertEqual((r.status_code, r.json()["status"], r.json()["basedOn"]),
                             (200, "in-progress", [{"reference": "ServiceRequest/c01-mri"}]))
            crd = self.client.get("/api/packets/c01-mri/coverage-check").json()
            self.assertEqual(crd["cards"][0]["summary"], "Prior authorization needed (Aetna)")
        export = self.web.query("SELECT username, detail FROM audit WHERE action = 'export_packet'")
        self.assertEqual((export[0]["username"], json.loads(export[0]["detail"])["draft"]), ("val", self.draft))
        with mock.patch.object(self.web.mcp_server, "_read", lambda ref: None):
            self.assertEqual(self.client.get("/api/packets/c01-mri/questionnaire-response").status_code, 404)

    def test_a_draft_from_the_packet_page_beats_a_newer_evaluation_draft(self):
        draft = json.dumps({"answers": ANSWERS, "decision": "meets_criteria"})
        self.web.agent.save("eval-0", "c01-mri", json.dumps({"error": "usage limit", "error_kind": "claude"}),
                            saved_at="2099-01-04T00:00:00.000000+00:00")  # newest, but Claude failed: never a draft
        self.web.agent.save("eval-1", "c01-mri", draft, saved_at="2099-01-03T00:00:00.000000+00:00")
        self.assertEqual(self.web.current_draft("c01-mri")["run"], "eval-1")  # the newest that Claude finished
        self.web.agent.save("app", "c01-mri", draft, saved_at="2000-01-02T00:00:00.000000+00:00")
        self.assertEqual(self.web.current_draft("c01-mri")["run"], "app")  # older, but asked for on the page
        self.assertEqual(self.web.current_drafts()["c01-mri"]["run"], "app")

    def test_two_step_codes_match_the_standard(self):
        secret = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238's test key
        self.assertEqual(self.web.totp(secret, 59 // 30), "287082")  # its SHA-1 code at 59 s, last 6 digits
        self.assertEqual(self.web.totp(secret, 1111111109 // 30), "081804")

    def test_two_step_codes_valid_expired_and_replayed(self):
        secret, step = base64.b32encode(b"12345678901234567890").decode(), 1111111109 // 30  # RFC 6238's test key
        at = lambda t: mock.patch.object(self.web.time, "time", return_value=t)
        with at(1111111109):
            self.assertEqual(self.web.totp_step(secret, "081804", 0), step)  # valid
            self.assertIsNone(self.web.totp_step(secret, "081804", step))  # replayed: its step is used up
            self.assertIsNone(self.web.totp_step(secret, "81804", 0))  # not 6 digits
        with at(1111111109 + 30):
            self.assertEqual(self.web.totp_step(secret, "081804", 0), step)  # 30 s late still counts, for clock drift
        with at(1111111109 + 90):
            self.assertIsNone(self.web.totp_step(secret, "081804", 0))  # expired

    def test_two_step_sign_in(self):
        web, code = self.web, lambda secret, ahead=0: web.totp(secret, int(time.time()) // 30 + ahead)
        self.login("rita")
        other = dict(self.client.cookies)  # a second session of rita's, signed out when two-step goes on
        self.login("rita")
        self.assertEqual(self.client.post("/api/account/two-step", json={"password": "wrong"}).status_code, 400)
        setup = self.client.post("/api/account/two-step", json={"password": PASSWORD}).json()
        self.assertTrue(setup["uri"].startswith("otpauth://totp/Chartproof%3Arita?secret="))
        confirm = lambda c: self.client.post("/api/account/two-step/confirm", json={"code": c})
        self.assertEqual(confirm("000000" if code(setup["secret"]) != "000000" else "111111").status_code, 400)
        self.assertEqual(confirm(code(setup["secret"])).status_code, 200)
        self.assertTrue(self.client.get("/api/me").json()["two_step"])
        mine = dict(self.client.cookies)
        self.client.cookies.clear()
        self.client.cookies.update(other)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

        sign_in = lambda c=None: self.client.post("/api/login", json={"username": "rita", "password": PASSWORD, "code": c})
        r = sign_in()
        self.assertEqual((r.status_code, r.json()["need_code"]), (401, True))
        self.assertEqual(self.client.get("/api/me").status_code, 401)  # the password alone gives no session
        self.assertEqual(sign_in("12345x").status_code, 401)
        later = code(setup["secret"], 1)  # the confirm code's step is used up; the next one is still in the window
        self.assertEqual(sign_in(later).status_code, 200)
        self.assertEqual(sign_in(later).status_code, 401)  # a code works once
        failures = [json.loads(e["detail"]).get("reason") for e in web.query("SELECT detail FROM audit WHERE action = 'login_failed'")]
        self.assertEqual(failures.count("wrong two-step code"), 2)

        self.client.cookies.update(mine)
        off = lambda pw, c: self.client.post("/api/account/two-step/off", json={"password": pw, "code": c})
        self.assertEqual(off(PASSWORD, "000000").status_code, 400)
        self.login()  # alice, an admin, requires it for rita: rita cannot turn it off, and a reset makes her set it up again
        users = lambda body: self.client.post("/api/users/rita", json=body)
        self.assertEqual(users({"action": "require_two_step"}).status_code, 200)
        self.assertEqual(users({"action": "reset_two_step"}).status_code, 200)
        self.assertEqual(self.client.post("/api/users/alice", json={"action": "reset_two_step"}).status_code, 400)
        listed = {u["username"]: u for u in self.client.get("/api/users").json()["users"]}
        self.assertEqual((listed["rita"]["two_step"], listed["rita"]["two_step_required"]), (0, 1))
        self.assertEqual(self.login("rita").status_code, 200)  # no secret now: the password signs in...
        self.assertEqual(self.client.get("/api/packets").status_code, 403)  # ...but only to set it up
        self.assertEqual(self.client.get("/api/me").status_code, 200)
        setup = self.client.post("/api/account/two-step", json={"password": PASSWORD}).json()
        self.assertEqual(confirm(code(setup["secret"])).status_code, 200)
        self.assertEqual(self.client.get("/api/options").status_code, 200)
        self.assertEqual(off(PASSWORD, code(setup["secret"], 1)).status_code, 403)  # required: stays on
        actions = [e["action"] for e in web.query("SELECT action FROM audit")]
        for a in ("two_step_on", "two_step_required", "two_step_reset"):
            self.assertIn(a, actions)

    def test_error_pages(self):
        from starlette.testclient import TestClient
        r = self.client.get("/no-such-page")
        self.assertEqual(r.status_code, 404)
        self.assertIn("Page not found", r.text)
        self.assertTrue(r.headers["content-type"].startswith("text/html"))
        self.login()
        self.assertEqual(self.client.get("/api/no-such-thing").json(), {"error": "There is no page at this address. Check the link."})
        client = TestClient(self.web.app, raise_server_exceptions=False)
        client.cookies.update(self.client.cookies)
        with mock.patch.object(self.web.backup, "backups", side_effect=RuntimeError("secret detail")):
            r = client.get("/api/backups")
        self.assertEqual(r.status_code, 500)
        self.assertIn("did not expect", r.json()["error"])
        self.assertNotIn("secret detail", r.text)  # the details go to the server's log, not the browser

    def test_backups_page(self):
        tmp = self.web.db.DB.parent / "backups"
        with mock.patch.object(self.web.backup, "DIR", tmp), \
                mock.patch.object(self.web.backup, "record_counts", lambda: {"Patient": 1}), \
                mock.patch.object(self.web.backup, "all_records", lambda t: [{"resourceType": "Patient", "id": "p-1"}]):
            self.login("rita")
            self.assertEqual(self.client.post("/api/backups", json={}).status_code, 403)  # admins only
            self.login()
            made = self.client.post("/api/backups", json={}).json()
            self.assertEqual((made["by"], made["total_records"]), ("alice", 1))
            self.web.log(None, "backup_failed", error="cannot reach the FHIR server")
            listed = self.client.get("/api/backups").json()
            self.assertEqual([b["file"] for b in listed["backups"]], [made["file"]])
            self.assertEqual(listed["last_failure"]["error"], "cannot reach the FHIR server")
        self.assertIn("backup_made", [e["action"] for e in self.web.query("SELECT action FROM audit")])

    def test_daily_backup_runs_when_the_newest_is_a_day_old_and_logs_failures(self):
        stop, made = threading.Event(), []
        stop.wait = lambda seconds: stop.set()  # one round of the hourly loop
        for age, make in ((None, lambda db, by: made.append(by) or {"file": "b.zip", "total_records": 3}),
                          (2 * 86400, mock.Mock(side_effect=self.web.mcp_server.ToolError("cannot reach the FHIR server"))),
                          (3600, mock.Mock(side_effect=AssertionError("a backup an hour old is new enough")))):
            stop.clear()
            with mock.patch.object(self.web.backup, "age", lambda age=age: age), mock.patch.object(self.web.backup, "make", make):
                self.web.auto_backup(stop)
        self.assertEqual(made, ["automatic"])
        logged = {e["action"]: json.loads(e["detail"]) for e in self.web.query("SELECT action, detail FROM audit")}
        self.assertEqual(logged["backup_made"]["by"], "automatic")
        self.assertEqual(logged["backup_failed"]["error"], "cannot reach the FHIR server")

    def test_copy_a_patient_from_the_hospital_test_system(self):
        chart = ({"resourceType": "Patient", "id": "12744580", "name": [{"family": "SMART", "given": ["JOHN"]}]},
                 [{"resourceType": "Condition", "id": "c9", "subject": {"reference": "Patient/12744580"}}])
        sent = []
        with mock.patch.object(self.web.sandbox, "fetch", lambda pid: copy.deepcopy(chart)), \
                mock.patch.object(self.web, "fhir_search", lambda path: []), \
                mock.patch.object(self.web, "fhir_send", lambda method, path, body: sent.append(body)):
            imp = lambda body: self.client.post("/api/test-system/import", json=body)
            self.login("val")
            self.assertEqual(imp({"id": "12744580"}).status_code, 403)
            self.login("sam")
            self.assertEqual(imp({"id": "../x"}).status_code, 400)
            self.assertEqual(self.client.get("/api/test-system/patients?q=1").status_code, 400)
            r = imp({"id": "12744580"}).json()
        self.assertEqual((r["name"], r["kind"]), ("JOHN SMART", "test system"))
        patient, condition = (e["resource"] for e in sent[0]["entry"])
        self.assertEqual(condition["subject"], {"reference": f"Patient/{patient['id']}"})
        detail = json.loads(self.web.query("SELECT detail FROM audit WHERE action = 'import_test_patient'")[0]["detail"])
        self.assertEqual((detail["records"], detail["source"]), (1, "Oracle Health open sandbox Patient/12744580"))
        with mock.patch.object(self.web, "fhir_search", lambda path: [patient]):
            self.assertEqual(self.client.post("/api/test-system/import", json={"id": "12744580"}).status_code, 409)

    def test_audit_log_is_append_only(self):
        self.login()
        with self.assertRaises(testdb.errors()):
            self.web.query("UPDATE audit SET action = 'nothing'")
        with self.assertRaises(testdb.errors()):
            self.web.query("DELETE FROM audit")


if __name__ == "__main__":
    unittest.main()
