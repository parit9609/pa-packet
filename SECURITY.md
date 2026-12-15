# Security

PA-Packet is a **research demo — synthetic data only**. It is not built or certified for real patient data:
there is no HIPAA business associate agreement, no security audit and no production hardening.

## Rules for everyone who works on it
- **No real patient data, ever.** Not in the app, the FHIR server, tests, test cases, issues or screenshots. Every
  patient is made up (Synthea, or typed into the app after ticking "this is a made-up patient").
- **No API keys or secrets in the repository.** Claude runs through Claude Code on your own Claude plan; the agent
  removes `ANTHROPIC_API_KEY` from its environment. `.env` and `output/` (accounts, sessions, audit log, backups)
  are git-ignored. A gitleaks scan runs before each commit once the hook is installed (see the README).
- **Nothing is submitted.** The app drafts packets for a person to review; there is no code that sends them anywhere.

## Reporting a security problem
Tell the repository owner privately, on GitHub (Security tab, "Report a vulnerability", where it is offered, or a
direct message). Do not open a public issue or pull request that describes the problem. Say what you found, how to
reproduce it, and which commit you tested. Only the newest commit on `main` is supported.

## What is in place
Scrypt password hashes; sessions that end after 30 minutes idle or 8 hours in any case, in an HttpOnly, SameSite=strict
cookie that is also Secure over HTTPS; two-step sign-in (TOTP, pyotp); a lock after 5 failed sign-ins in 15 minutes;
rate limits on sign-in and on changes; roles checked on the server for every request; an append-only audit log; a
policy draft cannot be approved by someone who wrote it; read-only tools for Claude that check every citation.

## Known limits
One app process with SQLite; rate limits are counted in memory and reset when the app restarts; the FHIR server has no
authentication and must stay on `127.0.0.1`; behind a shared proxy, many visitors may share one sign-in rate limit.
