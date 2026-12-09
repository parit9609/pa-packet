import json
import unittest
from pathlib import Path

from pa_packet.guardrails import check_answer

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))
CASES = SPEC["cases"]
PATH = {c["id"]: c.get("criteria", SPEC["criteria"]) for c in CASES}  # a case may name its own criteria file
CRITERIA = {p: {c["id"] for c in json.loads((ROOT / p).read_text(encoding="utf-8"))["criteria"]}
            for p in set(PATH.values())}


class LabeledCaseTests(unittest.TestCase):
    def test_case_count(self):
        self.assertGreaterEqual(len(CASES), 30)
        self.assertEqual(len({c["id"] for c in CASES}), len(CASES))
        self.assertEqual(set(CRITERIA), {"criteria/lumbar_mri_sample.json", "criteria/knee_mri_sample.json"})

    def test_every_label_passes_the_guardrail(self):
        for case in CASES:
            # Same IDs build_cases.py writes: the case's records plus its MRI order.
            ids = {r["id"] for r in case["records"]} | {f"ServiceRequest/{case['id']}-mri"}
            self.assertEqual(set(case["expected"]), CRITERIA[PATH[case["id"]]], case["id"])
            for criterion, answer in case["expected"].items():
                with self.subTest(case=case["id"], criterion=criterion):
                    self.assertEqual(check_answer(answer, ids), [])

    def test_record_ids_belong_to_their_case(self):
        for case in CASES:
            for r in case["records"]:
                self.assertTrue(r["id"].split("/")[1].startswith(case["id"] + "-"), r["id"])

    def test_each_criterion_has_every_status(self):
        for path, criteria in CRITERIA.items():
            for criterion in criteria:
                seen = {c["expected"][criterion]["status"] for c in CASES if PATH[c["id"]] == path}
                self.assertEqual(seen, {"met", "not_met", "insufficient"}, criterion)


if __name__ == "__main__":
    unittest.main()
