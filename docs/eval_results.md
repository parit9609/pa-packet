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

## Phase 4: a local model through Ollama (2026-12-09 and 10)
**Setup.** Qwen 2.5 7B (Q4_K_M) served by Ollama 0.40.21 in Docker on a laptop GPU (RTX 3050, 4 GB), with
`temperature 0` and a 32k context. It got the same prompt, the same five pa-packet tools (the MCP server in the
same process) and nothing else, and every answer went through the same `check_answer` re-check and scoring.
Nothing left the machine. Run it again with:

    docker compose --profile local-model up -d ollama
    docker compose exec ollama ollama pull qwen2.5:7b
    .venv/Scripts/python scripts/run_eval.py --run local-qwen25-7b --model ollama:qwen2.5:7b --workers 1 --cases file

| Run | Model | Cases | Answers right | Decisions right | Citations given | Pass the check | Are labeled records | Time per case |
|---|---|---|---|---|---|---|---|---|
| baseline + hard-sonnet | Sonnet | the 69 in the file | 260/260 | 69/69 | 395 | 395 (100%) | 322 (82%) | 17–31 s |
| opus | Opus | the 69 in the file | 260/260 | 69/69 | 415 | 415 (100%) | 334 (80%) | 19–33 s |
| local-qwen25-7b | Qwen 2.5 7B | the 69 in the file | **78/260 (30%)** | **15/69 (22%)** | 78 | 78 (100%) | 59 (76%) | 78–441 s, median about 2 min |

The Claude rows are the saved runs above, scored again on the 69 file cases with today's scoring, which also
counts citations. Their answers did not change.

By criterion, the local model got:

| Criterion | Right |
|---|---|
| pain_duration | 11/53 |
| conservative_care | 28/69 |
| recent_evaluation | 17/53 |
| red_flag | 12/53 |
| xray | 9/16 |
| exam_findings | 1/16 |

**What went wrong.**
- **It mostly answered "insufficient", with no citation:** 167 of its 244 readable answers, against 42 of 260 in
  the labels. One case traced turn by turn (`c02`) shows why. It called the tools correctly, but searched with
  `within_days: 0`, so every search came back empty. It then guessed a note ID (`DocumentReference/c02-note`),
  which the server refused, and answered "insufficient" to all four criteria. In the last 10 knee cases
  (`k07` to `k16`, the only ones with a saved log) it tried a made-up note ID in every case, so it missed
  what only the notes say.
- **5 of 69 replies could not be read** (`c50`, `k03`, `k06`, `k07`, `k10`): two JSON answers, with chat-template
  text between them and different statuses in each. Every answer in those cases counts as wrong. (Those saved
  results say "Claude's reply was not a JSON object". The message now says "The model's reply".)
- **5 answers broke the citation rule:** met or not_met with no record cited.
- **Decisions:** of the 54 wrong, 39 were "needs more information" where the labels give a decision. 8 were
  "does not meet" where the labels say it meets. 1 (`k11`) was "meets criteria" where the labels say more
  information is needed, because it called physical therapy enough that the label does not. 5 had no decision.

The citations it did give all pass the check, so it did not make up records it cited. It just cited very
few. Claude cited about 5 times as many records and got every answer right.

**Run notes.** The first attempt stopped partway: Ollama's saved-prompt cache grew by about 100 MB a case until
RAM ran out and the model runner died, so `c28` to `c53` timed out. `LLAMA_ARG_CACHE_RAM=0` in
`docker-compose.yml` fixed it, and those cases were run again. A second stop came when the FHIR server went
down at `k08`. The run resumed there, and every one of the 69 cases has a saved answer.

**Decision: do not promote it.** 30% of answers and 22% of decisions is nowhere near Claude's 100% on the same
cases, and it gives about a fifth as many citations. Claude Code stays the reference and the only model the
app uses. The local backend stays as an experiment (`--model ollama:<name>`). A larger model (Qwen 2.5 14B
or more) would need more GPU memory than this laptop has. Changing the prompt for one model would make the
comparison unfair, so neither was tried here.

**Caveat:** the labels were written with Claude, so a Claude-family model starts with an edge. A clinician
review ([label_review.md](label_review.md)) is still needed before either score means accuracy. That does not
explain this gap, though. Most of the local model's misses are empty searches and unread notes, not
disagreements about the rules.
