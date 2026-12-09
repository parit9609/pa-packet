# Cursor Agent prompt — Phase 1: P0 security + honesty

Paste this whole prompt into Cursor Agent (Cmd/Ctrl+I, Agent mode, Claude Sonnet), with `README.md`, `pa-packet-free-plan.md` and `.cursor/rules/pa-packet.mdc` attached.

---

You are working in the repo `parit9609/pa-packet`, branch `cursor/p0-security-honesty`.

Context, read first:
- `README.md` — this is a prior-authorisation documentation agent on synthetic patient data only. It drafts MRI prior-auth packets from FHIR records, cites a record ID per answer, says "insufficient" when evidence is missing, and nothing is submitted without human approval.
- `pa-packet-free-plan.md` — $0 budget. No paid API, no paid hosting. Synthetic demo only, never real PHI.
- `.cursor/rules/pa-packet.mdc` — hard rules for this repo.

Do Phase 1 only. Do not start Docker/Postgres, Ollama, or any paid/BAA work.

## Tasks, in order

### 1. Replace hand-rolled TOTP with `pyotp`
- File: `pa_packet/web.py` — find the hand-rolled RFC 6238 TOTP (HMAC-SHA1, 6 digits, 30-second steps, ±1 step drift, replay blocked via `totp_last`).
- Add `pyotp` to `requirements.txt`, pinned.
- Replace the hand-rolled verify/generate code with `pyotp`, keeping the same behaviour: 6 digits, 30-second steps, ±1 step, replay blocked.
- Keep existing user TOTP secrets working if the format allows it; if not, say so explicitly and add a one-time re-enrol path for the admin, do not silently break logins.
- Add/extend tests in `tests/test_web.py` for a valid code, an expired code, and a replayed code.

### 2. Block policy self-approval
- File: `pa_packet/policies.py` — `save_draft` / `approve` currently records self-approval, it does not block it.
- Block it: the user who drafted a policy version must not be able to approve that same version. Return a clear error to the API caller.
- Add a test in `tests/test_policies.py`: draft as user A, approve as user A must fail; approve as user B must succeed.

### 3. Fix `init_db()` silently promoting pre-role accounts to admin
- File: `pa_packet/web.py` — `init_db()`.
- Do not silently promote any pre-role account to admin. The first account creation must be explicit, or the account must stay at the lowest safe role until an existing admin promotes it.
- Add a test that creates a pre-role account and checks it is NOT admin after `init_db()`.

### 4. Session hardening
- File: `pa_packet/web.py`.
- Add an idle session timeout (30 minutes of inactivity, in addition to the existing 8-hour absolute expiry in `SESSION_SECONDS = 8*3600`).
- Add the `Secure` cookie flag when the app is served over TLS. Keep it working on localhost over plain HTTP for local dev — flag on only when TLS is in use, and say in a code comment how that is detected.
- Do not change the session token format (`secrets.token_urlsafe(32)`, SHA-256 hash stored).

### 5. Rate-limit the API routes
- File: `pa_packet/web.py` — the ~35 `/api/*` endpoints.
- Rate-limit login first (in addition to the existing ≥5 `login_failed` rows in 15 minutes lockout), then the other write endpoints. Use only stdlib / already-free dependencies — do not add a paid service or Redis.
- Return HTTP 429 with a clear message when limited. Add a test for login rate-limiting.

### 6. Add LICENSE, SECURITY.md, and a secret scan
- Add a `LICENSE` file (MIT, unless the repo owner says otherwise — ask me before choosing a different licence).
- Add `SECURITY.md`: synthetic data only, no real PHI, how to report a security issue, no API keys in the repo.
- Add `gitleaks` as a pre-commit hook (`.pre-commit-config.yaml` + instructions in `README.md`). Do not commit any secret. Check `git log` history is clean of secrets before you finish this step and report what you found.

### 7. Demo honesty labelling
- Every user-facing page in `web/` (`index.html`, `app.html`, `login.html`) and the `README.md` must clearly say: "Research demo — synthetic data only".
- Never quote the 100% eval scores (352/352, 84/84, 267/267 in `docs/eval_results.md`) on any deployed page without the caveat next to them: labels were written with Claude, no clinician has reviewed them yet, 100% proves consistency not accuracy.
- If a page already says this, leave it and tell me where.

## Rules for this session

- Small steps. One task at a time, run the tests after each task, tell me the result before moving on.
- Do not change `pa_packet/agent.py`, `pa_packet/mcp_server.py`, `pa_packet/evaluation.py`, `criteria/*.json`, or `eval/cases.json` in this phase.
- Do not change the 5 MCP tools, the citation rule (every met / not_met answer cites a record ID), or the `approve_if` logic in `pa_packet/packet.py`.
- Do not add any paid dependency, API key, or hosted service. Everything must run free and locally.
- Do not invent numbers, sources, or clinician feedback. If a fact is not in the repo or the attached plan, say so.
- At the end, give me: what changed per file, the test command and its result, and what is still not done from Phase 1.
