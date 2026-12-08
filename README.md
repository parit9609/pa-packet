# PA-Packet

A prior-authorization documentation agent that works on **synthetic** patient data only.

**Like you're 10:** before insurance pays for a scan, a clinic fills in a long form.
This AI fills it from a pretend patient's records, shows where each answer came from,
and waits for a human to approve it.

> Research demo. Not medical or billing advice. Never add real patient data or API keys.

## Rules the agent must follow
1. Every "met" or "not met" answer cites a record ID.
2. If the evidence is missing, it answers "insufficient".
3. Nothing is submitted without human approval.

## Run the starter test
Needs Python 3.10 or newer. No packages to install (the web app tests are skipped without them).

    python -m unittest discover -s tests -v
    .venv/Scripts/python -m unittest discover -s tests -v     # all tests, after the setup below

## Start a local FHIR server (needs Docker)

    docker compose up -d

It serves at http://localhost:8080/fhir once it has started.

## Build the 44 test patients (needs Docker)
Synthea runs in a Java container, so Java need not be installed. In Git Bash on Windows, put
`MSYS_NO_PATHCONV=1` before `docker run`.

    mkdir -p output/synthea && curl -L -o output/synthea/synthea-with-dependencies.jar https://github.com/synthetichealth/synthea/releases/download/v4.0.0/synthea-with-dependencies.jar
    docker run --rm -v "$PWD/output/synthea:/work" -w /work eclipse-temurin:21-jre java -jar synthea-with-dependencies.jar -s 20261201 -cs 20261201 -p 250 -a 25-65 -r 20261201 -e 20261201 --exporter.years_of_history=5 --exporter.baseDirectory=/work/out Massachusetts
    python scripts/build_cases.py --load http://localhost:8080/fhir

The script keeps only Synthea patients with nothing that could change a label (no back pain, cancer,
recent pain medicine, therapy or fever), adds each case's records from `eval/cases.json`, checks every
hand-written answer against the real record IDs, and loads the bundles. Case-to-patient mapping:
`output/cases/manifest.json`.

## Let Claude read the records (MCP server)
A read-only server with 5 tools: `get_policy`, `get_request`, `search_records`, `read_note`, and
`check_answer` (rejects a citation that does not exist or belongs to another patient). It cannot write
or submit anything. Claude runs on your Claude plan, so no API key is needed.

    python -m venv .venv
    .venv/Scripts/python -m pip install -r requirements.txt     # .venv/bin/python on Mac/Linux
    .venv/Scripts/python scripts/check_mcp_server.py            # checks every tool against the 44 cases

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
    .venv/Scripts/python scripts/run_eval.py --run baseline                 # all 44, scored

Each case is saved in `output/runs/<run>/` as it finishes; if the plan's usage limit stops a run, run the
same command later and it picks up where it stopped. Results: [docs/eval_results.md](docs/eval_results.md).

## The app (Week 8, then Phase 1)
Everything happens in the app: create a made-up patient (or load a sample Synthea patient), fill in the
chart, create an MRI request, ask Claude to draft the packet, review each answer, approve or send back,
and manage users. Every sign-in, chart change, Claude run, review and decision goes into an audit log
that the database will not let anyone edit or delete.

    .venv/Scripts/python -m pa_packet.web adduser alice     # create an admin (or reset a password)
    .venv/Scripts/python -m pa_packet.web                   # open http://127.0.0.1:8000

Roles, checked by the server on every request:

| Role | Can |
|---|---|
| admin | everything, including the Users page |
| staff | add patients, chart records and requests; ask Claude to draft |
| reviewer | ask Claude to draft; review answers; approve or send back |
| viewer | read only |

- Admins add users on the Users page. The new user gets a temporary password and must choose their
  own at first sign-in. Users are disabled, never deleted. `adduser NAME --role staff` also works.
- Chart records: pick from a short list of verified codes or type a name. Dates cannot be in the
  future. An edit saves a new version of the record (the FHIR server keeps the old one). Remove marks
  a record "entered in error" with a reason: it stays in the history, but Claude no longer sees it.
- The 44 test-case patients are locked, so the evaluation stays valid.
- A packet cannot be approved if the chart changed after Claude drafted it; ask Claude to redraft.
  Claude drafts one packet at a time, in order.
- When the person approving also entered that patient's chart, the audit log says so.
- Synthetic data only: the app asks you to confirm every new patient is made up.

It needs the FHIR server running. Accounts, sessions and the audit log live in `output/app.db`.

## Plan
- [ ] Week 1: read 3 payer policies, talk to 2 billing people, write a one-page brief ([brief](docs/week1_brief.md) done; interviews still to do)
- [x] Week 2: generate patients with [Synthea](https://github.com/synthetichealth/synthea) and load them
- [x] Week 3: hand-label 30 to 50 test cases (44 in `eval/cases.json`)
- [x] Week 4: MCP server to read patient records and policies
- [x] Week 5: first agent that fills one form with citations
- [x] Week 6: eval suite and baseline score
- [x] Week 7: fix the top 3 failures (none to fix: 352/352 over two runs; the test set needs harder cases, see [results](docs/eval_results.md))
- [x] Week 8: review screen and audit log
- [x] Phase 1: patients, charts, requests, users and roles, all in the app
- [ ] Week 9: feedback from 3 to 5 practitioners
- [ ] Week 10: demo video and write-up

## Layout
- `pa_packet/` code
- `criteria/` coverage rules as JSON (a composite of public guidelines, not a real payer policy)
- `eval/` hand-labeled test cases
- `scripts/` builds and loads the test patients, checks the MCP server, runs the eval
- `web/` the app's pages
- `docs/` research notes
- `tests/` tests
