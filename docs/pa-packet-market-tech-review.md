# pa-packet — Market & Technology Review

**Project:** pa-packet (`parit9609/pa-packet`, private GitHub repo)
**Date:** 9 December 2026
**Author:** Mia, for Parit Jogani
**Status:** Research / pre-launch review — **not a launch-readiness sign-off**

## How to read this report

This report keeps three kinds of claim strictly separate:

1. **Verified repo facts** — checked directly in the repo on 9 Dec 2026 via read-only GitHub tools (`get_file_contents`, `list_commits`, `list_issues`, `list_pull_requests`, `search_code`). HEAD at audit time: `a3f741f` — "Merge pull request #1 from parit9609/vercel-frontend", 9 Dec 2026 19:15:47Z. No files were changed and nothing was posted to GitHub.
2. **Market research** — public web sources found 9 Dec 2026, with URLs and dates. Market-size figures vary widely by definition; ranges and conflicts are shown, not smoothed over.
3. **Recommendations** — judgement built on (1) and (2). Labelled as such; they are not verified facts.

**One method caveat, stated up front:** GitHub code search returned `total_count: 0, incomplete_results: true` for *every* query in this private repo — including terms demonstrably present in fetched files. Code-search results therefore cannot prove absence. Absence claims in §1–§2 rest instead on listing directories and reading the fetched files.

---

## Executive summary

pa-packet is a genuinely well-built research prototype with an unusually honest design: a prior-authorisation documentation agent that drafts MRI prior-auth packets from synthetic FHIR records, cites a record ID for every answer, says "insufficient" when evidence is missing, and never submits anything without human approval. The citation guardrails, append-only audit log, policy versioning, TOTP 2FA, backup/restore, pinned dependencies and CI are real strengths for a 2-day-old, 9-commit repo.

It is **not close to launch** in the commercial sense, and the repo itself says so. The gaps are structural, not cosmetic:

- **Evidence is synthetic and self-graded.** 69 hand-built cases, 2 composite policies that are explicitly "not any payer's actual policy", labels written with Claude, scored by Claude, 100% on every run — and zero clinician review documented. The eval proves the agent reads its own rules consistently; it does not prove it would agree with a clinician or a payer.
- **No real-world plumbing.** No real EHR integration (Epic explicitly excluded), no payer submission (no PAS/X12 278, portal, fax or clearinghouse), no production hosting (localhost-only app, no Dockerfile/TLS, Vercel serves static pages only), local SQLite, and a hard dependency on a Claude Pro plan via the `claude -p` CLI.
- **No compliance posture.** No HIPAA/BAA documentation, no SOC 2, no licence, no privacy/security docs in the repo.
- **The market is real but crowded at the top.** US prior-auth software is roughly $0.7B in 2025 (software-only, US) and global automation $1.4–$2.5B, growing ~12–19% CAGR — but funded competitors (Cohere Health ~$200M raised, Candid $219M, AKASA $205M, Tennr $162M) already sell payer-side decisioning, enterprise RCM and network effects a solo entrant cannot replicate. Regulation helps a narrow entrant: CMS-0057-F forces payer FHIR prior-auth APIs live 1 Jan 2027, and the Da Vinci DTR pattern is exactly what pa-packet already prototypes.
- **The credible wedge is narrow:** draft-only, citation-grounded MRI packets for imaging centres / small specialty groups, human-approved, priced per completed packet, proven in a paid pilot on the buyer's own (de-identified, then BAA-gated) data. Do not compete on network, auto-decisioning, or breadth.

**Bottom line:** keep building the demo and the clinician validation (Weeks 9–10 in the README plan), but do not present this as launch-ready, do not put real patient data in it, and do not quote the 100% eval scores to a buyer without the caveats in §3.

---

## 1. Repo state — verified facts

### 1.1 Identity and history

| Fact | Verified value |
|---|---|
| Repo | `parit9609/pa-packet`, private, Python |
| Created | 7 Dec 2026 |
| Default branch | `main` |
| HEAD | `a3f741f` — "Merge pull request #1 from parit9609/vercel-frontend — Serve the web pages on Vercel as static files", 9 Dec 2026 19:15:47Z |
| Total history | **9 commits only**, 7–9 Dec 2026 |
| Issues | 0 open, 0 closed |
| Pull requests | 0 open, 1 closed/merged (#1, Vercel static) |

### 1.2 What it is (README, verified)

> "A prior-authorization documentation agent that works on **synthetic** patient data only. Before insurance pays for a scan, a clinic fills a long form. This AI fills it from a pretend patient's records, shows where each answer came from, and waits for human approval. Research demo, not medical/billing advice, never real patient data."

Rules enforced in the design:

- Every met / not-met answer cites a record ID.
- Missing evidence = "insufficient".
- Nothing is submitted without human approval.

### 1.3 File inventory (HEAD `a3f741f`)

**Root (14 entries):** `.github/`, `.gitignore`, `.mcp.json` (141 B), `README.md` (13,431 B), `criteria/`, `docker-compose.yml` (632 B), `docs/`, `eval/`, `pa_packet/`, `requirements.txt` (45 B), `scripts/`, `tests/`, `vercel.json` (493 B), `web/`.

- `pa_packet/` (13 files): `__init__.py`, `agent.py` (8,010 B), `backup.py` (11,075 B), `evaluation.py` (3,136 B), `fhir_tools.py` (5,827 B), `guardrails.py` (802 B), `mcp_server.py` (9,095 B), `packet.py` (5,398 B), `policies.py` (9,226 B), `records.py` (14,532 B), `sandbox.py` (5,885 B), `synthea.py` (2,997 B), `web.py` (64,528 B, ~1,311 lines).
- `web/`: `app.html`, `index.html` (19,350 B), `login.html`, `static/app.js` (114,255 B), `static/login.js`, `static/style.css` (43,269 B), `static/fonts/` (Atkinson Hyperlegible .woff2 + OFL.txt).
- `docs/`: `eval_results.md` (4,504 B), `label_review.md` (63,058 B, 1,091 lines), `week1_brief.md` (4,874 B).
- `criteria/`: only 2 files — `lumbar_mri_sample.json` (CPT 72148), `knee_mri_sample.json` (CPT 73721).
- `eval/`: only `cases.json` (85,166 B, 69 cases).
- `scripts/`: `build_cases.py`, `check_mcp_server.py`, `run_eval.py`.
- `tests/`: 10 files (see §1.7).
- `.github/workflows/`: only `tests.yml` (1,171 B).

**Absent from the root listing:** no `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `Dockerfile`, `package.json`, `.env`, `pyproject.toml` / `setup.py`. `output/` is gitignored.

### 1.4 Stack and dependencies (verified)

- `requirements.txt` in full — only 3 pinned deps, everything else Python stdlib:
  ```
  mcp==2.3.0
  starlette==1.10.0
  uvicorn==0.56.0
  ```
  README says Python 3.10+; CI uses Python 3.12.
- **FHIR:** `docker-compose.yml` — `hapiproject/hapi:v9.0.0-1` (pinned; comment: "the version the app and the backups were tested with"), bound to `127.0.0.1:8080:8080`, H2 file DB, volume `fhir-data`, `restart: unless-stopped`. No FHIR auth/credentials in compose.
- **Synthea:** README — `synthea-with-dependencies.jar` v4.0.0, `eclipse-temurin:21-jre`, seed/date 20261201, `-p 250 -a 25-65`, Massachusetts, 5 years history; `scripts/build_cases.py` filters to clean bases.
- **Claude:** no API key, no Anthropic SDK in the repo. `pa_packet/agent.py` shells out to `claude -p` (Claude Code CLI, `CLAUDE_BIN` env or `shutil.which("claude")`), removes `ANTHROPIC_API_KEY` from the environment, `--output-format json`, default model `sonnet`, `--model opus` optional, 15-minute timeout.
- **Frontend:** vanilla HTML/CSS/JS, no framework, no `package.json`; CI runs `node --check` on both JS files.

### 1.5 Architecture (verified, in plain words)

A local HAPI FHIR server (Docker, localhost) holds synthetic patients. A read-only MCP server (`pa_packet/mcp_server.py`, stdio) exposes 5 tools to Claude Code: `get_policy`, `get_request`, `search_records`, `read_note`, `check_answer`. `pa_packet/agent.py` runs `claude -p` with only those tools (`--tools "" --allowedTools mcp__pa-packet --strict-mcp-config`), parses Claude's JSON reply, re-checks every citation via `check_answer`, applies the policy `approve_if` rule (`pa_packet/packet.py: decide()`), and saves results under `output/runs/<run>/`.

The Starlette web app (`pa_packet/web.py`, uvicorn on `127.0.0.1:8000`) is the only writer: patients/charts/requests, human review/approval, policy versioning, test cases, eval runs, users/roles, TOTP 2FA, audit log in SQLite `output/app.db`, daily backups.

`criteria/*.json` are seeded once as policy v1 (`policies.py: _seed()`); later versions live in `output/policies/<cpt>/v<n>.json`.

### 1.6 Key modules (verified)

| Module | What it does |
|---|---|
| `agent.py` | Runs Claude Code per request; `fill_packet()` re-checks citations and computes the decision; `draft_policy()` turns pasted policy text into a criteria checklist (no tools/MCP); answers failing checks count as `insufficient`. |
| `mcp_server.py` | stdio MCP server; `FHIR_BASE_URL` defaults to `http://127.0.0.1:8080/fhir`; `MAX_RESULTS = 200`; `REF` regex validates `Type/id`; all 5 tools annotated `read_only_hint=True`; `check_answer` verifies status ∈ {met, not_met, insufficient}, citations exist and belong to this patient. |
| `fhir_tools.py` | Stdlib-only FHIR summariser: date helpers, `summarize`, `note_text`, `entered_in_error`; searchable types cover Condition, Encounter, MedicationRequest, Procedure, Observation, etc. |
| `guardrails.py` (22 lines) | `check_answer(answer, record_ids)`: unknown status, missing citation for met/not_met, cited record not in set. Docstring, verbatim in substance: "does not check that they support the answer; the eval suite has to measure that." |
| `packet.py` | Pure functions: `parse_reply` (JSON, optional ```json fence), `parse_rule` (only "`<id>` is met", AND/OR/brackets), `decide` (missing = insufficient; outcomes `meets_criteria` / `needs_more_information` / `does_not_meet`), `answer_correct` (right status + ≥1 labelled citation + no problems), `score_run`. |
| `policies.py` | Versioned policies per CPT; `validate()` whitelists fields, 1–12 criteria, source URLs must match `https?://`; `save_draft/approve/discard` with optimistic-concurrency `PolicyConflict`; **self-approval is recorded, not blocked**. |
| `records.py` | Chart forms ↔ FHIR; `CODES` dict "checked against tx.fhir.org and RxNav on 2026-12-07; the knee codes on 2026-12-08"; future dates rejected, edits create new versions, remove = `entered-in-error` tag (history kept, hidden from Claude). |
| `synthea.py` | `problems_with_base()`: rejects a Synthea patient with back pain, cancer, recent pain medicine, therapy, fever (and knee mentions for knee cases). |
| `evaluation.py` | `file_cases()` (eval/cases.json), `app_cases()` (output/test_cases.json), `run()` with `ThreadPoolExecutor(workers=2)`, resumes from saved `output/runs/<name>/`; **failed Claude runs are `not_scored`, not counted wrong**. |
| `web.py` | ~35 `/api/*` endpoints: login/logout/me, password, two-step ×3, users, options, patients, records, packets, review/decision/run, test-case, policies incl. `from-text`, eval start/stop, audit, backups. |
| `backup.py` | `make()` zips FHIR records + `app.db` + policies + test cases + drafts/runs into `output/backups/` (or `PA_BACKUP_DIR`), `KEEP = 14`; `restore()` first makes a safety backup, rejects zip entries with `..` or outside `backup.json`/`fhir/`/`app/`, restores only newest version per record, leaves post-backup records in place. |
| `sandbox.py` | Oracle Health open test FHIR `https://fhir-open.cerner.com/r4/ec2458f2-1e24-41c8-b71b-0e701af7583d`, no sign-in; first 200 of each resource type; copies patient with new IDs, un-copied references keep names only; search text is sent to Oracle's server. |
| `scripts/build_cases.py` | Builds one FHIR bundle per labelled case (clean Synthea base + case records), verifies every hand-written answer against real record IDs, loads bundles; manifest `output/cases/manifest.json`. |
| `scripts/check_mcp_server.py` | Checks every MCP tool against every case in eval/cases.json (request date 2026-12-01, patient mapping, day counts, note text, citation checks) plus bad-input refusal; needs FHIR running with cases loaded. |
| `scripts/run_eval.py` | CLI wrapper for `evaluation.run()`; `--run` name restricted to `[A-Za-z0-9_-]{1,40}`. |

### 1.7 Cases, criteria, roles, auth (verified)

- **69 cases:** README — "53 lumbar MRI (c01–c53; c45 on are the harder ones) and 16 knee MRI (k01–k16)". Verified in `eval/cases.json`: 69 cases, ids c01–c53 + k01–k16, top-level `request_date` 2026-12-01, default `criteria: criteria/lumbar_mri_sample.json`. Expected-status totals across the 69 file cases: met 142, not_met 76, insufficient 42 (= 260 answers: 53×4 + 16×3).
- **Criteria — lumbar MRI:** `criteria/lumbar_mri_sample.json` — CPT 72148, 4 criteria (pain_duration, conservative_care, recent_evaluation, red_flag), `approve_if: "recent_evaluation is met AND (red_flag is met OR (pain_duration is met AND conservative_care is met))"`, note: "Composite of the public guidelines in sources, simplified… **Not any payer's actual policy.**"
- **Criteria — knee MRI:** `criteria/knee_mri_sample.json` — CPT 73721, 3 criteria (xray, exam_findings, conservative_care), `approve_if: "xray is met AND (exam_findings is met OR conservative_care is met)"`, sources HealthHelp 2025 MRI Extremities + AoMRC knee MRI guidance.
- **Roles:** README + `pa_packet/web.py` `CAN` map — admin (everything incl. users/backups/policy approval), staff (add patients/charts/requests; draft), reviewer (draft; review; approve/send back; edit policy drafts; mark test cases; run eval), viewer (read only). Server-side check on every API call (`api()` in web.py).
- **Audit log:** `pa_packet/web.py` SCHEMA — SQLite `audit` table with `audit_no_update` / `audit_no_delete` triggers ("the audit log is append-only"); review state rebuilt from audit log.
- **Auth / 2FA:** scrypt `hashlib.scrypt(n=2**14, r=8, p=1)`, 16-byte salt; session token `secrets.token_urlsafe(32)`, stored as SHA-256 hash, 8-hour expiry (`SESSION_SECONDS = 8*3600`), cookie `pa_session`, HttpOnly, SameSite=strict, path `/`; TOTP hand-rolled RFC 6238 (HMAC-SHA1, 6 digits, 30-s steps, ±1 step for drift, replay blocked via `totp_last` with `RETURNING` guard); lockout = ≥5 `login_failed` audit rows in 15 min; password ≥10 chars; temp passwords `secrets.token_urlsafe(9)`; `adduser` CLI resets password, re-enables account, turns 2FA off.
- **Security headers:** Guard middleware in `web.py` + `vercel.json` — CSP `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, plus `Cache-Control: no-store` in-app; JSON-only POSTs (415 otherwise). No CORS middleware found in web.py.
- **Week 1 brief:** `docs/week1_brief.md` — 3 sources read (eviCore Spine V1.0.2023, WA L&I 2010, Anthem CG-RAD-29); 4th source (NIA/Carelon via Louisiana Medicaid) "blocked automated download and was not read"; billing-staff interviews **"not done yet"** (10 questions listed); open questions on eval threshold and composite-vs-single-payer policy.

### 1.8 Deployment (verified)

- **`vercel.json`:** `framework: null`, `installCommand: ""`, `outputDirectory: "web"`, `cleanUrls: true`, plus security headers. Per PR #1 body, "Vercel saw requirements.txt and looked for a Python server to run. The pages are static and the server needs FHIR, Claude Code and a lasting database, so Vercel serves only web/." **The Vercel deployment is landing/login/app shell only — no backend, FHIR, Claude, or database.**
- **`docker-compose.yml`:** only the FHIR service (no app container, no reverse proxy, no TLS). `pa_packet/web.py: main()` runs `uvicorn.run(app, host="127.0.0.1", port=8000)` — localhost only, no `--ssl`/cert config in repo.
- **CI:** `.github/workflows/tests.yml` — on push/PR, `permissions: contents: read`, ubuntu-latest, Python 3.12, throwaway HAPI service on 8080, `pip install -r requirements.txt`, `node --check` on both JS files, waits ≤60×5 s for FHIR `/fhir/metadata`, then `python -m unittest discover -s tests -v`. Header comment: "Not run here: Claude (scripts/run_eval.py needs a Claude plan) and the Synthea test patients (scripts/check_mcp_server.py needs them built); run those on your own machine."

### 1.9 Tests (verified — counted from fetched files, not run)

10 test files, **57 `def test*` methods** (test_backup 5, test_cases 4, test_fhir_tools 5, test_guardrails 4, test_live_fhir 2, test_packet 6, test_policies 4, test_records 5, test_sandbox 2, test_web 20). `tests/test_live_fhir.py` needs a live FHIR server; `tests/test_web.py` is the largest (26,631 B, 408 lines). **No test file for `agent.py` (Claude-dependent) or `mcp_server.py` directly** — that coverage is via `scripts/check_mcp_server.py` (manual, not in CI).

### 1.10 TODO / secrets / debug search (verified)

- Grep over all fetched files for TODO|FIXME|XXX|HACK (case-insensitive): **exactly one hit, and it is not a TODO comment** — `pa_packet/evaluation.py`, variable name `todo = [c for c in cases if …]`. No literal TODO/FIXME/XXX/HACK comments found in code, docs, JSON, JS, HTML or YAML. A separate grep of `docs/label_review.md` found no TODO/FIXME either.
- **Hardcoded secrets / API keys: none found.** Grep for `api_key|AKIA|ghp_|sk-|Bearer` etc. found only: `ANTHROPIC_API_KEY` being *removed* from env (`agent.py`), TOTP secret generated at runtime (`secrets.token_bytes(20)` in web.py), password-hash/temp-password plumbing, and README warnings never to add API keys. No `.env` file in repo; `.gitignore` lists `.env`, `__pycache__/`, `output/`, `.venv/`.
- Debug flags: no `debug=True`, no `verify=False`, no CORS config found. `print()` calls exist only in CLI scripts — no stack-trace leakage design: web.py error handlers return plain pages/messages, details to server log.
- `.mcp.json` is Windows-specific: command `.venv/Scripts/python.exe` (README notes Mac/Linux use `.venv/bin/python`; the shipped file would not run as-is on Mac/Linux).

### 1.11 What is NOT in the repo (checked)

- **No real EHR integration:** only local HAPI FHIR + Oracle Health *public test* server import (`sandbox.py`); Epic explicitly excluded ("needs an app registration, so it is not included" — README).
- **No payer submission:** no submission API, payer portal, fax, or clearinghouse code; grep for "submit" finds only human-approval language ("Nothing is submitted without human approval", "It cannot write or submit anything"). The app produces a printable packet / "Save as PDF" via browser print only.
- **No production hosting config:** no Dockerfile, no app container in compose, no reverse proxy/TLS, no env-based secrets management; web binds 127.0.0.1:8000; Vercel is static-only.
- **No HIPAA/BAA/compliance docs:** grep for HIPAA|BAA|business associate|PHI returned no hits (one false positive: "tramadol" matched the "PHI" substring in `synthea.py`'s drug list). No LICENSE, no pricing/billing code, no rate limiting beyond the 5-in-15-min login lockout, no audit-log export seen, no HTTPS enforcement (cookie has no Secure flag in the code read; localhost-only binding mitigates this locally).
- **No real patient data:** all cases synthetic/Synthea; README and `label_review.md` both state patients are made up.
- Minor gaps observed (noting only, no recommendation yet): TOTP is hand-rolled (not pyotp); `policies.py` records self-approval rather than blocking it; `web.py` `init_db()` silently promotes pre-role accounts to admin; session has no idle timeout (fixed 8 h); backup restore deletes current app files before restoring (mitigated by the safety backup); MCP `_get()` follows any `http…` URL passed as path (only used internally); `evaluation.py` resumes runs from saved files, so a stale saved result can be re-scored without re-running Claude (by design, noted in its docstring).

**Strongest verified areas:** citation guardrails + re-checking, append-only audit log, policy versioning with approval gate, TOTP 2FA + lockout + scrypt passwords, backup/restore with safety backup and zip traversal guard, pinned deps/FHIR version, CI on every push/PR.
**Weakest verified areas:** eval is 100% on Claude-written labels with zero clinician review and no run artefacts in-repo; only 2 composite (not real-payer) policies and 69 synthetic cases; no production deployment, no payer submission, no EHR integration beyond a public test server; no LICENSE/HIPAA docs.

---

## 2. Eval — exact claims and why 100% is a warning, not a win

### 2.1 Exact numbers from `docs/eval_results.md` (verified)

- **Setup:** "44 hand-labeled cases in eval/cases.json, 4 criteria each: 176 answers. Claude Sonnet ran through Claude Code (claude -p) on a Claude Pro plan, with no API key. … file tools were turned off, so it could not open the answer key."
- **Scoring rule:** status matches hand label + cites ≥1 labelled record + every citation passes `check_answer`; decision = policy `approve_if` applied to the four answers.
- **Baseline, 7 Dec 2026:** **176/176 answers, 44/44 decisions, 0 citation problems, 19–31 s/case.** Repeat same day — identical **176/176, 44/44, 0, 19–31 s**. "The two runs gave the same status on all 176 answers." → **352/352** across two runs (README Week 7 repeats this).
- **Log check (claimed; logs NOT in repo** — `output/` is gitignored, so unverifiable here): "session logs of all 90 Claude runs (both full runs plus two single-case tests) show only the five pa-packet tools: 590 search_records, 148 read_note, 90 get_request, 90 get_policy and 360 check_answer calls" (sums to 1,278 calls; 360 check_answer ≈ 1 per answer over 352 + extras). "47 baseline answers also cite records outside the labeled set… None failed the citation check."
- **After Week 7 (9 Dec 2026):** 25 cases added; hard-sonnet (Sonnet, 25 new) **84/84 answers, 25/25 decisions, 0 problems, 17–27 s**; opus (Opus, all 71 = 69 file + 2 app-marked) **267/267 answers, 71/71 decisions, 0 problems, 19–33 s**. Arithmetic checks out: 25 new = 9 lumbar×4 + 16 knee×3 = 84; file 69 = 260 answers, so the 2 app-marked cases contribute 7 answers (4+3). The 2 app cases themselves are **NOT in the repo** (they live in gitignored `output/test_cases.json`).
- **Hard cases listed:** PT ending exactly 90 vs 91 days ago; only recent in-person visit is an annual physical; mild 4/5 vs 3/5 weakness; weight loss alone (not a red flag); earlier fever vs "afebrile today"; 2-year-old onset vs episode began 12 days ago; past cancer at end of negative screen; knee: 60-day X-ray boundary, passive-only treatment, home exercise, chiropractic only in a note, worsening during <4 weeks therapy, therapy helped, therapy too long ago, PT for the back, X-ray only in note, equivocal McMurray.

### 2.2 Critique — from the repo's own text

The doc itself flags the central limit, twice:

> "The labels were written with Claude, from the same criteria file, and no clinician has reviewed them yet. An agent that reads the rules the same way as the labeler scores well even where a clinician would disagree."

> After Opus: "the new labels were also written with Claude, the same model family that is being scored… c50 (weight loss) is an example: it follows the policy as written, and a clinician may disagree." "Both models answered every case right, including the traps. So these cases still do not separate a good agent from a weak one."

Further limits, verified:

- **Clinician review is NOT documented as done.** `docs/label_review.md` is a printable agree/disagree sheet for a clinician, "Generated from eval/cases.json on 2026-12-09; if the cases change, this sheet is out of date." Grep for "agree" returns only 2 hits, both in the instructions ("mark each answer agree or disagree"); no completed marks, signatures, dates or reviewer names appear in the file. README plan still lists Week 9 "feedback from 3 to 5 practitioners" and Week 10 "demo video and write-up" as unchecked, and Week 1 billing interviews as still to do.
- **Sample/design limits:** 69 hand-built synthetic cases, 2 services, 2 composite policies (explicitly "not any payer's real policy"), single request date (2026-12-01), one model family (Sonnet/Opus), no inter-rater agreement, no per-criterion breakdown or confidence interval in `eval_results.md` (only totals), no failed-case analysis because there were zero failures.
- **`check_answer`/guardrails verify citation existence/ownership, not whether the cited record actually supports the answer** (`guardrails.py` docstring says so explicitly).
- **Run artefacts are not in the repo**, so the 352/352, 84/84 and 267/267 figures cannot be independently re-verified from the repo alone; they rest on `eval_results.md`'s account plus the checkable case/criteria files and the deterministic scorer in `packet.py`.
- **Failed Claude runs are `not_scored`, not counted wrong** (`evaluation.py`) — a run that crashes or times out does not hurt the score, which flatters the headline rate.

**Interpretation (recommendation):** treat 100% as evidence the test set is too easy / too self-consistent, not as evidence of clinical accuracy. The next eval must be adversarial by design: clinician-written labels, real payer policies, messy records, and a held-out set the label-writer never saw.

---

## 3. Market research — prior-authorisation automation, Dec 2026

*All figures below are public-source estimates found 9 Dec 2026. Where sources disagree, the range is shown.*

### 3.1 Market size and burden

**Market size — estimates vary ~5× by definition; do not quote a single figure.**

| Source / definition | 2024–25 size | Forecast | CAGR |
|---|---|---|---|
| Emergen Research — Prior Authorization Automation, global | $1.38B in 2025; $1.72B in 2026 | $8.23B by 2035 | 19.0% 2026–35 |
| Credence Research — US Prior Authorization Automation *Software* only | $700M in 2025 (US); $820M in 2026 | $2.88B by 2035 (US) | 15.0% 2026–35 |
| Strategic Revenue Insights — Digital Automated Prior Authorization, global | $2.10B in 2025 | $4.13B in 2030; $8.13B by 2035 | 14.5% 2026–35 |
| Verified Research Insights — Prior Authorization Software | $2.5B in 2024 | $5.6B by 2032 | 12.0% 2025–32 |
| Worldwide Market Reports — Prior Authorization Automation | $950M in 2025 | $2.2B by 2032 | 13.8% 2025–32 |
| MarketIntelo — Electronic Prior Authorization, global | $5.2B in 2025 | $12.8B by 2034 | 12.4% 2026–34 |

Sources: Emergen Research, https://www.emergenresearch.com/industry-report/prior-authorization-automation-market ; Credence Research, https://www.credenceresearch.com/report/us-prior-authorization-automation-software-market ; Strategic Revenue Insights, https://strategicrevenueinsights.com/industry/digital-automated-prior-authorization-market ; Verified Research Insights, https://www.verifiedresearchinsights.com/industry-report/prior-authorization-software-market/ ; Worldwide Market Reports, https://www.worldwidemarketreports.com/market-insights/prior-authorization-automation-market-1001705

**Defensible statement:** US software ~$0.7B in 2025; global automation/software $1.4–$2.5B in 2024–25; consensus CAGR ~12–19% to 2030–35. These are vendor/research-firm estimates, not audited market data — treat as directional.

**Burden — AMA 2025 survey (1,000 physicians, Dec 2025; released May 2026):** 40 prior auths / physician / week; 13 hours / week of physician+staff time; 40% employ staff solely for PA. 95% say PA delays access to necessary care; 79% say patients abandon treatment; 92% say PA negatively affects clinical outcomes; 26% report a serious adverse event. 32% say requests are often/always denied; 74% say denials increased over 5 years; 94% say PA contributes to burnout. Only 33% believe the June 2025 insurer pledge (see §3.2) will make a meaningful difference.
Sources: AMA, 2025 Prior Authorization Physician Survey, https://www.ama-assn.org/system/files/prior-authorization-survey.pdf ; AMA news 18 May 2026, https://Www.ama-assn.org/print/pdf/node/161416

**Volume / denials — KFF analysis of CMS data, Jan 2026:** Medicare Advantage: 52.8M determinations in 2024 (49.8M in 2023); 4.1M denied in full/part = 7.7% (6.4% in 2023); 1.7 requests / enrollee. Only 11.5% of denials appealed; **80.7% of appealed denials partly/fully overturned**. Denial rate by large insurer: UnitedHealthcare 12.8%, Centene 12.3%, CVS/Aetna 11.9%, Elevance 4.2%. Traditional Medicare: only ~625,000 requests in FY2024, but 22.9% denied.
Source: KFF, "Medicare Advantage Insurers Made Nearly 53 Million Prior Authorization Determinations in 2024", Jan 2026, https://www.kff.org/medicare/medicare-advantage-insurers-made-nearly-53-million-prior-authorization-determinations-in-2024/

**Cost per transaction — CAQH Index 2025 (published Feb 2026):** manual medical PA $16.81 industry (plan+provider) in 2025, up 18% from $14.24 in 2019; fully electronic $4.77. Fully electronic medical PA adoption 40% in 2025, up from 31% in 2023. CAQH estimates $18.7B remaining medical-industry savings from further automation.
Sources: Healthcare Industry Reviews (compiling CAQH), 3 Dec 2026, https://healthcare-industry-reviews.com/research/prior-authorization-software-pricing-statistics-2026/ ; CAQH 2025 Index Chartbook, https://index.dataspring.com/hubfs/2025-26_Index_Dashboard/AskTheIndex_KnowledgeBase/2025%20CAQH%20Index%20Report%20Chartbook.pdf

### 3.2 Regulation and standards

**CMS-0057-F — Interoperability and Prior Authorization Final Rule (released 17 Jan 2024, 89 FR 8758).** Applies to "impacted payers": Medicare Advantage, state Medicaid/CHIP FFS, Medicaid/CHIP managed care, and QHP issuers on Federally-Facilitated Exchanges. **Providers are NOT required to use the PA API** — payer obligation only.

- **From 1 Jan 2026 (operational, now in effect):** standard decisions within 7 calendar days, expedited within 72 hours (except QHP issuers on the timeframe rule); specific reason for every denial; public PA metrics on payer website — first report due 31 Mar 2026.
- **From 1 Jan 2027 (APIs):** Patient Access API (expanded with PA data), Provider Access API, Payer-to-Payer API, and **Prior Authorization API** — FHIR R4 (4.0.1), HL7 FHIR US Core IG STU 3.1.1, SMART App Launch, USCDI. Exact date varies by payer type.
- **MIPS / Promoting Interoperability ePA measure:** optional bonus in CY2027, **required from CY2028** for MIPS clinicians and eligible hospitals/CAHs.

Sources: CMS fact sheet, https://www.cms.gov/newsroom/fact-sheets/cms-interoperability-prior-authorization-final-rule-cms-0057-f ; CMS deck 26 Mar 2024, https://www.cms.gov/files/document/cms-interoperability-and-prior-authorization-final-rule-presentation-3-26-24.pdf

**Da Vinci CRD / DTR / PAS — the PA API in practice.** CMS strongly encourages (does not mandate) three HL7 Da Vinci IGs; CMS-0057-F names CRD STU 2.0.1, DTR STU 2.0.0, PAS STU 2.0.1. Newer versions: CRD 2.2.1, DTR 2.2.0, PAS 2.2.1.

- **CRD (Coverage Requirements Discovery):** CDS Hooks service at order-sign / appointment-book; payer tells EHR if PA/documentation is needed. Target 5 sec for 90% of calls.
- **DTR (Documentation Templates and Rules):** payer FHIR Questionnaire + CQL (`$questionnaire-package`, `$next-question`); EHR pre-fills from chart for human review.
- **PAS (Prior Authorization Support):** `Claim/$submit` FHIR Bundle → `ClaimResponse` (approve / deny with reason / pended); 15-sec synchronous target, else pended + FHIR Subscription follow-up. Also CDex for additional information.
- Auth: CRD via CDS Hooks JWT; DTR/PAS via SMART Backend Services. Inferno test kits exist for all three.

Sources: Medblocks, https://medblocks.com/blog/fhir-prior-authorization ; Deedglass, https://deedglass.com/blog/da-vinci-crd-dtr-pas-explained ; HealthEdge, https://healthedge.com/blog/why-full-hl7-da-vinci-conformance-is-the-smarter-build-strategy-for-prior-authorization-apis/

**Implication for pa-packet:** its DTR-like drafting (questionnaire → pre-filled draft from FHIR) maps directly to DTR; it does *not* need PAS submission to be useful in 2026 — most payers still accept portal/fax in 2026, and PAS endpoints only become broadly available in 2027. Build the draft + citation layer now; add PAS as a payer-by-payer connector later.

**2026 updates:**

- **CMS-0062-P (proposed, 14 Apr 2026):** extends CMS-0057-F to drugs — medical-benefit drug ePA via CRD/DTR/PAS from 1 Oct 2027 (proposed); pharmacy-benefit drug ePA via NCPDP SCRIPT from 1 Oct 2027; proposes adopting FHIR PA standards under HIPAA for *all* HIPAA covered entities. **Proposed only — not final as of Dec 2026; do not build to it as law.** Source: CMS, https://www.cms.gov/newsroom/fact-sheets/2026-cms-interoperability-standards-prior-authorization-drugs-proposed-rule
- **WISeR Model (CMS Innovation Center):** announced 27 Jun 2025, 1 Jan 2026 – 31 Dec 2031, 6 states (AZ, NJ, OH, OK, TX, WA). AI-assisted PA / pre-payment review for selected Traditional Medicare services. **AI may approve; only a human clinician may non-affirm (deny).** Determinations within 3 calendar days. Politically contested; as of Nov 2026 still active. Sources: https://omnimd.com/blog/cms-wiser-model/ ; GAO B-337994, https://www.gao.gov/products/b-337994
- **AHIP / BCBSA insurer pledge, 23 Jun 2025:** 60+ insurers pledged 6 commitments: standardised ePA via FHIR APIs by 1 Jan 2027; reduce PA scope by 1 Jan 2026; 90-day continuity when switching plans; clearer denial language; 80% real-time responses on complete electronic submissions in 2027; clinician review of all clinical denials. AHIP reported ~11% PA volume reduction (~6.5M fewer requests) in first 9 months (payer-reported). AMA Dec 2025 survey: physicians say impact "has not yet materialised."
- **No verified 2026 delay to CMS-0057-F deadlines was found.** The 2026 operational deadlines are described as in effect in multiple 2026 sources; the 2027 API deadline is consistently cited as still standing. Thin evidence: no CMS enforcement-action list was verified.

### 3.3 Competitors — verified

**Critical split:** *pharmacy-benefit ePA* (drugs, NCPDP SCRIPT) ≠ *medical-benefit PA* (imaging/procedures, FHIR/X12 278, portals/fax). pa-packet is medical-benefit only (72148/73721). CoverMyMeds/Surescripts therefore do **not** compete for MRI auths.

**Payer-side / UM (sell to health plans, not clinics):**

| Company | Target / product | Funding / status (verifiable) |
|---|---|---|
| **Cohere Health** — coherehealth.com | Health plans + risk-bearing providers; Cohere Unify UM platform; intake, policy logic, auto-approval, reviewer tools; claims 12M+ PA requests/yr, up to 90% auto-approval (vendor claim) | $90M Series C, May 2025, led by Temasek; ~$196–200M total raised; acquired ZignaAI Sep 2025; CMS WISeR vendor in TX from Jan 2026 |
| **Availity — AuthAI / Intelligent UM** — availity.com/AuthAI | Health plans + provider network; analytical (not generative) AI grounded in codified medical policy; recommendation in <90 sec, **no auto-deny**, traceable/auditable; FHIR-native; Abridge partnership Jan 2026 | Founded 2001; network claims 95%+ payers, 3M+ providers |
| **Autonomize AI** — autonomize.ai | Payers, providers, life sciences; agentic AI copilots for UM, benefits verification, chart review; human-in-the-loop | $28M Series A, Jun 2025, led by Valtruis / Cigna Group Ventures; $32M total |

**Provider-side / RCM (sell to hospitals, systems, clinics):**

| Company | Target / product | Funding / status |
|---|---|---|
| **Olive AI** | Hospitals; "digital workers" for eligibility, PA, claims; acquired Verata Health (PA) | **SHUT DOWN Oct 2023.** Raised ~$902M, $4B valuation Jul 2021; sold clearinghouse to Waystar (~$10M) and PA unit to Humata Health (~$1.25M). Cautionary tale: breadth + unproven ROI claims. |
| **SmarterDx** (now Smarter Technologies) — smarterdx.com | Hospitals; clinical AI reads full record pre-bill; SmarterPrebill, **SmarterUtilization (PA + level-of-care)**, SmarterDenials | $50M Series B May 2024, ~$71M total; Apr 2025 combined by New Mountain Capital with Thoughtful.ai + Access Healthcare into Smarter Technologies (reported >$800M expected revenue) |
| **Infinitus Systems** — infinitus.ai | Pharma, specialty pharmacy, providers; **AI voice agents** that call payers/PBMs for benefit verification, PA status, appeals | $51.5M Series C late 2024, led by a16z; ~$103M total |
| **AKASA** — akasa.com | Hospitals (650+ claimed); GenAI RCM: PA, CDI, coding, denials appeals; custom LLM per health system | $120M Series C Jun 2024; $205M total |
| **Candid Health** — candidhealth.com | Medical groups / digital-health orgs; API-first RCM: claims, eligibility, PA, coding, denials | $120M Series D Jul 2026, led by Sixth Street Growth; ~$219M total |
| **Tennr** — tennr.com | DME / specialty / infusion / referral-based providers; RaeLM vision-language model reads faxes/documents, checks payer criteria, routes referrals + PA | $101M Series C Jun 2025, led by IVP, $605M valuation; ~$162M total. **Closest analogue to pa-packet's "read the record, draft the packet" idea, but referral-first.** |
| **Rhyme** (ex-PriorAuthNow) — rhyme.com | Health systems + payers on a shared network; EHR-embedded initiation/submission/tracking, gold-carding | ~$57–61M raised; last $25M Feb 2022 (Series C); Microsoft/Dragon Copilot touchless-PA demo Oct 2025 |
| **Myndshft** — myndshft.com | Providers, pharmacies, payers, drug manufacturers; real-time benefit check + ePA (medical + pharmacy) | Founded 2015; **acquired by DrFirst Apr 2024** |
| **Waystar** (incl. Olive assets) | Hospitals on Waystar RCM; Auth Accelerate: initiate/submit/track PA, medical-necessity checks | Public co.; bought Olive clearinghouse/patient-access ~$10M Oct 2023 |
| **Infinx** | Imaging + high-volume procedure groups; AI + specialist staff for ePA, clinical documentation, imaging/surgery auths | No funding verified in this research. **Most directly comparable wedge to pa-packet (imaging)** — but hybrid human-services model. |

**EHR / network incumbents (not standalone PA vendors):**

- **Epic Payer Platform (EPP) / Tapestry:** payer-side Epic module for UM, eligibility, claim attachments, PA (X12 278). Enterprise-licensed to payers/health systems; not a plug-in for independent practices. Epic also launched native **AI Charting Feb 2026**, pressuring standalone scribes.
- **athenahealth — athenaOne Authorization Management / Express Authorizations:** optional add-on; implements **CRD → DTR → PAS** natively; ePA only for surgery/imaging/procedure/consult/referral orders with a single procedure code, participating payer, signed order. Express Authorizations UI released 18–20 Nov 2026. Source: https://help.athenahealth.com/Ohelp/Content/Features/C_Authorization_Management_ePA_A.htm
- **Veradigm (ex-Allscripts):** prescription PA via **eAUTH in Veradigm ePrescribe (from $59/prescriber/mo)**; medical-benefit PA via **Payerpath clearinghouse** or payer portals.
- **CoverMyMeds (McKesson, since 2017; acquired RxLightning 2025):** de facto ePA network for **medications only**; free to providers/pharmacists (payer/PBM/pharma-funded); 1M+ providers claimed. **Will not authorise an MRI/procedure.**
- **Surescripts CompletEPA:** ePA inside e-prescribing; pharmacy-benefit only.
- **Availity Essentials:** free provider portal for medical PA with sponsoring payers; Essentials Pro quoted.

Not verified / thin: "Smarter Technologies" as a standalone name — verified only as the Apr 2025 roll-up containing SmarterDx. Veradigm funding/status and Infinx funding not verified.

### 3.4 AI documentation / clinical AI trends, 2025–2026

- **Ambient scribes are the breakout, mainstream use case.** ~62.6% of Epic-using hospitals had adopted an ambient tool by Jun 2025; ~70% of UCSF physicians using scribes daily (Mar 2026). JAMA Network Open multicentre study (263 clinicians, 6 systems): burnout 51.9%→38.8% after 30 days. JAMA 2026 (8,581 ambulatory clinicians, 2 yrs): ~16 min saved per 8-hour shift, concentrated in heavy users. Vendors: Abridge, Suki, Microsoft DAX Copilot. **Epic AI Charting (Feb 2026) is now a direct threat to standalone scribes.**
- **Hallucination is the central risk, and buyers know it.** Adversarial LLM tests: hallucination rates 50–82% (per 2026 scorecard summary); scribe hallucinations 1–3% per note in published reports; OpenAI Whisper "Careless Whisper" study: ~1% of transcriptions contained complete invented phrases/sentences. Automation bias (clinicians signing AI drafts without review) is a named failure mode.
- **Grounding / RAG is the expected mitigation, not a differentiator alone.** Pattern that works in 2026: retrieval-grounded Q&A with source citations first, deterministic checks for additions/alterations/omissions, structured templates, coverage checks. pa-packet's citation-to-record-ID design aligns exactly with this — **make every drafted sentence traceable to a FHIR resource ID + policy clause, and refuse to draft when the record lacks the evidence.**
- **FDA / validation expectations:** FDA AI-enabled device list passed ~1,600 authorisations by mid-2026 (~330 cleared in 2025, 92 in Q1 2026); ~¾ are radiology. **Administrative PA drafting is generally NOT a medical device** (Olive precedent: no FDA records found) — but that is not a safe harbour for clinical claims. FDA discussion paper 18 Aug 2026: *Considerations for the Regulation of Generative AI-Enabled Medical Devices* — expect LLM-based tools to face a different review path than classic imaging AI. Draft guidance, not final. ONC HTI-1 requires certified health IT to expose source attributes for decision-support interventions; enterprise buyers increasingly expect similar transparency. **No FDA clearance is claimed by any PA vendor above.**
- **Payer-side AI denial concern is a trust headwind.** AMA: 61% of physicians fear payer AI increases denials. **Provider-side drafting (helping staff submit completely) is viewed as beneficial; payer-side auto-deny is viewed as adversarial.** pa-packet should market itself explicitly as provider-side, draft-only, human-approved — and never auto-submit or auto-deny.

Sources for §3.4: https://techietory.com/ai-in-healthcare-2026-whats-working-hype-next/ ; https://ai.webtoolverse.com/learn/ai-in-healthcare ; https://www.doctorswhocode.blog/blog/anatomy-of-a-medical-ai-hallucination ; https://physicianaitools.com/companies/infinitus/

### 3.5 Buyer requirements to adopt

**EHR integration:** FHIR R4 + US Core, SMART on FHIR are the baseline for 2027 payer APIs and for EHR app launch. Epic (open.epic.com) and athenahealth both expose FHIR APIs; both require vendor review, not just a FHIR endpoint. **HL7 v2 / X12 still matter:** X12 278 (PA request), 270/271 (eligibility), 275 (attachments) remain the transport for many payers; FHIR PAS maps to X12 278. A 2026 product that only speaks FHIR will not reach payers without a PAS/278 bridge or a clearinghouse partner (Availity/Waystar/Change). Practical bar for a pilot: read-only FHIR access (Patient, Observation, Condition, ImagingStudy, DiagnosticReport, MedicationRequest, ServiceRequest) + SMART launch in the clinic's EHR, or a file/FHIR bulk export if the EHR cannot launch an app. **pa-packet's Synthea-only synthetic data is a strength for demo, but a pilot will require a real EHR sandbox and a BAA before any real PHI flows.** Latency: CRD 5-sec / PAS 15-sec targets set buyer expectations for any real-time check; a drafting agent that takes 30–60 sec per packet is acceptable *if* asynchronous (draft in background, notify on completion), not if it blocks ordering. Note pa-packet's current 17–33 s/case is already in that acceptable async band — but only on synthetic data, via a CLI.

**Security / compliance — the gate, not a checkbox:** HIPAA BAA chain is mandatory before any PHI moves: covered entity → vendor → every subprocessor that touches PHI (LLM provider, hosting, logging, MCP/tool layer, vector store). **Consumer Claude/OpenAI tiers never qualify.** SOC 2 Type II (dated within 12 months) is the de facto minimum for health-system security review; HITRUST r2 is increasingly required by larger systems/payers. ISO 27001 is a plus, not a substitute. Expect: pen-test summary, subprocessor register, data-flow diagram, retention/deletion schedule, breach notification 24–72 hrs, MFA/SSO, RBAC, per-user attribution, minimum-necessary access, exportable audit logs. AI-specific review (2026): HSCC third-party AI risk guide (Apr 2026) — buyers ask for intended use, known risks/limitations, human-oversight design, training-data use (no training on customer data without explicit consent), model versioning, and evaluation results.
Sources: https://www.scalekit.com/blog/healthcare-ai-agent-builders-guide ; https://ai.prettygoodai.com/healthcare-ai-vendor-security-review-what-to-request-beyond-a-hipaa-claim

**Accuracy / grounding / human-in-the-loop / audit:** buyers require every factual claim cited to a source record (pa-packet's core design), human approval before submission (no auto-submit in a pilot), audit trail (who approved, what model/version, what prompt/policy version, what was changed), denial/appeal traceability, and **measured accuracy on the buyer's own data** (not vendor benchmarks). Expect a pilot success bar like: >95% of drafted fields correctly cited, <5% hallucinated/missing-evidence fields, turnaround <X min, approval-rate lift vs baseline — negotiate these in writing before the pilot, and **do not promise an approval-rate lift you cannot control (payer decides).** WISeR / CMS precedent reinforces human-in-the-loop: AI may approve, only a clinician may deny. Mirror that asymmetry: AI drafts, human submits.

**LLM choice, cost, PHI handling:**

- **Claude API BAA:** available via Claude Console / Enterprise; **Free/Pro/Max/Team cannot sign a BAA and must never receive PHI**. Enterprise self-serve: 20-seat minimum, $20/seat/mo billed annually ($4,800/yr) + usage. API (no seat fee) is the usual path for a product like pa-packet. **Batch API, Files/Skills APIs, code execution, web fetch are excluded from Anthropic's BAA coverage** (as of Aug–Nov 2026 summaries) — check Anthropic's current BAA coverage page before using MCP tools that call those features. US-only inference (`inference_geo: "us"`) costs ~1.1×.
- **Indicative token prices (list, Nov–Dec 2026, from secondary pricing compilations — verify on Anthropic's pricing page before quoting):** Claude Sonnet 5.5 $2 / $10 per 1M input/output tokens; Opus 5.5 $4 / $20; Haiku 5.5 $0.10 / $0.50 (≤100k prompts). Example workload (10,000 notes/mo, 5k in + 800 out tokens each): ~$180/mo on Sonnet 5/5.5, ~$9/mo on Haiku 5.5, ~$360/mo on Opus 5.5 (LeanOps, Sep–Nov 2026). For pa-packet, a single MRI packet (FHIR bundle + policy, ~8–15k input tokens) is roughly **$0.02–0.05 on Sonnet, <$0.01 on Haiku** — LLM cost is *not* the bottleneck; EHR integration, security review, and policy maintenance are.
  Sources: https://leanopstech.com/blog/claude-hipaa-compliant-baa/ ; https://leanopstech.com/blog/hipaa-llm-api-cost/ ; https://www.layer3labs.io/guides/is-claude-opus-5-5-hipaa-compliant
- **Alternatives:** OpenAI API BAA (Batch API *is* covered, unlike Claude), Claude via **AWS Bedrock / Google Vertex AI** (BAA via cloud provider, may be easier for a health-system buyer already on AWS/GCP), or **self-hosted / local open model** (no PHI leaves the clinic, but accuracy, maintenance, and validation burden shifts to pa-packet; no verified buyer preference for local vs API in this research — thin evidence). **Do not send PHI to any LLM without a signed BAA covering that exact endpoint/model/feature.**
- **MCP caution:** Anthropic's BAA excludes most MCP/third-party integrations per the Scalekit guide — if pa-packet's MCP tools call external services, those services are in the PHI chain and need their own BAAs or must receive only de-identified/minimum-necessary data. Design MCP tools to run in-process / in the buyer's VPC where possible.

### 3.6 Pricing / business models — mostly opaque

**Evidence is thin: most vendors do not publish prices. 18 of 19 PA vendors reviewed in Dec 2026 publish no price; only Linear Health lists ~$1,000–$8,000/mo.** Cost drivers: auth/case volume (16/19), EHR connections (10), modules bought (7), per-auth fee (7), plan membership (3).
Source: Healthcare Industry Reviews, 3 Dec 2026, https://healthcare-industry-reviews.com/research/prior-authorization-software-pricing-statistics-2026/

Three common models:

1. **Per-authorisation:** $1.50–$4.00 per completed auth (HCCo, unverified industry analysis) — aligns vendor revenue with usage.
2. **Per-provider / per-location subscription:** flat monthly per clinician/site.
3. **Platform / enterprise fee:** negotiated annual contract, often bundled; enterprise PA platforms cited at **$150k–$500k first-year implementation + $75k–$200k/yr recurring** (HCCo, unverified — treat as anecdotal).

Published small-practice examples (verifiable on vendor sites, Dec 2026):

- **Precertly (AI PA copilot, pilot pricing): $299/provider/mo** (Practice tier); Managed +$6/auth; free Check tier. Source: https://shapelessai.com/ai-tools/precertly
- **BillingFreedom (human PA service, medication): $399/mo for 20 PAs (~$20/PA), $599/mo for 35, $799/mo for 50**; appeals count as 2 PAs. Source: https://billingfreedom.com/medication-prior-authorization-services/
- **Auresiq (behavioural-health PA agent): $45 per *approved* authorisation; $0 for denied/withdrawn in pilot.** Source: https://www.auresiq.com/prior-auth
- **EasyPA / PriorAuth Pilot / MedBridge Ops / Approva entry plans: $249–$499/mo** (per Dec 2026 HIR compilation).
- **CoverMyMeds / Availity Essentials: free to providers** (payer/PBM-funded) — but pharmacy/medical-network only, not a drafting tool.

**Go-to-market patterns for a small entrant (sourced patterns, not proven playbook):**

- **Imaging-centre wedge:** Infinx and Confido/Silna target imaging/specialty groups where PA volume is high, CPTs are narrow (e.g. MRI), and payer policies are enumerable. pa-packet's 72148/73721 focus fits this.
- **Pilot paid on results:** Auresiq/Precertly-style 30-day pilot on a slice of real work, pay only for approved/completed packets, no setup fee — lowers buyer risk where SOC 2 / BAA is not yet in place (use synthetic data first, then a BAA-gated pilot).
- **Do not compete on network:** Rhyme/Availity/Waystar win on payer connections; a small entrant cannot replicate that. Win on **draft quality + citations + time saved per packet**, measured in the pilot.
- **Unknown / unverified:** %-of-collections pricing for PA software was **not found** in this research (common for RCM services, not PA software); no verified pa-packet-sized competitor revenue or churn data.

---

## 4. Tech improvements — recommendations

*Recommendations, prioritised. "Done" means verified in the repo; "remaining" means not found / not verified.*

### 4.1 Architecture and stack

1. **Replace the Claude Pro CLI dependency with a proper API layer (P0 for anything beyond demo).** Today `agent.py` shells out to `claude -p` on a Claude Pro plan, with no API key and no SDK. That is un-deployable (needs a logged-in Claude Code session on the server), un-meterable, un-versionable, and — critically — **not BAA-eligible for PHI**. Move to the Anthropic API (or Bedrock/Vertex) behind a BAA, with model + prompt + policy version recorded on every run. Keep the CLI path only as a local dev mode, clearly labelled.
2. **Add a real application server / containerisation (P0).** Today: no Dockerfile, no app container, `uvicorn` on `127.0.0.1:8000`, no TLS/reverse proxy, compose runs FHIR only, Vercel is static-only. Add: `Dockerfile` for the app, compose service for app + FHIR + (later) Postgres, Caddy/Nginx TLS termination, env-based config (12-factor), health-check endpoints. Do not ship the current localhost setup to any user.
3. **Replace local SQLite with Postgres (P1).** `output/app.db` is fine for a single-user demo; it is not concurrent, not backed up off-box by default, and not what a buyer will accept. Migrate the audit log, users, policies and packets to Postgres (or a managed Postgres), with migrations (e.g. Alembic) and a tested restore. Keep SQLite as the offline/dev fallback only.
4. **Make the web app the real product, not a shell (P1).** Vercel currently serves static `web/` with no backend. Either (a) deploy the full stack on a VPS/Render/Fly/Railway with FHIR + app + DB, or (b) keep Vercel as a marketing/demo landing page and host the app separately — but stop implying the Vercel link *is* the app. Add a visible "demo — synthetic data only" banner on every deployed page.
5. **Async drafting + job queue (P1).** 17–33 s/case is acceptable async, unacceptable blocking. Add a background job (Celery/RQ or even a simple DB-backed queue + worker) with status polling, timeouts, retries, and per-run cost/latency logging. This also fixes the current `ThreadPoolExecutor(workers=2)` eval-only parallelism becoming production behaviour by accident.
6. **Observability (P1).** Structured logs, per-run metrics (latency, tokens, cost, tool calls, citation failures, `not_scored` rate), error tracking (e.g. Sentry), and an admin dashboard. Today there is no metrics, no alerting, and run logs live in gitignored `output/` — i.e. they disappear.

### 4.2 FHIR / MCP / agent

7. **FHIR: go beyond local HAPI (P0–P1).** Add a FHIR client abstraction so the same code can talk to (a) local HAPI (dev), (b) Oracle Health open test server (already partially done via `sandbox.py`), (c) Epic sandbox (requires app registration — start the registration now, it takes weeks), and (d) athenahealth sandbox. Support SMART on FHIR launch (read-only scopes first), US Core profiles, and Bulk FHIR export for batch drafting. Validate resources against FHIR R4 schemas; today summarisation is hand-rolled stdlib code with no schema validation.
8. **DTR-shaped drafting (P1).** Reframe the packet as a Da Vinci DTR Questionnaire: policy → FHIR Questionnaire + CQL-style pre-fill rules, draft → human review → QuestionnaireResponse. This makes pa-packet legible to payers/EHRs in 2027 and gives a standards-based answer to "how does this integrate?" — without building PAS submission yet.
9. **CRD-like "is PA needed?" check (P1).** Before drafting, answer: does this payer/CPT even need PA, and which delegated UM vendor (EviCore/AIM/Carelon) reviews it? Myndshft and Rhyme both sell this check; pa-packet currently drafts unconditionally. A wrong "no PA needed" is valuable; a drafted packet for a no-PA-needed case is wasted work.
10. **MCP hardening (P1).** Pin the MCP server to in-process / localhost only, restrict `_get()` to the configured FHIR base URL (today it follows any `http…` URL passed as path), add request timeouts/retries, cap `MAX_RESULTS` per resource type, and log every tool call with patient + run ID. Replace the hand-rolled TOTP with a maintained library (pyotp) and add SSO/SAML for enterprise buyers later.
11. **Model strategy (P1).** Benchmark Haiku vs Sonnet vs Opus on the *new* clinician-labelled set (see §4.3) for accuracy *and* cost: at ~$0.02–0.05/packet on Sonnet vs <$0.01 on Haiku, a Haiku-first + Sonnet-escalation router could cut LLM cost 5–10× with no accuracy loss on easy cases. Add prompt versioning, model version pinning, and a fallback model. Never let a model upgrade silently change outputs in production.

### 4.3 Eval — the highest-leverage tech work

12. **Clinician-labelled, held-out eval (P0).** This is the single most important technical step before any buyer conversation. (a) Get the 3–5 practitioners from the Week 9 plan to complete `docs/label_review.md` — or a fresh sheet — and record reviewer, date, and disagreements. (b) Build a second, held-out set labelled *by clinicians, not Claude*, from *real payer policies* (not the composite), with messy records (contradictory notes, missing X-rays, scanned PDFs). (c) Report per-criterion accuracy, citation precision/recall (does the cited record actually support the answer — the guardrail does *not* check this today), decision accuracy, and confidence intervals — not just totals. (d) Count failed/timeout runs as failures, not `not_scored`.
13. **Adversarial cases (P0).** The current hard cases are boundary-value traps the model already passes. Add: notes that contradict each other, a red-flag symptom mentioned then retracted, therapy documented only in a scanned attachment, a policy clause with an exception, and a case where the correct answer is "insufficient" on *every* criterion. If the model still scores 100%, the test is still too easy.
14. **Commit eval artefacts (P1).** Store `score.json` + run summaries in the repo (or a versioned artefact store) so 352/352 can be re-verified. Today `output/` is gitignored and the logs are not in the repo.
15. **Regression eval in CI (P1).** Run a small, fast, deterministic eval (packet scoring, guardrails, policy parsing — no Claude) on every PR; run the full Claude eval nightly on a schedule, not on push. Add tests for `agent.py` and `mcp_server.py` directly — today neither has a test file.

### 4.4 Security, testing, CI/CD

16. **Security hardening (P0 for any real data; P1 for demo).** Block self-approval in `policies.py` (today it is only recorded); add idle session timeout (today fixed 8 h, no idle timeout); add `Secure` cookie flag + HSTS when TLS lands; add rate limiting on all API routes (today only login lockout); fix `init_db()` silently promoting pre-role accounts to admin; add audit-log export; add a `SECURITY.md`, `LICENSE`, and a data-flow / subprocessor document. No secrets were found in the repo — keep it that way with a pre-commit secret scan (gitleaks/trufflehog) in CI.
17. **Testing (P1).** Raise coverage on `web.py` (largest file, 20 tests — good start, but 35 endpoints), add tests for `agent.py` (mock the CLI), `mcp_server.py` (in-process transport), backup restore failure modes, and policy version conflicts. Add a load test: 10 concurrent drafts, FHIR under load.
18. **CI/CD (P1).** Keep the current push/PR tests; add lint/format (ruff), type checking (mypy, at least on new code), dependency vulnerability scanning (pip-audit / Dependabot), secret scanning, and a deploy pipeline to a staging environment with smoke tests (login → draft → approve → export). Add a `CHANGELOG.md` and semantic versioning / tags — today there are no tags or releases.

### 4.5 Deployment / hosting — a concrete target architecture

*Recommendation, not a verified fact.*

```
Browser → Caddy/Nginx (TLS) → Starlette app (Docker, uvicorn)
                              → Postgres (audit, users, policies, packets)
                              → HAPI FHIR (Docker, or payer/EHR FHIR API)
                              → Anthropic API via BAA (Bedrock/Vertex alternative)
                              → Object storage / backups (encrypted, off-box)
Worker (async drafting) → same DB + FHIR + LLM
```

Host the demo on a single VPS (Fly.io / Railway / Render) with managed Postgres; host a pilot in the buyer's VPC or a HIPAA-eligible cloud (AWS/GCP) with a BAA. Do not host real PHI on Vercel static hosting, on a laptop, or on the current localhost setup.

---

## 5. Product / market improvements — recommendations

### 5.1 Positioning — say what you are *not*

**Recommended positioning (one line):** "Draft-only, citation-grounded MRI prior-auth packets from FHIR — not a decision engine, not a payer network."

- **Provider-side, draft-only, human-approved.** This sidesteps FDA device risk, payer-AI distrust (61% of physicians fear payer AI increases denials — AMA), and the network moats of Rhyme/Availity/Waystar. Never auto-submit, never auto-deny, never claim an approval-rate lift you cannot control.
- **Narrow, then expand.** One workflow (MRI), two CPTs (72148, 73721), one customer type (imaging centres / high-volume orthopaedic-spine groups). Tennr won its wedge on document intake; Infinx on imaging. Breadth killed Olive ($902M raised, shut down Oct 2023).
- **Citations as the product.** Every drafted sentence traceable to a FHIR resource ID + a policy clause, with "insufficient" where evidence is missing. This is the grounding pattern buyers already expect in 2026 (see §3.4) — make it the headline, the demo, and the pilot metric.

### 5.2 Target customer (in order)

1. **Independent imaging centres** (highest PA volume per CPT, narrow policies, no EHR-app bureaucracy, measurable time saved). This is the Infinx wedge and the best fit for 72148/73721.
2. **Orthopaedic / spine specialty groups** (they order the MRIs; they feel the 13 hrs/week burden directly).
3. **Small hospital radiology / utilisation-review teams** (later — needs SOC 2 + EHR integration).
4. **Not yet:** payers (Cohere/Availity territory, opposite side of the transaction), large health systems (HITRUST + Epic integration + procurement cycles a solo founder cannot yet survive), or pharmacy PA (CoverMyMeds/Surescripts territory).

### 5.3 Differentiation vs competitors

| Competitor strength | pa-packet's answer |
|---|---|
| Cohere/Availity: payer-side auto-approval at plan scale | Don't compete — be the provider-side draft they *receive*, clean and cited, so their auto-approval can actually approve it |
| Rhyme/Waystar/Availity: payer network | Don't compete on network — win on draft quality + citations + minutes saved per packet, measured in the pilot |
| Tennr: fax/document intake | Complement — Tennr routes referrals; pa-packet drafts the clinical packet from the FHIR record. A partnership is more plausible than a fight. |
| Infinitus: AI voice calls to payers | Complement — voice checks status; pa-packet drafts the packet. Different layer. |
| AKASA/Candid/SmarterDx: enterprise RCM suites | Don't compete on breadth — be the cheap, narrow, auditable MRI draft tool they don't sell standalone |
| athenahealth/Epic native ePA | Don't compete inside the EHR — be the tool for the imaging centres and groups *outside* Epic/athena, or the pre-EHR draft that feeds their CRD/DTR flow |

**What pa-packet has that most competitors do not advertise:** a public, checkable eval design (cases + criteria + scorer in the repo), an append-only audit log, and a human-approval gate as a first-class feature rather than a checkbox. Keep those visible; they are trust assets.

### 5.4 Pricing (recommendation, grounded in §3.6)

Do not publish enterprise pricing. For a pilot, copy the small-entrant pattern that is actually published:

- **Pilot:** 30 days, no setup fee, on a slice of real work (e.g. 50–100 MRI packets), synthetic-data demo first, then BAA-gated real data. Success criteria agreed in writing *before* the pilot (citation accuracy, minutes saved, staff satisfaction — not approval rate).
- **Paid pilot / early pricing:** per-completed-packet, e.g. **$3–$6 per completed packet** (above the $1.50–$4.00 per-auth range cited for generic PA software, justified by drafting + citations; below the ~$16–$20/PA human-service price), or **$249–$499/mo per location** (the entry-plan band published by EasyPA/PriorAuth Pilot/MedBridge Ops/Approva). Auresiq's "$45 per *approved* authorisation, $0 for denied/withdrawn" is a bolder variant — only offer it if you can afford to be paid on payer decisions.
- **Later:** per-provider/month subscription + per-auth overage, with an annual platform fee once SOC 2 + EHR integration land. Do not offer %-of-collections — no verified precedent was found for PA software.
- **Cost reality check:** LLM cost is ~$0.02–0.05/packet on Sonnet, <$0.01 on Haiku. At $3–$6/packet, gross margin on LLM cost is >98%. The real costs are EHR integration, security review, policy maintenance, and support — price for those, not for tokens.

### 5.5 Go-to-market (recommendation)

1. **Finish Weeks 9–10 first:** 3–5 practitioner reviews (label_review.md completed, with names/dates), billing-staff interviews from Week 1 (still undone), demo video, write-up. A 2-minute video of a cited draft being approved is worth more than a feature list.
2. **One imaging centre, one payer, one CPT.** Pick the centre's highest-volume payer for lumbar MRI, get that payer's *actual* policy (not the composite), build the policy as a versioned criteria file, and run the pilot on that slice only.
3. **Measure and publish (with permission):** minutes per packet before/after, citation accuracy on the buyer's data, staff NPS. This is the only marketing that matters in this market — vendor benchmarks are distrusted.
4. **Standards as distribution:** Epic App Market / athenahealth marketplace listing (long lead time — start the application now), Da Vinci Connectathon participation, and a public DTR-compatible Questionnaire export. These are cheaper than a sales team.
5. **Do not:** cold-sell to payers, build a fax machine, build a payer network, or add CPTs before the first pilot proves the MRI wedge. Each new CPT is a new policy, a new eval set, and a new clinician review — budget accordingly.

### 5.6 What still needs verification (open questions)

- Payer-specific coverage policies for **72148 and 73721** — e.g. Aetna/EviCore, UHC, BCBS, Medicare LCDs — and which delegated UM vendor (EviCore, AIM, Carelon) actually reviews each. Do not hard-code policy text without fetching the payer's current policy.
- Whether any 2026 CMS enforcement / delay changes CMS-0057-F dates.
- Current Anthropic BAA coverage page (MCP/tools exclusions change frequently) and current Claude pricing — verify on Anthropic's site before quoting.
- Veradigm / Infinx / Waystar pricing and funding — not verified in this research.
- Whether a buyer will accept a Claude-API BAA, or requires Bedrock/Vertex — ask the first pilot prospect directly.

---

## 6. Pre-launch checklist — prioritised

### P0 — Blockers: do not launch / do not touch real PHI until done

| # | Item | Status |
|---|---|---|
| P0-1 | **Clinician validation.** 3–5 practitioners complete `label_review.md` (or a fresh sheet), with reviewer names, dates, and disagreements recorded. No clinician review is documented today. | Remaining — Week 9 plan, unchecked |
| P0-2 | **Held-out, clinician-labelled eval** from real payer policies, with per-criterion + citation-precision reporting, failures counted as failures. Current eval is 100% on Claude-written labels. | Remaining |
| P0-3 | **Billing-staff interviews** (Week 1, 10 questions in `week1_brief.md`). Still "not done yet". | Remaining |
| P0-4 | **Replace Claude Pro CLI with a BAA-covered API path** (Anthropic API / Bedrock / Vertex). Consumer Claude tiers must never receive PHI. | Remaining — CLI-only today |
| P0-5 | **Real payer policy, not composite.** At least one payer's actual 72148 or 73721 policy, versioned, with source URL and retrieval date. Current criteria are explicitly "not any payer's actual policy". | Remaining |
| P0-6 | **Production hosting.** Dockerised app + Postgres + TLS + env config; retire localhost-only deployment for any user-facing use. Vercel static-only is not the app. | Remaining |
| P0-7 | **HIPAA groundwork.** BAA chain mapped (LLM, hosting, logging), data-flow diagram, retention/deletion schedule, `SECURITY.md` + `LICENSE`, breach-notification plan. No HIPAA/BAA docs exist in the repo today. | Remaining |
| P0-8 | **Security fixes.** Block policy self-approval, fix `init_db()` admin promotion, add idle session timeout + `Secure` cookie flag, rate-limit API routes, pre-commit secret scan. | Remaining (no secrets found — good — but the code gaps are verified) |
| P0-9 | **Demo honesty.** Every deployed page labelled "research demo — synthetic data only"; never quote 100% eval scores to a buyer without the §2 caveats. | Remaining |

### P1 — Required for a credible paid pilot

| # | Item | Status |
|---|---|---|
| P1-1 | EHR sandbox access: Epic app registration started; Oracle Health test import hardened; SMART on FHIR read-only launch. | Partial — Oracle test import done; Epic explicitly excluded |
| P1-2 | DTR-shaped Questionnaire export + CRD "is PA needed?" check. | Remaining |
| P1-3 | Async drafting + job queue, with latency/cost/token metrics per run. | Remaining (eval-only ThreadPool today) |
| P1-4 | Postgres migration + tested backup/restore off-box. | Remaining — local SQLite + local backups today |
| P1-5 | SOC 2 Type II process started (12-month observation period — start early; do not wait for a buyer to ask). | Remaining |
| P1-6 | Model router: Haiku-first + Sonnet escalation, prompt/model version pinning, cost logging. | Remaining |
| P1-7 | Tests for `agent.py` + `mcp_server.py`; deterministic eval in CI; nightly Claude eval. | Partial — 57 tests, but no agent/MCP test files, no Claude in CI |
| P1-8 | Pilot contract template: success criteria, pricing ($3–$6/packet or $249–$499/mo/location), data handling, exit criteria. | Remaining |
| P1-9 | Demo video + write-up (Week 10 plan). | Remaining |

### P2 — Before scale / enterprise sales

| # | Item | Status |
|---|---|---|
| P2-1 | PAS (`Claim/$submit`) connector for at least one payer, or a clearinghouse partnership (Availity/Waystar). | Remaining — no submission code at all |
| P2-2 | HITRUST r2 (only if a large system requires it), pen test, SSO/SAML. | Remaining |
| P2-3 | Additional CPTs/policies, each with its own clinician-labelled eval set. | Remaining — 2 CPTs only |
| P2-4 | Denial/appeal workflow (80.7% of appealed MA denials are overturned — KFF, Jan 2026 — appeals are a real product surface). | Remaining |
| P2-5 | Multi-tenant isolation, per-tenant audit export, subprocessor register. | Remaining |

### Already done — verified strengths to protect

- Citation guardrails + re-checking (`guardrails.py`, `packet.py`, `agent.py`)
- Append-only audit log (SQLite triggers, review state rebuilt from log)
- Policy versioning with approval gate + optimistic concurrency
- TOTP 2FA + scrypt passwords + login lockout + security headers
- Backup/restore with safety backup + zip traversal guard, `KEEP = 14`
- Pinned deps + pinned FHIR version, CI on every push/PR
- No hardcoded secrets found; `.gitignore` covers `.env` / `output/` / `.venv/`
- 69-case eval set + criteria files + deterministic scorer, all in-repo and checkable
- Printable label-review sheet ready for clinicians (`docs/label_review.md`)

---

## 7. Risks and blockers — the honest list

1. **Synthetic-only evidence.** Everything proven so far is on Synthea data and composite policies. Real records are messier (contradictions, scanned PDFs, missing X-rays) and real payer policies have exceptions. Expect accuracy to drop on first real data — budget for that, and do not promise otherwise.
2. **100% eval scores.** As the repo's own doc says, "these cases still do not separate a good agent from a weak one." Quoting 352/352 or 267/267 to a buyer without caveats would be misleading and would destroy trust when the first real case fails.
3. **No clinician validation.** Zero documented clinician review, zero billing-staff interviews. This is the single biggest credibility gap — bigger than any technical gap.
4. **Claude-plan dependency.** The product today only runs on a logged-in Claude Pro plan via CLI. That is a demo dependency, not a product dependency; it blocks deployment, metering, and HIPAA compliance in one stroke.
5. **Vercel static-only + localhost app.** There is no production deployment. Anyone who clicks the Vercel link gets a shell, not the app. Do not demo the Vercel link as the product.
6. **Local SQLite (`output/app.db`).** Single-user, single-machine, gitignored. A lost laptop is a lost database (backups are local too, unless `PA_BACKUP_DIR` is set off-box).
7. **No real payer/EHR path.** No PAS, no X12 278, no Epic registration, no clearinghouse. The "last mile" — getting a packet *to* a payer — is entirely unbuilt, and it is where competitors' moats live.
8. **Compliance vacuum.** No BAA, no SOC 2, no HIPAA docs, no licence. A health-system security review would stop at the first page. Start SOC 2 early — the observation period cannot be rushed.
9. **Crowded, funded market.** Cohere (~$200M), Candid ($219M), AKASA ($205M), Tennr ($162M) and the EHR incumbents are all selling into the same burden. The wedge must stay narrow; breadth is how Olive died.
10. **Policy maintenance burden.** Payer policies change; a composite policy goes stale silently. Each CPT × payer is an ongoing maintenance commitment, not a one-time file. Budget a policy-update process (source, retrieval date, diff, re-eval) from the start.

---

## Sources

### Repo (verified 9 Dec 2026, HEAD `a3f741f`)
- `parit9609/pa-packet` — README.md, `docs/eval_results.md`, `docs/week1_brief.md`, `docs/label_review.md`, `criteria/lumbar_mri_sample.json`, `criteria/knee_mri_sample.json`, `eval/cases.json`, `requirements.txt`, `docker-compose.yml`, `vercel.json`, `.github/workflows/tests.yml`, `pa_packet/*.py`, `web/*`, `scripts/*`, `tests/*`. Accessed read-only via GitHub MCP.

### Market / regulation / competitors (accessed 9 Dec 2026)
- Emergen Research, Prior Authorization Automation Market, https://www.emergenresearch.com/industry-report/prior-authorization-automation-market
- Credence Research, US Prior Authorization Automation Software Market, https://www.credenceresearch.com/report/us-prior-authorization-automation-software-market
- Strategic Revenue Insights, Digital Automated Prior Authorization Market, https://strategicrevenueinsights.com/industry/digital-automated-prior-authorization-market
- Verified Research Insights, Prior Authorization Software Market, https://www.verifiedresearchinsights.com/industry-report/prior-authorization-software-market/
- Worldwide Market Reports, Prior Authorization Automation Market, https://www.worldwidemarketreports.com/market-insights/prior-authorization-automation-market-1001705
- AMA, 2025 Prior Authorization Physician Survey, https://www.ama-assn.org/system/files/prior-authorization-survey.pdf
- AMA news, 18 May 2026, https://Www.ama-assn.org/print/pdf/node/161416
- KFF, "Medicare Advantage Insurers Made Nearly 53 Million Prior Authorization Determinations in 2024", Jan 2026, https://www.kff.org/medicare/medicare-advantage-insurers-made-nearly-53-million-prior-authorization-determinations-in-2024/
- CAQH 2025 Index Chartbook, https://index.dataspring.com/hubfs/2025-26_Index_Dashboard/AskTheIndex_KnowledgeBase/2025%20CAQH%20Index%20Report%20Chartbook.pdf
- Healthcare Industry Reviews (compiling CAQH), 3 Dec 2026, https://healthcare-industry-reviews.com/research/prior-authorization-software-pricing-statistics-2026/
- CMS, Interoperability and Prior Authorization Final Rule (CMS-0057-F) fact sheet, https://www.cms.gov/newsroom/fact-sheets/cms-interoperability-prior-authorization-final-rule-cms-0057-f
- CMS deck, 26 Mar 2024, https://www.cms.gov/files/document/cms-interoperability-and-prior-authorization-final-rule-presentation-3-26-24.pdf
- Medblocks, FHIR Prior Authorization, https://medblocks.com/blog/fhir-prior-authorization
- Deedglass, Da Vinci CRD/DTR/PAS Explained, https://deedglass.com/blog/da-vinci-crd-dtr-pas-explained
- HealthEdge, HL7 Da Vinci conformance, https://healthedge.com/blog/why-full-hl7-da-vinci-conformance-is-the-smarter-build-strategy-for-prior-authorization-apis/
- CMS, 2026 Interoperability Standards / Prior Authorization for Drugs Proposed Rule (CMS-0062-P), https://www.cms.gov/newsroom/fact-sheets/2026-cms-interoperability-standards-prior-authorization-drugs-proposed-rule
- GAO B-337994 (WISeR), https://www.gao.gov/products/b-337994
- Cohere Health Series C, Digital Health News, May 2025, https://www.digitalhealthnews.com/cohere-health-raises-90-mn-in-series-c-funding-to-scale-ai-driven-clinical-intelligence-platform
- Availity AuthAI, https://www.availity.com/AuthAI/
- Autonomize AI Series A, FinTech Global, 18 Jun 2025, https://fintech.global/2025/06/18/healthcare-ai-startup-autonomize-ai-secures-28m-series-a/
- Infinitus Systems Series C, MobiHealthNews, https://www.mobihealthnews.com/news/infinitus-systems-raises-515m-automating-healthcare-calls
- athenahealth, Authorization Management / ePA help, https://help.athenahealth.com/Ohelp/Content/Features/C_Authorization_Management_ePA_A.htm
- LeanOps, Claude HIPAA / BAA, https://leanopstech.com/blog/claude-hipaa-compliant-baa/ ; Claude HIPAA LLM cost, https://leanopstech.com/blog/hipaa-llm-api-cost/
- Scalekit, Healthcare AI Agent Builders Guide, https://www.scalekit.com/blog/healthcare-ai-agent-builders-guide
- Techietory, AI in Healthcare 2026, https://techietory.com/ai-in-healthcare-2026-whats-working-hype-next/
- Precertly pricing, https://shapelessai.com/ai-tools/precertly
- BillingFreedom pricing, https://billingfreedom.com/medication-prior-authorization-services/
- Auresiq pricing, https://www.auresiq.com/prior-auth

*Uncertainty note: market-size, funding-total and pricing figures are secondary-source estimates; vendor claims (auto-approval rates, provider counts, time saved) are vendor claims, not independently verified. Where a figure could not be verified it is marked as such in the text above.*

---

*End of report. No files in the repo were changed, nothing was posted to GitHub, and no launch readiness is claimed.*
