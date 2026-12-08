import itertools
import json
import unittest
from pathlib import Path

from pa_packet.packet import RuleError, answer_correct, decide, parse_reply, parse_rule, rule_ids, score_run

ROOT = Path(__file__).resolve().parent.parent
LUMBAR = json.loads((ROOT / "criteria/lumbar_mri_sample.json").read_text(encoding="utf-8"))["approve_if"]
MET = {"pain_duration": "met", "conservative_care": "met", "recent_evaluation": "met", "red_flag": "not_met"}


def old_decide(s):
    """The lumbar rule as it was hard-coded before rules were read from each policy."""
    def rule(ok):
        return ok("recent_evaluation") and (ok("red_flag") or (ok("pain_duration") and ok("conservative_care")))
    if rule(lambda c: s.get(c) == "met"):
        return "meets_criteria"
    if rule(lambda c: s.get(c) in ("met", "insufficient", None)):
        return "needs_more_information"
    return "does_not_meet"


class PacketTests(unittest.TestCase):
    def test_decide(self):
        self.assertEqual(decide(MET, LUMBAR), "meets_criteria")
        self.assertEqual(decide(MET | {"conservative_care": "not_met", "red_flag": "met"}, LUMBAR), "meets_criteria")
        self.assertEqual(decide(MET | {"conservative_care": "insufficient"}, LUMBAR), "needs_more_information")
        self.assertEqual(decide(MET | {"conservative_care": "not_met"}, LUMBAR), "does_not_meet")
        self.assertEqual(decide(MET | {"recent_evaluation": "not_met", "red_flag": "met"}, LUMBAR), "does_not_meet")
        self.assertEqual(decide({}, LUMBAR), "needs_more_information")

    def test_read_rule_gives_the_old_answer_for_every_combination(self):
        ids = list(MET)
        for combo in itertools.product(["met", "not_met", "insufficient", None], repeat=4):
            s = {c: v for c, v in zip(ids, combo) if v}
            self.assertEqual(decide(s, LUMBAR), old_decide(s), s)

    def test_rule_parser(self):
        self.assertEqual(parse_rule("a is met"), ("met", "a"))
        self.assertEqual(parse_rule("a is met and (b is met OR c is met)"),
                         ("and", [("met", "a"), ("or", [("met", "b"), ("met", "c")])]))
        self.assertEqual(rule_ids(parse_rule(LUMBAR)), set(MET))
        for bad in ("", "a", "a is", "a is not_met", "NOT a is met", "a is met b is met", "(a is met",
                    "a is met AND", "A is met", "and is met", "a is met OR )"):
            with self.subTest(bad), self.assertRaises(RuleError):
                parse_rule(bad)
        knee = "xray is met AND (exam_findings is met OR conservative_care is met)"
        self.assertEqual(decide({"xray": "met", "conservative_care": "met"}, knee), "meets_criteria")
        self.assertEqual(decide({"xray": "met", "exam_findings": "not_met", "conservative_care": "not_met"}, knee),
                         "does_not_meet")
        self.assertEqual(decide({"xray": "insufficient", "exam_findings": "met"}, knee), "needs_more_information")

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
        case = {"id": "c01", "approve_if": LUMBAR, "expected": {k: {"status": v, "citations": []} for k, v in MET.items()}}
        good = {"answers": {k: {"status": v, "citations": [], "problems": []} for k, v in MET.items()},
                "decision": "meets_criteria"}
        s = score_run([case, case | {"id": "c02"}], {"c01": good, "c02": {"error_kind": "claude"}})
        self.assertEqual((s["answers"]["correct"], s["decisions"]["correct"], s["not_scored"]), (4, 1, ["c02"]))


if __name__ == "__main__":
    unittest.main()
