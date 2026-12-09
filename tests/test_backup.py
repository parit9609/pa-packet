"""Backups: what goes in, how records go back to the FHIR server, and that a restore puts every file back. The FHIR
server is faked here; a restore into a real one is checked by hand (see the README). Needs the venv."""
import importlib.util
import json
import os
import sqlite3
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
        from pa_packet import backup, web
        self.backup, self.web, self.tmp = backup, web, Path(tempfile.mkdtemp())
        for p in (mock.patch.object(backup, "DIR", self.tmp / "backups"),
                  mock.patch.object(backup.policies, "DIR", self.tmp / "policies"),
                  mock.patch.object(backup.agent, "RUNS", self.tmp / "runs"),
                  mock.patch.object(backup.evaluation, "APP", self.tmp / "test_cases.json")):
            p.start()
            self.addCleanup(p.stop)
        testdb.use(self, web, self.tmp / "app.db")
        self.db = web.DATABASE_URL or web.DB  # what the app passes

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
        policy = self.tmp / "policies" / "72148" / "v1.json"
        policy.parent.mkdir(parents=True)
        policy.write_text('{"version": 1}')
        (self.tmp / "test_cases.json").write_text('[{"id": "r-1"}]')
        (self.tmp / "runs" / "app").mkdir(parents=True)
        (self.tmp / "runs" / "app" / "r-1.json").write_text('{"decision": "meets_criteria"}')
        self.web.log("alice", "login")
        chart = [{"resourceType": "Patient", "id": "p-1"}, {"resourceType": "Condition", "id": "c-1",
                                                           "subject": {"reference": "Patient/p-1"}}]
        with mock.patch.object(self.backup, "record_counts", lambda: {"Condition": 1, "Patient": 1}), \
                mock.patch.object(self.backup, "all_records", lambda t: [r for r in chart if r["resourceType"] == t]):
            made = self.backup.make(self.db, "alice")
            self.assertEqual((made["total_records"], made["records"]), (2, {"Condition": 1, "Patient": 1}))

            # things go wrong after the backup: a policy draft, a changed test case, a lost run, a new audit entry
            (policy.parent / "v2.json").write_text('{"version": 2}')
            (self.tmp / "test_cases.json").write_text("[]")
            (self.tmp / "runs" / "app" / "r-1.json").unlink()
            self.web.log("alice", "logout")
            sent = []
            with mock.patch.object(self.web, "fhir_send", lambda method, path, body: sent.append(body)):
                result = self.backup.restore(self.backup.DIR / made["file"], self.db)
        self.assertEqual(sorted(p.name for p in policy.parent.iterdir()), ["v1.json"])
        self.assertEqual(json.loads((self.tmp / "test_cases.json").read_text()), [{"id": "r-1"}])
        self.assertTrue((self.tmp / "runs" / "app" / "r-1.json").exists())
        self.assertEqual([e["action"] for e in self.web.query("SELECT action FROM audit")], ["login"])
        with self.assertRaises((sqlite3.DatabaseError, self.web.psycopg.Error)):  # still append-only after the restore
            self.web.query("DELETE FROM audit")
        self.assertEqual([[e["request"]["url"] for e in b["entry"]] for b in sent], [["Patient/p-1", "Condition/c-1"]])
        self.assertEqual(result["records"], 2)
        with zipfile.ZipFile(self.backup.DIR / result["safety_backup"]) as z:  # what was there before the restore
            self.assertIn("app/policies/72148/v2.json", z.namelist())

    def test_a_zip_that_is_not_a_backup_is_refused(self):
        bad = self.tmp / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("backup.json", "{}")
            z.writestr("app/../../evil.py", "print('x')")
        with self.assertRaisesRegex(self.backup.BackupError, "Not a PA-Packet backup"):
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
