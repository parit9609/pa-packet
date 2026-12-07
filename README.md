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

## Plan
- [ ] Week 1: read 3 payer policies, talk to 2 billing people, write a one-page brief
- [ ] Week 2: generate patients with [Synthea](https://github.com/synthetichealth/synthea) and load them
- [ ] Week 3: hand-label 30 to 50 test cases
- [ ] Week 4: MCP server to read patient records and policies
- [ ] Week 5: first agent that fills one form with citations
- [ ] Week 6: eval suite and baseline score
- [ ] Week 7: fix the top 3 failures
- [ ] Week 8: review screen and audit log
- [ ] Week 9: feedback from 3 to 5 practitioners
- [ ] Week 10: demo video and write-up

## Layout
- `pa_packet/` code
- `criteria/` coverage rules as JSON (the sample is made up, not a real payer policy)
- `tests/` tests
