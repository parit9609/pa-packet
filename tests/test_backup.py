"""Backups: what goes in, how records go back to the FHIR server, that a restore puts the database back, and that the
files the app kept before its tables are copied in. The FHIR server is faked here; a restore into a real one is
checked by hand (see the README). Needs the venv."""
import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import testdb

READY = importlib.util.find_spec("starlette") and importlib.util.find_spec("mcp")


@unittest.skipUnless(READY, "needs the venv")
class BackupTests(unittest.TestCase):
    def setUp(self):
        from pa_packet import agent, backup, db, evaluation, policies, web
        self.backup, self.web, self.tmp = backup, web, Path(tempfile.mkdtemp())
        self.agent, self.evaluation, self.policies = agent, evaluation, policies
        for p in (mock.patch.object(backup, "DIR", self.tmp / "backups"), mock.patch.object(backup, "OLD", self.tmp / "old")):
            p.start()
            self.addCleanup(p.stop)
        testdb.use(self, self.tmp / "app.db")
        self.db = db.DATABASE_URL or db.DB  # what the app passes

    def test_each_patient_goes_back_in_one_batch(self):
        org = {"resourceType": "Organization", "id": "1000"}
        patient = {"resourceType": "Patient", "id": "p1", "managingOrganization": {"reference": "Organization/1000"}}
        visit = {"resourceType": "Encounter", "id": "e1", "subject": {"reference": "Patient/p1"},
                 "reasonReference": [{"reference": "Condition/c1"}]}
        condition = {"resourceType": "Condition", "id": "c1", "subject": {"reference": "Patient/p1"},
                     "encounter": {"reference": "Encounter/e1"}}  # the two point at each other
        other = {"resourceType": "Claim", "id": "x", "patient": {"reference": "Patient/p2"}}
        self.assertEqual(self.backup.batches([org, patient, visit, condition, other]),
                         [[org], [patient, visit, condition], [other]])

    def test_a_batch_that_waits_for_another_is_tried_again(self):
        done = set()

        def send(method, path, bundle):  # a fake server that refuses a reference to a record it does not have
            ids = {e["request"]["url"] for e in bundle["entry"]}
            for e in bundle["entry"]:
                ref = e["resource"].get("subject", {}).get("reference")
                if ref and ref not in done | ids:
                    raise self.backup.mcp_server.ToolError(f"{ref} not found")
            done.update(ids)

        early = [{"resourceType": "Condition", "id": "c1", "subject": {"reference": "Patient/p9"}}]
        late = [{"resourceType": "Patient", "id": "p9"}]
        self.assertEqual(self.backup.put_all([early, late], send), 2)
        with self.assertRaisesRegex(self.backup.BackupError, "1 records could not be restored.*Patient/nobody"):
            self.backup.put_all([[{"resourceType": "Condition", "id": "c2", "subject": {"reference": "Patient/nobody"}}]], send)

    def test_backup_and_restore(self):
        lumbar = self.policies.active("72148")  # the shipped policy is version 1
        self.evaluation.save_app_case({"id": "r-1", "request": "ServiceRequest/r-1"})
        self.agent.save("app", "r-1", '{"decision": "meets_criteria"}')
        self.evaluation.save_score("eval-1", {"run": "eval-1", "model": "sonnet"})
        self.web.log("alice", "login")
        chart = [{"resourceType": "Patient", "id": "p-1"}, {"resourceType": "Condition", "id": "c-1",
                                                           "subject": {"reference": "Patient/p-1"}}]
        with mock.patch.object(self.backup, "record_counts", lambda: {"Condition": 1, "Patient": 1}), \
                mock.patch.object(self.backup, "all_records", lambda t: [r for r in chart if r["resourceType"] == t]):
            made = self.backup.make(self.db, "alice")
            self.assertEqual((made["total_records"], made["records"]), (2, {"Condition": 1, "Patient": 1}))

            # things go wrong after the backup: a policy draft, a removed test case, a changed draft, a new audit entry
            self.policies.save_draft(lumbar, "rita", 1)
            self.evaluation.remove_app_case("r-1")
            self.agent.save("app", "r-1", '{"decision": "does_not_meet"}')
            self.web.log("alice", "logout")
            sent = []
            with mock.patch.object(self.web, "fhir_send", lambda method, path, body: sent.append(body)):
                result = self.backup.restore(self.backup.DIR / made["file"], self.db)
        self.assertEqual([v["version"] for v in self.policies.versions("72148")], [1])
        self.assertEqual([c["id"] for c in self.evaluation.app_cases()], ["r-1"])
        self.assertEqual(self.agent.saved("app", "r-1"), {"decision": "meets_criteria"})
        self.assertEqual([r["run"] for r in self.evaluation.runs()], ["eval-1"])
        self.assertEqual([e["action"] for e in self.web.query("SELECT action FROM audit")], ["login"])
        with self.assertRaises(testdb.errors()):  # still append-only after the restore
            self.web.query("DELETE FROM audit")
        self.assertEqual([[e["request"]["url"] for e in b["entry"]] for b in sent], [["Patient/p-1", "Condition/c-1"]])
        self.assertEqual(result["records"], 2)
        with zipfile.ZipFile(self.backup.DIR / result["safety_backup"]) as z:  # what was there before the restore
            self.assertIn("app/app.pgdump" if testdb.PG else "app/app.db", z.namelist())

    def old_files(self):
        """Files as the app kept them in output/ before its tables: {path: bytes}."""
        lumbar = json.loads((Path(__file__).resolve().parent.parent / "criteria/lumbar_mri_sample.json").read_text())
        draft = lumbar | {"service": "Edited lumbar MRI (CPT 72148)"}
        return {
            "policies/72148/v2.json": json.dumps({"version": 2, "status": "draft", "authors": ["rita"],
                                                  "created_at": "2026-12-01T00:00:00+00:00", "policy": draft}).encode(),
            "runs/app/r-1.json": b'{\r\n "decision": "meets_criteria",\r\n "model": "sonnet"\r\n}',
            "runs/eval-1/r-1.json": b'{"decision": "does_not_meet", "model": "sonnet"}',
            "runs/eval-1/score.json": b'{"run": "eval-1", "model": "sonnet"}',
            "test_cases.json": json.dumps({"cases": [{"id": "r-2", "request": "ServiceRequest/r-2"},
                                                     {"id": "r-1", "request": "ServiceRequest/r-1"}]}).encode()}

    def test_the_old_files_are_copied_in_once_and_left_alone(self):
        for name, raw in self.old_files().items():
            (self.tmp / "old" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / "old" / name).write_bytes(raw)
        self.assertEqual(self.backup.import_old_files(),
                         {"policy_versions": 1, "drafts": 2, "eval_runs": 1, "test_cases": 2})
        self.assertEqual([(v["version"], v["status"]) for v in self.policies.versions("72148")],
                         [(1, "approved"), (2, "draft")])
        self.assertEqual(self.web.current_draft("r-1")["decision"], "meets_criteria")  # the packet page's run wins
        raw = self.old_files()["runs/app/r-1.json"]  # the draft keeps the ID its reviews were logged under
        self.assertEqual(self.web.current_draft("r-1")["id"], hashlib.sha256(raw).hexdigest()[:12])
        self.assertEqual([c["id"] for c in self.evaluation.app_cases()], ["r-2", "r-1"])  # in the file's order
        self.assertEqual([r["run"] for r in self.evaluation.runs()], ["eval-1"])
        self.evaluation.remove_app_case("r-2")
        self.assertIsNone(self.backup.import_old_files())  # once: a removed case does not come back
        self.assertEqual([c["id"] for c in self.evaluation.app_cases()], ["r-1"])
        self.assertTrue((self.tmp / "old" / "test_cases.json").exists())
        with self.assertRaisesRegex(self.backup.BackupError, "runs/x/r-9.json could not be read"):
            self.backup.import_old({"runs/x/r-9.json": (b"{not json", 0)})

    def test_a_backup_from_before_the_tables_puts_its_files_into_them(self):
        with mock.patch.object(self.backup, "record_counts", dict):
            made = self.backup.DIR / self.backup.make(self.db, "alice")["file"]
        with zipfile.ZipFile(made, "a") as z:  # the database dump plus the files an old backup held
            for name, raw in self.old_files().items():
                z.writestr(f"app/{name}", raw)
        self.evaluation.save_app_case({"id": "x-9", "request": "ServiceRequest/x-9"})  # made after that backup
        self.agent.save("app", "x-9", '{"decision": "meets_criteria"}')
        with mock.patch.object(self.backup, "record_counts", dict):
            self.backup.restore(made, self.db)
        self.assertEqual([c["id"] for c in self.evaluation.app_cases()], ["r-2", "r-1"])
        self.assertIsNone(self.web.current_draft("x-9"))
        self.assertEqual([v["version"] for v in self.policies.versions("72148")], [1, 2])
        imported = self.web.query("SELECT detail FROM audit WHERE action = 'files_imported'")
        self.assertEqual(json.loads(imported[0]["detail"])["backup"], made.name)
        self.assertIsNone(self.backup.import_old_files())  # output/'s files are not mixed in at the next start

    def test_a_zip_that_is_not_a_backup_is_refused(self):
        bad = self.tmp / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("backup.json", "{}")
            z.writestr("app/../../evil.py", "print('x')")
        with self.assertRaisesRegex(self.backup.BackupError, "Not a Chartproof backup"):
            self.backup.restore(bad, self.db)
        self.assertFalse((self.tmp / "backups").exists())  # refused before anything was written

    def test_a_backup_from_the_other_database_is_refused(self):
        other = "app.db" if testdb.PG else "app.pgdump"
        bad = self.tmp / "other.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("backup.json", "{}")
            z.writestr(f"app/{other}", "x")
        with self.assertRaisesRegex(self.backup.BackupError, f"in {other}, from the"):
            self.backup.restore(bad, self.db)
        self.assertFalse((self.tmp / "backups").exists())

    def test_only_the_newest_are_kept(self):
        with mock.patch.object(self.backup, "KEEP", 2), mock.patch.object(self.backup, "record_counts", dict):
            self.backup.DIR.mkdir()
            for day, stamp in enumerate(("20260101-000000", "20260102-000000")):
                made = self.backup.DIR / f"backup-{stamp}.zip"
                with zipfile.ZipFile(made, "w") as z:
                    z.writestr("backup.json", "{}")
                os.utime(made, (1767225600 + day * 86400,) * 2)  # made on those days
            newest = self.backup.make(self.db, "automatic")["file"]
            self.assertEqual(sorted(p.name for p in self.backup.DIR.iterdir()), ["backup-20260102-000000.zip", newest])
            self.assertLess(self.backup.age(), 60)


if __name__ == "__main__":
    unittest.main()
