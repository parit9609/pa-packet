import json
import unittest
from pathlib import Path

from pa_packet.guardrails import check_answer

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))["cases"]
CRITERIA = json.loads((ROOT / "criteria" / "lumbar_mri_sample.json").read_text(encoding="utf-8"))
CRITERION_IDS = {c["id"] for c in CRITERIA["criteria"]}


class LabeledCaseTests(unittest.TestCase):
    def test_case_count(self):
        self.assertTrue(30 <= len(CASES) <= 50, len(CASES))
        self.assertEqual(len({c["id"] for c in CASES}), len(CASES))

    def test_every_label_passes_the_guardrail(self):
        for case in CASES:
            # Same IDs build_cases.py writes: the case's records plus its MRI order.
            ids = {r["id"] for r in case["records"]} | {f"ServiceRequest/{case['id']}-mri"}
            self.assertEqual(set(case["expected"]), CRITERION_IDS, case["id"])
            for criterion, answer in case["expected"].items():
                with self.subTest(case=case["id"], criterion=criterion):
                    self.assertEqual(check_answer(answer, ids), [])

    def test_record_ids_belong_to_their_case(self):
        for case in CASES:
            for r in case["records"]:
                self.assertTrue(r["id"].split("/")[1].startswith(case["id"] + "-"), r["id"])

    def test_each_criterion_has_every_status(self):
        for criterion in CRITERION_IDS:
            seen = {c["expected"][criterion]["status"] for c in CASES}
            self.assertEqual(seen, {"met", "not_met", "insufficient"}, criterion)


if __name__ == "__main__":
    unittest.main()
