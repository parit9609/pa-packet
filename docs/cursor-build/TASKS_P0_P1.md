# pa-packet — P0 + P1 tasks for Cursor + Claude

Source: `pa-packet-free-plan.md` + `pa-packet-market-tech-review.md`, 9 Dec 2026.
Budget: $0. Scope: synthetic demo only.

## Phase 1 — P0, free, do first
Prompt to paste: `CURSOR_PROMPT_PHASE1.md`

| # | Task | Files | Done when |
|---|---|---|---|
| 1.1 | Replace hand-rolled TOTP with `pyotp` | `pa_packet/web.py`, `requirements.txt`, `tests/test_web.py` | Valid / expired / replayed codes tested; existing secrets still work or a re-enrol path is documented |
| 1.2 | Block policy self-approval | `pa_packet/policies.py`, `tests/test_policies.py` | Drafter cannot approve own version; second user can |
| 1.3 | Fix `init_db()` promoting pre-role accounts to admin | `pa_packet/web.py`, `tests/test_web.py` | Pre-role account is NOT admin after `init_db()` |
| 1.4 | Idle session timeout (30 min) + `Secure` cookie on TLS | `pa_packet/web.py` | Idle timeout tested; localhost HTTP still works |
| 1.5 | Rate-limit API routes, login first | `pa_packet/web.py`, `tests/test_web.py` | 429 returned when limited; stdlib / free only, no Redis / paid service |
| 1.6 | Add LICENSE, SECURITY.md, gitleaks pre-commit | root, `.pre-commit-config.yaml`, `README.md` | No secrets in history; hook documented |
| 1.7 | Demo honesty labelling | `web/index.html`, `web/app.html`, `web/login.html`, `README.md` | Every page says "Research demo — synthetic data only"; 100% scores never quoted without the Claude-labels caveat |

## Phase 2 — P1, free, local Docker + Postgres
Do only after Phase 1 tests pass.

- Add `Dockerfile` for the Starlette app. Extend `docker-compose.yml` — currently FHIR only — with app + Postgres in Docker. Keep FHIR pinned at `hapiproject/hapi:v9.0.0-1`.
- Keep SQLite as offline dev fallback only. Add Alembic migrations (free) if the schema changes.
- Test backup/restore off-box: copy a backup from `output/backups/` to a second disk and restore it. Record the steps in `README.md`.
- Caddy + free TLS (Let's Encrypt) only if you put it on Oracle Cloud Always Free. Do not use a free trial that expires and then bills.
- Do not present Vercel Hobby as the app — it serves static `web/` only.

Done when: `docker compose up` brings up FHIR + app + Postgres, login works, a packet drafts, and a backup restores.

## Phase 3 — P1, free, tests + CI
- Add tests for `pa_packet/agent.py` and `pa_packet/mcp_server.py`, mocking the `claude -p` CLI — do not call Claude in CI.
- In `pa_packet/evaluation.py`: count failed / timed-out Claude runs as failures, not `not_scored`.
- Add `ruff` + `mypy` + `pip-audit` to `.github/workflows/tests.yml`.
- Add deterministic eval in CI where possible without Claude.

Done when: `python -m unittest discover -s tests -v` passes locally and in CI, and a failed eval run lowers the score instead of disappearing.

## Phase 4 — P1, free, local Ollama experiment
Do only after Phase 1–2. Keep Claude CLI as the reference.

- Run Ollama locally (e.g. Llama 3.1 8B, Qwen 2.5 7B/14B, or Mistral 7B — $0, data stays on the machine).
- Add a second agent backend in `pa_packet/agent.py` that calls the local model with the same 5 MCP tools and the same citation re-check in `packet.py` / `guardrails.py`.
- Re-run the 69 cases in `eval/cases.json` on the local model. Publish the real score in `docs/eval_results.md` — do not assume 100%.
- Only promote the local model if it is close enough on citation accuracy.

Done when: a local-model eval run exists, with per-criterion + citation-precision reporting, and the score is recorded honestly.

## Non-code P0 — free, in parallel with Phase 1
These are not Cursor coding tasks. They are the other half of launch readiness:

- Clinician validation: 3–5 practitioners complete `docs/label_review.md`. Use the review pack in `workspace/your_files/pa-packet-clinician-review-pack/clinician-review-pack-pa-packet.docx`.
- Billing-staff interviews: 10 questions in `docs/week1_brief.md` — still not done as of 9 Dec 2026.
- Held-out eval: clinician-labelled cases from a real payer policy (public guideline text, not the composite), messy records, per-criterion reporting.
- Demo video + write-up (Week 10 in the README plan).

## Blocked at $0 — do not start
Real PHI pilot, BAA-covered LLM API, SOC 2, HITRUST / pen test, enterprise SSO, PAS / X12 278 submission, Epic App Market listing. These need budget, a sponsor, or a BAA-covered partner.
