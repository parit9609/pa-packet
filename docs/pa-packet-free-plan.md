# pa-packet — Free-only plan ($0 extra spend)

**Date:** 9 December 2026
**Constraint from Parit:** no spend on APIs. Everything must be free.
**Scope this plan covers:** the synthetic-data demo / research prototype only. It does NOT make pa-packet ready for real patient data.

## The honest trade-off, first

There is no free, HIPAA-compliant way to run real PHI through a hosted LLM.

- A BAA-covered API (Anthropic API, Bedrock, Vertex, OpenAI API) is paid. There is no free BAA tier.
- SOC 2, HITRUST, a pen test, and a paid HIPAA-eligible host are all paid.
- Free API tiers (Gemini free tier, Groq free tier, Hugging Face free inference, Together free credits) have no BAA, rate limits, and can change or disappear. They are fine for synthetic demo data only — never for real PHI.

So with a $0 budget, the launch changes shape:

**Launch as:** a free, open, synthetic-only demo + portfolio / research project.
**Do NOT launch as:** a commercial product handling real patient data, a paid pilot on real PHI, or a product sold to a clinic/hospital.

That is not a failure — it is the correct scope until there is budget, a sponsor, or a BAA-covered partner. The demo can still prove the idea, get clinician feedback, and win the first pilot conversation later.

## What stays free already

- Python, Starlette, Uvicorn, MCP — free / open source
- HAPI FHIR in Docker, Synthea — free
- GitHub, GitHub Actions — free for this size
- Vercel Hobby — free for the static `web/` pages only (not the app)
- SQLite, local backups — free
- `pyotp` (to replace the hand-rolled TOTP), `ruff`, `mypy`, `pip-audit`, `gitleaks` — free

## Model options at $0

### Option A — Keep what you already have: Claude Code CLI (recommended for now)
- **Cost:** $0 extra. It runs on your existing Claude plan, no API key, no per-token bill.
- **How:** keep `agent.py` exactly as it is — `claude -p`, Sonnet default, tools restricted to pa-packet only.
- **Limits:** only works where you are logged into Claude Code. It cannot run on a server, cannot be metered, and must never receive real PHI.
- **Best for:** demo, eval, clinician review, Week 9–10 work.

### Option B — Local open model with Ollama (free, and the only free way to keep data on your machine)
- **Cost:** $0. Ollama + a local model, e.g. Llama 3.1 8B, Qwen 2.5 7B/14B, or Mistral 7B.
- **How:** run Ollama locally, add a second agent backend in `agent.py` that calls the local model with the same 5 MCP tools and the same citation re-check in `packet.py` / `guardrails.py`. Keep the Claude CLI path as the reference.
- **Limits:** accuracy will almost certainly drop vs Sonnet/Opus. You must re-run the 69-case eval on the local model and publish the real score — do not assume it will also be 100%. It will be slower on a laptop without a GPU, and prompt/model versioning still matters.
- **Best for:** proving the product does not depend on Claude, and for a fully offline demo where no data leaves the machine.

### Option C — Free hosted tiers for synthetic demo only (do not use for PHI)
- Examples: Google AI Studio free tier (Gemini), Groq free tier, Hugging Face Inference free tier.
- **Cost:** $0 while credits / rate limits last, but they are not guaranteed and not BAA-covered.
- **Limits:** rate limits, model changes, no BAA, no SLA. Only for synthetic data.
- **Best for:** a quick comparison run against Claude on the 69 synthetic cases, not as the product's backend.

**Recommendation:** Option A for the demo and clinician work now. Add Option B as a parallel, clearly labelled local-model experiment — run the eval, keep the score, and only promote it if it is close enough on citation accuracy.

## Hosting at $0

Do not pay for a host yet. Pick one of these free paths for the demo:

1. **Local only (simplest, $0):** Docker Compose with HAPI FHIR + the Starlette app + Postgres in Docker, all on your laptop. Demo over screen share / video. No public URL, no TLS problem, no hosting bill.
2. **Oracle Cloud Always Free (best free public host, $0):** 2 Ampere ARM VMs + free storage, always-free tier. Host the Docker stack there, add Caddy for free TLS (Let's Encrypt). This is the only genuinely free way to have a public demo URL with a backend. It is still not HIPAA-eligible for real PHI without a BAA / paid tier — synthetic demo only.
3. **Vercel Hobby ($0):** keep it for what it already does — static `web/` pages only. Do not present it as the app.

**Do not use:** Render / Railway / Fly free trials that expire and then bill, or a paid Postgres add-on. If a free tier asks for a card, treat it as a future cost and skip it for now.

**Database at $0:** Postgres in Docker (free, open source) replaces local SQLite when you move off localhost. Keep SQLite as the offline dev fallback only. Migrations with Alembic are free.

## Revised pre-launch checklist — free-only version

### P0 — free, do these before any public demo
- [ ] Clinician validation: get 3–5 practitioners to complete `docs/label_review.md`, with names, dates, disagreements recorded. Cost: $0, time only.
- [ ] Billing-staff interviews from Week 1 (10 questions in `docs/week1_brief.md`). Cost: $0.
- [ ] Held-out eval: clinician-labelled cases from a real payer policy (public guideline text, not the composite), messy records, per-criterion + citation-precision reporting. Count failed/timeout runs as failures, not `not_scored`.
- [ ] Demo honesty: every deployed page labelled "research demo — synthetic data only". Never quote 100% eval scores without the caveats.
- [ ] Security fixes that cost $0: block policy self-approval, fix `init_db()` silently promoting pre-role accounts to admin, add idle session timeout + `Secure` cookie flag when TLS lands, rate-limit API routes, add `LICENSE`, `SECURITY.md`, pre-commit secret scan (gitleaks).
- [ ] Replace hand-rolled TOTP with `pyotp` (free).

### P1 — free, for a credible demo
- [ ] Postgres in Docker + tested backup/restore off-box (copy backups to a second disk / free object storage you already have).
- [x] Async drafting + job queue (DB-backed queue + worker, no paid service), with latency/token/cost logging. Done 2026-12-15: `pa_packet/jobs.py`.
- [ ] Tests for `agent.py` + `mcp_server.py` (mock the CLI), deterministic eval in CI, `ruff` + `mypy` + `pip-audit` in GitHub Actions.
- [x] DTR-shaped Questionnaire export + CRD-style "is PA needed?" check (design work, no paid dependency). Done 2026-12-15: `pa_packet/dtr.py`, `pa_packet/crd.py`; the CRD rules are demo rules, not a payer's list.
- [ ] Demo video + write-up (Week 10). Cost: $0.

### What stays blocked at $0 — do not pretend otherwise
- Real PHI pilot — needs BAA-covered LLM + HIPAA-eligible hosting.
- SOC 2 Type II — paid audit, 12-month observation period.
- HITRUST, pen test, SSO/SAML for enterprise buyers — paid.
- PAS / X12 278 submission, Epic App Market listing — registration / partner costs and lead time, not free to complete.
- Real payer policy maintenance at scale — time cost, and each new CPT × payer needs its own clinician-labelled eval.

## What to do next, in order, all free

1. Finish Weeks 9–10: clinician reviews + billing interviews + demo video.
2. Move the app to Docker + Postgres locally, with Caddy/TLS only if you put it on Oracle Always Free.
3. Run the local-model experiment (Option B) on the 69 cases and record the honest score.
4. Only then talk to an imaging centre about a synthetic-data demo — no real PHI, no paid pilot, no promises on approval rates.

## Costs to expect later (so $0 now is a choice, not a surprise)

When / if there is budget, the first paid items in order are usually:
1. BAA-covered LLM API usage — at ~$0.02–0.05 per packet on Sonnet, this is small; the BAA is the gate, not the token bill.
2. HIPAA-eligible hosting + managed Postgres.
3. SOC 2 audit.

None of those are needed for a synthetic-only demo, clinician feedback, or a portfolio launch.
