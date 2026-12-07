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
Needs Python 3.10 or newer. No packages to install.

    python -m unittest discover -s tests -v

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

**Claude Desktop:** add this to `%APPDATA%\Claude\claude_desktop_config.json` (change the paths to
where this folder is), then restart Desktop:

    {"mcpServers": {"pa-packet": {
      "command": "D:\\pa-packet\\.venv\\Scripts\\python.exe",
      "args": ["-m", "pa_packet.mcp_server"],
      "env": {"PYTHONPATH": "D:\\pa-packet"}}}}

## Plan
- [ ] Week 1: read 3 payer policies, talk to 2 billing people, write a one-page brief ([brief](docs/week1_brief.md) done; interviews still to do)
- [x] Week 2: generate patients with [Synthea](https://github.com/synthetichealth/synthea) and load them
- [x] Week 3: hand-label 30 to 50 test cases (44 in `eval/cases.json`)
- [x] Week 4: MCP server to read patient records and policies
- [ ] Week 5: first agent that fills one form with citations
- [ ] Week 6: eval suite and baseline score
- [ ] Week 7: fix the top 3 failures
- [ ] Week 8: review screen and audit log
- [ ] Week 9: feedback from 3 to 5 practitioners
- [ ] Week 10: demo video and write-up

## Layout
- `pa_packet/` code
- `criteria/` coverage rules as JSON (a composite of public guidelines, not a real payer policy)
- `eval/` hand-labeled test cases
- `scripts/` builds and loads the test patients, and checks the MCP server
- `docs/` research notes
- `tests/` tests
