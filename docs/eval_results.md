# Evaluation results (Weeks 6 and 7)

**Setup.** 44 hand-labeled cases in `eval/cases.json`, 4 criteria each: 176 answers. Claude Sonnet ran through
Claude Code (`claude -p`) on a Claude Pro plan, with no API key. It had only the five read-only pa-packet
tools; Claude Code's file tools were turned off, so it could not open the answer key.

**Scoring.** An answer is right when its status matches the hand label, it cites at least one of the labeled
records, and every citation passes `check_answer` (the record exists and belongs to this patient). The
decision is the policy's `approve_if` rule applied to the four answers.

| Run | Date | Answers right | Decisions right | Answers with citation problems | Time per case |
|---|---|---|---|---|---|
| baseline | 2026-12-07 | 176/176 | 44/44 | 0 | 19–31 s |
| repeat | 2026-12-07 | 176/176 | 44/44 | 0 | 19–31 s |

The two runs gave the same status on all 176 answers.

## Checks that the score is real
- The session logs of all 90 Claude runs (both full runs plus two single-case tests) show only the five
  pa-packet tools: 590 `search_records`, 148 `read_note`, 90 `get_request`, 90 `get_policy` and 360
  `check_answer` calls. That is one `check_answer` for every answer, and no file reads.
- 47 baseline answers also cite records outside the labeled set. Those checked were the visit's own note,
  cited next to the visit. None failed the citation check.

## Week 7: fix the top 3 failures
There were no failures to fix: 352 of 352 answers were right across two runs.

That is a limit of this test set more than proof the agent is right. In particular:
- **The labels were written with Claude**, from the same criteria file, and no clinician has reviewed them
  yet. An agent that reads the rules the same way as the labeler scores well even where a clinician would
  disagree.
- Every case is synthetic and covers one service (lumbar MRI) under one composite policy.
- Only Sonnet was run.

**Next:** have a clinician review the labels (open since Week 3), then add cases harder than these 44 and
rerun with `scripts/run_eval.py --run <name>`.
