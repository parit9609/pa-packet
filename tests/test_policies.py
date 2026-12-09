"""Coverage policies: the shipped files become version 1, every change is a new version, and only approved
versions are served. Standard library only; no FHIR server or Claude needed."""
import copy
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pa_packet import policies
from pa_packet.policies import PolicyConflict, PolicyError

ROOT = Path(__file__).resolve().parent.parent
KNEE = json.loads((ROOT / "criteria/knee_mri_sample.json").read_text(encoding="utf-8"))


class PolicyTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(policies, "DIR", Path(tempfile.mkdtemp()) / "policies")
        p.start()
        self.addCleanup(p.stop)

    def test_shipped_policies_are_version_1(self):
        for name in ("lumbar_mri_sample", "knee_mri_sample"):
            raw = json.loads((ROOT / f"criteria/{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(policies.validate(raw), raw)  # the shipped text is served unchanged
            self.assertEqual(policies.active(raw["cpt"]), raw | {"version": 1})
        self.assertEqual(sorted(policies.services()), ["72148", "73721"])
        self.assertIsNone(policies.active("70551"))
        self.assertIsNone(policies.active("../../x"))  # the code from a record never leaves the policy folder
        self.assertIsNone(policies.active(None))

    def test_bad_policies_are_refused(self):
        for change, message in [
            ({"cpt": "7372"}, "Procedure code"), ({"sources": []}, "source"),
            ({"sources": [{"name": "x", "url": "javascript:alert(1)"}]}, "http"),
            ({"approve_if": "xray is met AND"}, "Approval rule"),
            ({"approve_if": "xray is met AND mri_done is met"}, "do not exist: mri_done"),
            ({"criteria": KNEE["criteria"] + [KNEE["criteria"][0]]}, "Two questions"),
            ({"criteria": [KNEE["criteria"][0] | {"id": "Bad id"}]}, "Short name"),
            ({"criteria": [KNEE["criteria"][0] | {"met": ""}]}, "xray: when the answer is met is required"),
            ({"criteria": [KNEE["criteria"][0] | {"findings": ["a"], "red_flags": ["b"]}]}, "one list"),
            ({"service": "x" * 161}, "too long"),
        ]:
            with self.subTest(message), self.assertRaisesRegex(PolicyError, message):
                policies.validate(KNEE | change)

    def test_versions_drafts_and_approval(self):
        new = copy.deepcopy(KNEE)
        new["criteria"][0]["met"] = "A knee X-ray 0 to 90 days before the request."
        with self.assertRaises(PolicyConflict):  # must start from the newest version
            policies.save_draft(new, "rita", None)
        self.assertEqual(policies.save_draft(new, "rita", 1)["version"], 2)
        self.assertEqual(policies.active("73721")["version"], 1)  # a draft is never served
        with self.assertRaises(PolicyConflict):  # someone who did not start from the draft
            policies.save_draft(new, "sam", 1)
        policies.save_draft(new, "alice", 2)  # editing the open draft
        self.assertEqual(policies.get("73721", 2)["authors"], ["alice", "rita"])
        policies.approve("73721", 2, "bob")
        self.assertEqual(policies.active("73721")["criteria"][0]["met"], new["criteria"][0]["met"])
        self.assertEqual(policies.get("73721", 1)["status"], "approved")  # old versions stay readable
        with self.assertRaises(PolicyConflict):
            policies.approve("73721", 2, "bob")
        self.assertEqual(policies.save_draft(new, "rita", 2)["version"], 3)
        policies.discard("73721", 3, "rita")
        self.assertEqual(policies.active("73721")["version"], 2)

    def test_the_author_cannot_approve_their_own_draft(self):
        new = copy.deepcopy(KNEE)
        new["criteria"][0]["met"] = "A knee X-ray 0 to 90 days before the request."
        policies.save_draft(new, "alice", 1)  # user A drafts
        with self.assertRaisesRegex(PolicyError, "another admin must approve it"):
            policies.approve("73721", 2, "alice")  # user A cannot approve it
        self.assertEqual((policies.get("73721", 2)["status"], policies.active("73721")["version"]), ("draft", 1))
        self.assertEqual(policies.approve("73721", 2, "bob")["approved_by"], "bob")  # user B can
        self.assertEqual(policies.active("73721")["version"], 2)

    def test_new_service(self):
        shoulder = KNEE | {"cpt": "73221", "service": "MRI shoulder without contrast (CPT 73221)"}
        self.assertEqual(policies.save_draft(shoulder, "rita", None)["version"], 1)
        self.assertIsNone(policies.active("73221"))
        policies.approve("73221", 1, "alice")
        self.assertEqual(policies.active("73221")["service"], shoulder["service"])

    def test_no_one_sees_a_missing_policy_while_the_shipped_ones_are_copied_in(self):
        write, start, found = policies._write, threading.Barrier(6), []

        def slow_write(*args, **kw):  # wide open: the first reader is still copying when the others arrive
            time.sleep(0.05)
            return write(*args, **kw)

        def read():
            start.wait()
            found.append(policies.active("72148"))
        with mock.patch.object(policies, "_write", slow_write):
            threads = [threading.Thread(target=read) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual([f and f["version"] for f in found], [1] * 6)


if __name__ == "__main__":
    unittest.main()
