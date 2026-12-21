# Chartproof

**Prior authorization, with the evidence attached.** Chartproof is a prior-authorization documentation agent
for MRI requests (lumbar spine and knee) that works on **synthetic** patient data only. This repository is
`pa-packet`.
Chartproof (repo: pa-packet) is a prior-authorization documentation agent that works on **synthetic** patient data only.

**Like you're 10:** before insurance pays for a scan, a clinic fills in a long form.
This AI fills it from a pretend patient's records, shows where each answer came from,
and waits for a human to approve it.

> **Research demo — synthetic data only.** Not medical or billing advice. Never add real patient data or API keys.
> Security rules and how to report a problem: [SECURITY.md](SECURITY.md). Licence: MIT ([LICENSE](LICENSE)).

### What it does
Before an insurer pays for an MRI, the clinic has to show that the patient meets the insurer's criteria: how
long the pain has lasted, which treatment was tried, when the patient was last examined, and whether there are
warning signs. Staff usually dig those answers out of the chart and retype them into the insurer's form.
Chartproof reads the chart against the coverage policy and drafts an answer to every criterion: met, not met
or insufficient. It cites the record behind each answer and hands the packet to a person, who approves it or
sends it back. It never sends anything to an insurer.

### How it works
1. **The order arrives.** An MRI request (CPT 72148 or 73721) opens a packet under the policy version in force
   that day. A coverage check says whether prior authorization is needed, in the shape of a CDS Hooks card
   (Da Vinci CRD).
2. **Claude reads the policy and the chart** through a read-only MCP server over a HAPI FHIR R4 server. It
   has five tools: `get_policy`, `get_request`, `search_records`, `read_note` and `check_answer`. It reads a
   note in full before citing it, and it cannot change a record or send anything.
3. **Every criterion gets an answer** with the record IDs that support it. Missing evidence means
   "insufficient"; nothing is guessed.
4. **Code checks every citation.** The record must exist, belong to this patient and not be marked entered in
   error. A failed check counts the answer as insufficient until a person reviews it.
5. **A reviewer decides** in the web app. They open the evidence, confirm or change each answer, then approve
   or send back. A packet can be printed or saved as a PDF, or exported as a FHIR QuestionnaireResponse
   (Da Vinci DTR).

### How it is operated
- **Stack:** a Python 3.12 Starlette app ([pa_packet/web.py](pa_packet/web.py)) serves plain HTML, CSS and JS
  from [web/](web/). The chart lives on HAPI FHIR. Accounts, packets, policies and the audit log live in
  Postgres (a local container or Neon), with SQLite as the offline fallback. Claude runs as `claude -p` on the
  owner's Claude plan, so there is no API key.
- **Running it:** `docker compose up -d --build` starts FHIR, Postgres and the app at http://127.0.0.1:8000.
  `adduser` creates the first admin. See [Run everything in Docker](#run-everything-in-docker-fhir--app--postgres).
- **People:** the server checks four roles (admin, staff, reviewer, viewer) on every request, and two-step
  sign-in is available. Staff add patients, chart records and requests. "Ask Claude to draft" puts a packet in
  a queue that a worker drafts one at a time. Reviewers approve or send back.
- **Accountability:** every sign-in, chart change, Claude run, review and decision goes into an audit log that
  the database will not let anyone edit or delete. Daily backups can be restored.
- **Quality:** 69 synthetic test cases (53 lumbar, 16 knee) with hand-written answers score the agent. Every
  push runs lint, type checks, a dependency audit, the tests and an evaluation replay.

## Rules the agent must follow
1. Every "met" or "not met" answer cites a record ID.
2. If the evidence is missing, it answers "insufficient".
3. Nothing is submitted without human approval.

## Architecture

![Chartproof architecture: human review over verification, drafting queue, a read-only-tool agent, and FHIR records](docs/architecture.svg)

The agent drafts each criterion as met, not met, or insufficient, with a citation
for every answer. A separate check verifies each citation, the policy rule decides
the outcome, and a human approves the packet. Drafts run through a restart-safe
queue with time, token and cost tracking, and the app can export the coverage
check and questionnaire in standard FHIR shapes (CRD / DTR).

## Run the starter test
Needs Python 3.10 or newer. No packages to install (the web app tests are skipped without them).

    python -m unittest discover -s tests -v
    .venv/Scripts/python -m unittest discover -s tests -v     # all tests, after the setup below

GitHub runs three jobs on each push (`.github/workflows/tests.yml`). None calls Claude:
- **test:** `ruff check .` (likely bugs), `mypy`, `pip-audit -r requirements.txt` (known vulnerabilities in the
  pinned packages), then every test with a throwaway FHIR server. The agent's tests use a fake `claude -p`.
- **postgres:** every test again in the Docker image, on Postgres.
- **eval:** builds the 69 test patients with Synthea (cached), loads them into a throwaway FHIR server, runs
  `scripts/check_mcp_server.py`, then `scripts/replay_eval.py` (below).

Run the same checks here with `.venv/Scripts/python -m pip install -r requirements-dev.txt` and then
`ruff check .`, `mypy` and `pip-audit -r requirements.txt` from the venv.

## Start a local FHIR server (needs Docker)

    docker compose up -d fhir      # only the FHIR server; the whole app in Docker: see "Run everything in Docker"

It serves at http://localhost:8080/fhir once it has started. The records are kept on disk in the Docker
volume `fhir-data`, so they survive a restart; `docker compose down -v` deletes them.

Before Phase 4 the server kept its records in memory, and a restart lost them all. If yours was started
before then, back it up first, then let Compose recreate it and put the records back:

    .venv/Scripts/python -m pa_packet.backup
    docker compose up -d fhir
    .venv/Scripts/python -m pa_packet.backup restore output/backups/<the file it just made> --yes

## Build the 69 test patients (needs Docker)
Synthea runs in a Java container, so Java need not be installed. In Git Bash on Windows, put
`MSYS_NO_PATHCONV=1` before `docker run`.

    mkdir -p output/synthea && curl -L -o output/synthea/synthea-with-dependencies.jar https://github.com/synthetichealth/synthea/releases/download/v4.0.0/synthea-with-dependencies.jar
    docker run --rm -v "$PWD/output/synthea:/work" -w /work eclipse-temurin:21-jre java -jar synthea-with-dependencies.jar -s 20261201 -cs 20261201 -p 250 -a 25-65 -r 20261201 -e 20261201 --exporter.years_of_history=5 --exporter.baseDirectory=/work/out Massachusetts
    python scripts/build_cases.py --load http://localhost:8080/fhir

The script keeps only Synthea patients with nothing that could change a label (no back pain, cancer,
recent pain medicine, therapy or fever, and for a knee case nothing about the knee), adds each case's
records from `eval/cases.json`, checks every hand-written answer against the real record IDs, and loads
the bundles. Patients are taken in file order, so a case added at the end never moves an earlier one.
Case-to-patient mapping: `output/cases/manifest.json`.

The 69 cases: 53 lumbar MRI (`c01` to `c53`; `c45` on are the harder ones added after Week 7) and 16 knee
MRI (`k01` to `k16`). A case uses the top-level `criteria` file unless it names its own.

## Let Claude read the records (MCP server)
A read-only server with 5 tools: `get_policy` (the approved rules for a request's service, found by
its CPT code), `get_request`, `search_records`, `read_note`, and `check_answer` (rejects a citation that
does not exist or belongs to another patient). It cannot write
or submit anything. Claude runs on your Claude plan, so no API key is needed.

    python -m venv .venv
    .venv/Scripts/python -m pip install -r requirements.txt     # .venv/bin/python on Mac/Linux
    .venv/Scripts/python scripts/check_mcp_server.py            # checks every tool against all 69 cases

**Claude Code:** `.mcp.json` registers the server. Run `claude` in this folder once and approve
`pa-packet`. To fill one case without prompts:

    claude -p "Fill the prior-authorization criteria for ServiceRequest/c01-mri using only the pa-packet tools. Follow the server instructions." --mcp-config .mcp.json --strict-mcp-config --tools "" --allowedTools "mcp__pa-packet"

`--tools ""` turns off Claude Code's file tools, so it cannot read the answer key in `eval/`.
In Windows PowerShell write `--tools '""'`: it drops a plain `""`.

**Claude Desktop:** add this to `%APPDATA%\Claude\claude_desktop_config.json` (change the paths to
where this folder is), then restart Desktop:

    {"mcpServers": {"pa-packet": {
      "command": "D:\\pa-packet\\.venv\\Scripts\\python.exe",
      "args": ["-m", "pa_packet.mcp_server"],
      "env": {"PYTHONPATH": "D:\\pa-packet"}}}}

## Fill packets with Claude and score them (Weeks 5 and 6)
`pa_packet/agent.py` runs `claude -p` with only the pa-packet tools, on your Claude plan. It removes any
`ANTHROPIC_API_KEY` first, so it never bills an API account. It re-checks every answer and applies the
policy's approval rule. Sonnet is the default because it uses less of the plan's usage limit.

    .venv/Scripts/python -m pa_packet.agent ServiceRequest/c01-mri          # one packet, printed
    .venv/Scripts/python scripts/run_eval.py --run baseline                 # every test case, scored

Each case is saved in the app's database (the `drafts` table, under the run's name) as it finishes; if the
plan's usage limit stops a run, run the same command later and it picks up where it stopped. Every case in the run counts in the score: one where
Claude failed or timed out, and any the run did not reach, count as wrong on every answer and decision until
the run is finished. Results: [docs/eval_results.md](docs/eval_results.md).

**Without Claude:** `scripts/replay_eval.py` sends every hand label through the same pipeline as if Claude had
given it (the citation check against the FHIR server, the approval rule, the scoring). It must score 100%;
anything less means the labels and the pipeline disagree. It is a check of the plumbing, not a score for
Claude, and its 100% is not an accuracy claim: Claude wrote the labels and no clinician has reviewed them yet.

## The app (Week 8, then Phase 1)
Everything happens in the app: create a made-up patient (or load a sample Synthea patient), fill in the
chart, create an MRI request, ask Claude to draft the packet, review each answer, approve or send back,
and manage users. Every sign-in, chart change, Claude run, review and decision goes into an audit log
that the database will not let anyone edit or delete.

    .venv/Scripts/python -m pa_packet.web adduser alice     # create an admin (or reset a password and two-step sign-in)
    .venv/Scripts/python -m pa_packet.web                   # open http://127.0.0.1:8000

Roles, checked by the server on every request:

| Role | Can |
|---|---|
| admin | everything, including the Users and Backups pages and approving coverage policies |
| staff | add patients, chart records and requests; ask Claude to draft |
| reviewer | ask Claude to draft; review answers; approve or send back; edit policy drafts; mark test cases; run the evaluation |
| viewer | read only |

- Admins add users on the Users page. The new user gets a temporary password and must choose their
  own at first sign-in. Users are disabled, never deleted. `adduser NAME --role staff` also works.
- Chart records: pick from a short list of verified codes or type a name. Dates cannot be in the
  future. An edit saves a new version of the record (the FHIR server keeps the old one). Remove marks
  a record "entered in error" with a reason: it stays in the history, but Claude no longer sees it.
- Test-case patients are locked (the 69 from the file and any marked in the app), so the evaluation
  stays valid.
- A packet cannot be approved if the chart changed after Claude drafted it, or if a newer version of
  the policy was approved since; ask Claude to redraft.
- **Drafting queue:** "Ask Claude to draft" puts the packet in the `jobs` table and returns at once; the page
  shows its place in the queue and updates by itself. A worker thread in the app drafts one packet at a time,
  in the order asked. The queue is in the database, so a restart loses nothing: a draft cut off by a restart
  (its worker stopped renewing its 2-minute lease) is queued again, up to 3 tries. A Claude failure (usage
  limit, timeout) is shown on the packet and not retried. An idle worker looks at the table only once an hour
  (a request in the same app wakes it at once), so a hosted database such as Neon can sleep.
- **Time, tokens and cost:** each draft records how long it waited and ran, Claude's turns, tokens in and out,
  and its cost at API prices as Claude Code reports it (your plan is not billed per packet). They show on the
  packet page and in the audit log (`agent_finished`), each job's row keeps them, and the app prints one JSON
  line per draft to its log. Each evaluation run adds them up.
- When the person approving also entered that patient's chart, the audit log says so.
- Synthetic data only: the app asks you to confirm every new patient is made up.

It needs the FHIR server running. Its database is `output/app.db` (SQLite), or Postgres when the app runs in
Docker (below). Eight tables:

| Table | Holds |
|---|---|
| `users`, `sessions`, `audit` | accounts, sign-ins, and the append-only audit log (packet reviews are read from it) |
| `policy_versions` | every version of every coverage policy, one row each |
| `drafts` | every agent result: drafts asked for on a packet's page (run `app`) and each evaluation run's answers |
| `eval_runs` | each evaluation run's score |
| `test_cases` | test cases marked in the app (the 69 in `eval/cases.json` stay in the repo) |
| `jobs` | the drafting queue: each draft asked for, its state, and its wait, run time, tokens and cost |

Schema changes are Alembic migrations, one script each in `migrations/versions/`; `0001` adds `policy_versions`,
`drafts`, `eval_runs` and `test_cases`, and `0002` adds `jobs`. `users`, `sessions` and `audit` came before Alembic. The app still makes any missing table when it starts, so a new database
works at once; run the migrations on each existing database after pulling a change:

    .venv/Scripts/alembic upgrade head                 # the venv app's output/app.db (or DATABASE_URL if set)
    docker compose exec app alembic upgrade head       # the Docker app's database: the db container or Neon
    .venv/Scripts/alembic current                      # which revision a database is at

A policy, a draft, a score and a test case's labels are kept whole as JSON text, so the same SQL runs on SQLite
and Postgres. Patients and their records stay on the FHIR server. Until 2026-12-10 the policies, drafts, scores
and test cases were files in `output/` (`policies/`, `runs/`, `test_cases.json`). The app copies them into its
database once, the first time it starts on that database, and logs `files_imported`. The files are left as
they were, and you can delete them once you have checked the app.

## Run everything in Docker (FHIR + app + Postgres)
Free and local: three containers on your own machine, nothing hosted. The `web/` pages on Vercel are
static only; they are not the app.

    cp .env.example .env      # then set POSTGRES_PASSWORD (letters and digits) in .env
    docker compose up -d --build
    docker compose exec app python -m pa_packet.web adduser alice    # first admin; type the password twice
    # open http://127.0.0.1:8000

- `app` is built from the `Dockerfile`: Python 3.12, the app, the MCP server, `pg_dump` 17 and Claude Code
  2.1.296. It listens on 127.0.0.1:8000 only. `db` is Postgres 17.12 with no port on the host. `fhir` is
  unchanged (HAPI v9.0.0-1, records in the `fhir-data` volume).
- Accounts, sessions and the audit log are in Postgres (volume `db-data`); the audit log is append-only
  there too (a trigger refuses UPDATE, DELETE and TRUNCATE). So are the policies, test cases, drafts and
  evaluation scores. Only backups stay in `./output`. Nothing is copied over from `output/app.db`: add the
  accounts again with `adduser`. The venv app on SQLite and the Docker app on Postgres are separate, so run
  scripts where the app you look at runs, for example
  `docker compose exec app python scripts/run_eval.py --run NAME` for a run to show in the Docker app.
- **Claude drafts in Docker** need your Claude plan in the container: run `claude setup-token` on your own
  machine, put the token it prints in `.env` as `CLAUDE_CODE_OAUTH_TOKEN`, then `docker compose up -d app`.
  It is a plan token, not an API key; the app still removes any `ANTHROPIC_API_KEY`. Without it every
  draft fails with "Not logged in".
- `docker compose up -d fhir` starts only the FHIR server, for the venv app on SQLite. SQLite stays the
  offline fallback: the app uses Postgres only when `DATABASE_URL` is set.
- Tests against Postgres, in a throwaway database (the tests empty it):

      docker compose exec db createdb -U pa_packet pa_packet_test     # once
      docker compose run --rm -e PA_TEST_DATABASE_URL=postgresql://pa_packet:PASSWORD@db/pa_packet_test app python -m unittest discover -s tests

### Use a hosted Postgres (Neon) in place of the db container
Synthetic data only. The app and the FHIR server stay on your machine; only the app's database moves.

1. Make a Neon account and a project on **Postgres 17**: the backups use `pg_dump` 17, which cannot read a
   newer server. The app itself also works on Postgres 18, but then every backup fails (quickly, and the
   Backups page says so). Check the free plan's limits when you sign up.
2. In Neon's **Connect** dialog, turn **Connection pooling off** and copy the connection string. Its host has no
   `-pooler`: the app keeps its own pool of connections, and `pg_dump` needs a direct one.
3. Copy what you have now. Run this before changing `.env`; it reads the local database:

       docker compose exec app sh -c 'pg_dump --no-owner --format=custom --dbname "$DATABASE_URL" --file output/move.pgdump'

4. Add the string to `.env` (never committed), on one line:

       DATABASE_URL=postgresql://USER:PASSWORD@HOST/neondb?sslmode=require&channel_binding=require

5. Load the copy into Neon, then restart the app on it:

       docker compose run --rm --no-deps app sh -c 'pg_restore --no-owner --clean --if-exists --single-transaction --exit-on-error --dbname "$DATABASE_URL" output/move.pgdump'
       docker compose up -d app

6. Open http://127.0.0.1:8000 and sign in as before. Delete `output/move.pgdump`.

To start Neon empty instead, skip steps 3 and 5: the app makes its tables, and then you add an account with
`adduser`. To go back to the db container with Neon's data, run step 3 while `.env` still points at Neon, delete
the `DATABASE_URL` line, then run step 5. The db container keeps running while you use Neon, unused. The venv app uses Neon too when `DATABASE_URL` is set in its
shell. Neon sleeps when idle, so the first page after a pause is slower.

### Back up to another disk and restore from it
A backup made in Docker holds `app/app.pgdump` (from `pg_dump`) in place of `app.db`; a restore loads it
back with `pg_restore` in one transaction. A backup from one setup cannot be restored into the other.
A backup on the same disk as the app is lost with that disk, so copy it off:

    docker compose exec app python -m pa_packet.backup              # writes output/backups/backup-<time>.zip
    cp output/backups/backup-<time>.zip E:/pa-packet-backups/        # another disk or machine; check it copied:
    sha256sum output/backups/backup-<time>.zip E:/pa-packet-backups/backup-<time>.zip

To restore, stop the app, then run the restore from that disk (mounted read-only into a one-off container):

    docker compose stop app
    docker compose run --rm -v E:/pa-packet-backups:/restore:ro app python -m pa_packet.backup restore /restore/backup-<time>.zip --yes
    docker compose up -d app

In Git Bash, put `MSYS_NO_PATHCONV=1` before `docker compose run`. The restore first saves what is there now
as a "before restore" backup. Tested on 9 Dec 2026: the Postgres volume was deleted (`docker volume rm
pa-packet_db-data`) and a fresh, empty database started; the restore from the copy put back the account, the
audit log with its append-only triggers, and all 22,035 FHIR records in 47 seconds, and the same password
signed in again. The copy was on another drive letter of the same SSD, so it showed the steps work; only a
separate disk or machine protects against that disk failing.

## Coverage policies (Phase 2)
The Policies page lists one policy per service, chosen by the request's CPT code. Two are shipped:
lumbar spine MRI (72148) and knee MRI (73721, from HealthHelp's 2025 MRI Extremities guideline and the
AoMRC knee MRI guidance). A policy has its sources, its criteria (the question, and when the answer is
met, not met or insufficient) and an approval rule such as `xray is met AND (exam_findings is met OR
conservative_care is met)`.

- Every change is a new numbered version. A draft is never given to Claude; an admin approves it.
  Old versions stay readable, and each packet shows the version it was judged under.
- Reviewers and admins can edit drafts. Whoever wrote or edited a draft cannot approve it: another admin
  must, so changing a policy takes two people.
- **Draft from policy text:** paste an insurer's or a guideline's text and Claude proposes criteria.
  It must copy, word for word, the sentence each criterion comes from; the server checks every quote
  against the pasted text and flags the ones it cannot find. Nothing is saved until a person edits the
  draft and saves it, and nothing is used until an admin approves it.
- Versions live in the `policy_versions` table. The files in `criteria/` are copied in once as
  version 1; later changes are made in the app.

## Test cases, evaluation and PDF (Phase 3)
- **Mark a test case:** on a packet's page, enter the correct answer and the records that prove it for
  every criterion. Each citation is checked against the chart, and the patient's chart is locked while
  the test case exists. Saved in the `test_cases` table.
- **Run the evaluation:** the Evaluation page runs Claude on all test cases, only the app's, or only
  the 69 from the file, shows progress, can stop a run, and lists every run's score and wrong answers.
  `scripts/run_eval.py` runs the same thing from the terminal. Drafts made from a packet's own page are
  kept; evaluation drafts do not replace them.
- **Print or save as PDF:** the link on a packet's page opens a print view (patient, request, policy
  version, every answer with its evidence, the decision and the audit trail). Use the browser's Print
  and pick "Save as PDF".
- **Local model (experiment):** `scripts/run_eval.py --model ollama:qwen2.5:7b` runs the evaluation on a model
  served by Ollama on this machine, with the same prompt, tools and checks. In Docker, start it with
  `docker compose --profile local-model up -d ollama` and run the script with `docker compose exec app`. It scored 30% of answers and 22% of
  decisions against Claude's 100%, so the app keeps using Claude ([results](docs/eval_results.md)).

## Is prior authorization needed? FHIR export (CRD and DTR shapes)
Two steps from the Da Vinci prior-authorization guides that CMS-0057-F points payers to, built only as far as a
synthetic demo needs.

- **Coverage check (CRD-style):** each packet's page shows whether the patient's insurer needs prior
  authorization for the order. The insurer is the one on the patient's newest claim on or before the request
  date (Synthea's patients have claims, not Coverage records). The answer comes from the first matching rule in
  `criteria/crd/pa_requirements.json`. When it says not needed (the 3 self-pay test patients), the app drafts
  only after you confirm "Draft anyway", since that packet would be wasted work. When the patient has no claims,
  the answer is unknown and drafting is allowed. "Download the CRD reply" gives the check as a CRD service
  would answer an EHR at order-sign (CDS Hooks): a card, and the order with the coverage-information extension.
- **The rules are made up.** The two shipped rules say that self-pay needs no authorization and that every
  insurer needs it for a service with a policy here. They are not any insurer's real list. Replace them with
  each insurer's published list before any real use, and fill in `source` for every rule.
- **FHIR Questionnaire (DTR-style):** "FHIR Questionnaire" on a policy version downloads it as a FHIR R4
  Questionnaire. Each criterion becomes a group: the policy's words for met, not met and insufficient, then the
  answer, the cited records and why. A last question holds the outcome under the approval rule.
- **FHIR export of a packet:** "Export as FHIR" on a packet downloads it as the QuestionnaireResponse that
  answers that questionnaire. It holds each answer as reviewed (or Claude's, insufficient where its citations
  failed the check), the cited records that passed and the reasons, and is completed once the packet is
  approved. Each export goes into the audit log. The HAPI server finds no errors in either resource, including
  the response checked against its questionnaire (`tests/test_dtr.py`).
- **Not built:** a live CDS Hooks endpoint an EHR can call (it needs the EHR's signed tokens), CQL pre-fill
  rules, SMART launch, `$questionnaire-package`, PAS submission, and testing with the Inferno test kits. The
  questionnaires use `http://example.org/pa-packet/...` addresses: no real server serves them.

## Safety (Phase 4)
- **Two-step sign-in:** on My account, anyone can turn on codes from an authenticator app (Google
  Authenticator, Microsoft Authenticator, 1Password and the like): add the setup key shown, then type a
  code. Signing in then needs the password and the current code, and each code works once. Admins can
  require it for a user, who must then set it up before doing anything else, and can reset it when
  someone loses their phone. Wrong codes count towards the 5-failures lock. No QR code: type the key.
- **Backups:** the app backs everything up once a day while it runs: every FHIR record and the app's
  database (accounts, audit log, policies, test cases, Claude's drafts and evaluation runs), in one zip in `output/backups/`
  (or the folder in `PA_BACKUP_DIR`). The newest 14 are kept. Admins see them, and can make one, on the
  Backups page; a failed backup shows there too. Copy them to another disk now and then.

      .venv/Scripts/python -m pa_packet.backup                      # back up now
      .venv/Scripts/python -m pa_packet.backup restore FILE.zip     # stop the app first

  A restore first backs up what is there now, puts the app's files back as they were, and writes
  every record back under its own ID. Only the newest version of each record comes back, and
  records added after the backup stay.
- **Hospital test system:** on the Patients page, "Copy from a hospital test system" searches Oracle
  Health's public test server (made-up patients, no sign-in) and copies one patient with their
  conditions, visits, procedures, medicines, observations and plain-text notes, up to 200 of each.
  It shows the app and Claude's tools working on a real vendor's record format. The copy gets new IDs,
  and references to things not copied (doctors, clinics) keep only their names. The name you search
  for is sent to Oracle's server. Epic's test system needs an app registration, so it is not included.
- **Error pages:** a missing page or a server error shows a plain page or message, never a stack trace;
  the details go to the server's log.
- **Sessions and limits:** a session ends after 30 minutes without activity, and after 8 hours in any case.
  Over HTTPS the session cookie is also marked Secure. Sign-in is limited to 20 attempts a minute from one
  address, on top of the 5-failures lock, and changes to 120 a minute per user; past that the app asks you
  to wait a minute. Accounts in a database made before roles existed become viewers, not admins: make an
  admin with `adduser NAME`.
- **Secret scan before each commit:** run `pip install pre-commit` and then `pre-commit install`, once. Every
  commit then runs gitleaks (in Docker, so Docker must be running) on the staged changes and stops if it
  finds a key or password. `pre-commit run gitleaks --all-files` checks everything now.

## Plan
- [ ] Week 1: read 3 payer policies, talk to 2 billing people, write a one-page brief ([brief](docs/week1_brief.md) done; interviews still to do)
- [x] Week 2: generate patients with [Synthea](https://github.com/synthetichealth/synthea) and load them
- [x] Week 3: hand-label 30 to 50 test cases (44 in `eval/cases.json`)
- [x] Week 4: MCP server to read patient records and policies
- [x] Week 5: first agent that fills one form with citations
- [x] Week 6: eval suite and baseline score
- [x] Week 7: fix the top 3 failures (none to fix: 352/352 over two runs. Caveat: the labels were written with
  Claude and no clinician has reviewed them yet, so 100% shows consistency, not accuracy; see [results](docs/eval_results.md))
- [x] After Week 7: 25 harder cases (9 lumbar traps, 16 knee MRI) and an Opus run; both models scored 100%.
  Same caveat: Claude wrote these labels too and no clinician has checked them, so 100% shows consistency, not
  accuracy. They need a clinician's review ([label review sheet](docs/label_review.md), [results](docs/eval_results.md))
- [x] Week 8: review screen and audit log
- [x] Phase 1: patients, charts, requests, users and roles, all in the app
- [x] Phase 2: coverage policies in the app, with versions and approval; knee MRI as a second service
- [x] Phase 3: test cases and the evaluation in the app; print or save a packet as PDF
- [x] Phase 4: two-step sign-in, daily backups with restore, tests on every push, error pages, hospital test system
- [x] P0 security and honesty: two-step codes by pyotp, no self-approval of policies, no silent admin
  promotion, 30-minute idle sign-out, Secure cookie over HTTPS, rate limits, LICENSE, SECURITY.md, gitleaks hook,
  "Research demo — synthetic data only" on every page
- [x] Docker: FHIR + app + Postgres from one `docker compose up`; a backup copied to another drive restores into
  an emptied database
- [x] Tests and CI: the agent and the MCP tools tested with a fake Claude; failed or unfinished runs count as wrong;
  ruff, mypy and pip-audit on every push; the tests on Postgres; the hand labels replayed through the pipeline
- [x] Local model: Qwen 2.5 7B through Ollama on the 69 cases, same tools and checks: 78/260 answers, 15/69
  decisions, against 260/260 for Sonnet and Opus. Not promoted; Claude stays the reference ([results](docs/eval_results.md))
- [x] Drafting queue in the database: a restart loses nothing, and each draft records its wait, run time, tokens
  and cost
- [x] CRD-style "is prior authorization needed?" check (demo rules) and DTR-style FHIR Questionnaire and
  QuestionnaireResponse export
- [ ] Week 9: feedback from 3 to 5 practitioners
- [ ] Week 10: demo video and write-up

## Layout
- `pa_packet/` code
- `criteria/` the shipped coverage rules as JSON (composites of public guidelines, not a real payer policy); `crd/`
  the made-up rules for the "is prior authorization needed?" check
- `eval/` hand-labeled test cases
- `scripts/` builds and loads the test patients, checks the MCP server, runs the eval
- `web/` the app's pages
- `docs/` research notes
- `tests/` tests
- `.github/workflows/` the tests GitHub runs on each push
- `Dockerfile`, `docker-compose.yml`, `.env.example` the Docker setup
- `requirements-dev.txt`, `ruff.toml`, `mypy.ini` the checks GitHub runs
- `output/` made when you run things: test patients, `app.db`, `backups/`, and older `runs/`, `policies/` and
  `test_cases.json` that are now in the database
