import json
import unittest
from pathlib import Path

from pa_packet.packet import APPROVE_IF, answer_correct, decide, parse_reply, score_run

ROOT = Path(__file__).resolve().parent.parent
MET = {"pain_duration": "met", "conservative_care": "met", "recent_evaluation": "met", "red_flag": "not_met"}


class PacketTests(unittest.TestCase):
    def test_rule_matches_policy(self):
        policy = json.loads((ROOT / "criteria/lumbar_mri_sample.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["approve_if"], APPROVE_IF)

    def test_decide(self):
        self.assertEqual(decide(MET), "meets_criteria")
        self.assertEqual(decide(MET | {"conservative_care": "not_met", "red_flag": "met"}), "meets_criteria")
        self.assertEqual(decide(MET | {"conservative_care": "insufficient"}), "needs_more_information")
        self.assertEqual(decide(MET | {"conservative_care": "not_met"}), "does_not_meet")
        self.assertEqual(decide(MET | {"recent_evaluation": "not_met", "red_flag": "met"}), "does_not_meet")
        self.assertEqual(decide({}), "needs_more_information")

    def test_parse_reply_in_fence(self):
        self.assertEqual(parse_reply('Here:\n```json\n{"a": {"status": "met"}}\n```'), {"a": {"status": "met"}})
        with self.assertRaises(ValueError):
            parse_reply("I could not find the records.")

    def test_answer_correct(self):
        exp = {"status": "met", "citations": ["Condition/a", "Encounter/b"]}
        self.assertTrue(answer_correct(exp, {"status": "met", "citations": ["Encounter/b"], "problems": []}))
        self.assertFalse(answer_correct(exp, {"status": "met", "citations": ["Encounter/x"], "problems": []}))
        self.assertFalse(answer_correct(exp, {"status": "met", "citations": ["Encounter/b", "Condition/made-up"],
                                              "problems": ["cited record does not exist: Condition/made-up"]}))
        self.assertTrue(answer_correct({"status": "insufficient", "citations": []},
                                       {"status": "insufficient", "citations": [], "problems": []}))

    def test_score_run_skips_failed_claude_runs(self):
        case = {"id": "c01", "expected": {k: {"status": v, "citations": []} for k, v in MET.items()}}
        good = {"answers": {k: {"status": v, "citations": [], "problems": []} for k, v in MET.items()},
                "decision": "meets_criteria"}
        s = score_run([case, case | {"id": "c02"}], {"c01": good, "c02": {"error_kind": "claude"}})
        self.assertEqual((s["answers"]["correct"], s["decisions"]["correct"], s["not_scored"]), (4, 1, ["c02"]))


if __name__ == "__main__":
    unittest.main()
