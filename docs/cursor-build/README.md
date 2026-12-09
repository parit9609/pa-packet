# pa-packet — Build it in Cursor with Claude

**Repo:** `parit9609/pa-packet`, branch `cursor/p0-security-honesty`
**Budget:** $0 extra. No paid API, no paid hosting, no paid service.
**Scope:** synthetic data only. Never real patient data / real PHI.

## Files in this branch

- `docs/pa-packet-free-plan.md` — the free-only plan ($0, synthetic demo only)
- `docs/pa-packet-market-tech-review.md` — market & technology review, 9 Dec 2026
- `docs/cursor-build/CURSOR_PROMPT_PHASE1.md` — paste this into Cursor Agent, Phase 1 only
- `docs/cursor-build/TASKS_P0_P1.md` — full P0 + P1 checklist
- `.cursor/rules/pa-packet.mdc` — Cursor rules: $0 only, synthetic only, citation rule, small steps

## Start in Cursor — 5 minutes

1. Clone / check out this branch:
   ```bash
   git clone https://github.com/parit9609/pa-packet.git
   cd pa-packet
   git checkout cursor/p0-security-honesty
   ```
2. Open the folder in Cursor.
3. In Cursor, open **Settings > Models**, turn on a Claude model — choose **Claude Sonnet**.
4. Open Agent chat: **Cmd+I on Mac / Ctrl+I on Windows**, mode **Agent**.
5. Attach `README.md`, `docs/pa-packet-free-plan.md` and `.cursor/rules/pa-packet.mdc`, then paste the prompt in `docs/cursor-build/CURSOR_PROMPT_PHASE1.md`.

## Build order — do not skip ahead

**Phase 1 — P0 security + honesty (start here)**
See `CURSOR_PROMPT_PHASE1.md`: `pyotp` TOTP, block policy self-approval, fix `init_db()` admin promotion, session hardening, API rate-limiting, `LICENSE` / `SECURITY.md` / gitleaks, demo honesty labelling.

**Phase 2 — Docker + Postgres locally**
**Phase 3 — Tests + CI**
**Phase 4 — Local Ollama experiment (only after Phase 1–2)**

See `TASKS_P0_P1.md` for the full checklist.

**Blocked at $0 — do not build these yet:** real PHI pilot, BAA-covered API, SOC 2, HITRUST / pen test, PAS / X12 278 submission, Epic listing.

## After each Cursor session

```bash
python -m unittest discover -s tests -v
python -m py_compile pa_packet/*.py
```

Commit on this branch and open a pull request to `main`. Do not merge a phase without the tests passing.
