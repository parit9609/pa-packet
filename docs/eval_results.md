# Evaluation results

**Setup (Weeks 6 and 7).** 44 hand-labeled cases in `eval/cases.json`, 4 criteria each: 176 answers. Claude Sonnet ran through
Claude Code (`claude -p`) on a Claude Pro plan, with no API key. It had only the five read-only pa-packet
tools; Claude Code's file tools were turned off, so it could not open the answer key.

**Scoring.** An answer is right when its status matches the hand label, it cites at least one of the labeled
records, and every citation passes `check_answer` (the record exists and belongs to this patient). The
decision is the policy's `approve_if` rule applied to the four answers.

**Failed runs (since 2026-12-09).** Every case in a run counts. A case where Claude failed or timed out, or
that a stopped run did not reach, is wrong on every answer and on its decision until the run is finished.
Before this, such a case was left out as "not scored". No run in this file left out a Claude failure: the
only cases ever left out were two test cases made in the app after the baseline run had finished, which
that run never covered. The numbers below are unchanged.

| Run | Date | Answers right | Decisions right | Answers with citation problems | Time per case |
|---|---|---|---|---|---|
| baseline | 2026-12-07 | 176/176 | 44/44 | 0 | 19–31 s |
| repeat | 2026-12-07 | 176/176 | 44/44 | 0 | 19–31 s |

The two runs gave the same status on all 176 answers.

**Caveat:** the labels were written with Claude and no clinician has reviewed them yet, so 100% shows
consistency with the labeler, not accuracy (see Week 7 below).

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

## After Week 7: harder cases, knee MRI, and Opus (2026-12-09)
To fill the gaps above, 25 cases were added to `eval/cases.json`, and Opus was run on every case.

- **9 harder lumbar cases (`c45` to `c53`):** physical therapy that ended exactly 90 days ago (counts) and 91
  days ago (does not count); the only recent in-person visit is an annual physical not linked to the back
  pain; mild 4/5 weakness (not a red flag) and 3/5 weakness given only as numbers (a red flag); weight loss
  alone, which is not on this policy's red-flag list; a fever reading earlier in the episode with "afebrile
  today" in the latest note; a 2-year-old onset date while the note says this episode began 12 days ago;
  and a past cancer at the end of an otherwise negative screen.
- **16 knee MRI cases (`k01` to `k16`):** the first file cases for the second service. They cover every
  status of all 3 criteria, the 60-day X-ray boundary, passive treatment only (brace, ibuprofen, injection),
  home exercises (not active treatment under this policy), chiropractic care documented only in a note,
  worsening during under 4 weeks of therapy, therapy that helped, therapy too long ago, physical therapy for
  the back, an X-ray only in the note, and an equivocal McMurray test.

| Run | Model | Cases | Answers right | Decisions right | Answers with citation problems | Time per case |
|---|---|---|---|---|---|---|
| hard-sonnet | Sonnet | the 25 new ones | 84/84 | 25/25 | 0 | 17–27 s |
| opus | Opus | all 71 (69 from the file, 2 marked in the app) | 267/267 | 71/71 | 0 | 19–33 s |

**Caveat:** Claude wrote these labels too and no clinician has reviewed them yet, so 100% shows consistency,
not accuracy.

All 25 new cases load on their own Synthea patients, and `scripts/check_mcp_server.py` passes on all 69 file
cases. The 44 earlier cases kept their patients.

**What this shows.** Both models answered every case right, including the traps. So these cases still do
not separate a good agent from a weak one. The biggest limit has not changed: **the new labels were also
written with Claude**, the same model family that is being scored. An agent that reads the rules as the
labeler did will agree with it even where a clinician would not. `c50` (weight loss) is an example: it
follows the policy as written, and a clinician may disagree.

**Next:** a clinician checks every label with [label_review.md](label_review.md), a printable sheet of all
69 cases with an agree/disagree column. Fix any label they disagree with and rerun. After that, add cases
written by someone other than Claude, ideally drawn from real (de-identified) denial reasons from the
billing staff interviews.
