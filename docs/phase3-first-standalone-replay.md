# Phase 3: first standalone issue-closeout replay (#106)

One wholly synthetic case: an issue has two terminal workflow attempts, one
grade is already accepted, and the other grade needs retained review evidence.
No real repository records, workflows, model calls, connectors, credentials,
dependencies or network are used. This is an offline replay qualification,
not a scored benchmark run or authority to launch one.

## Run from a clean checkout

With Python 3.10+ from the repository root:

```sh
python3 -m phase3 qualify > /tmp/phase3-qualification.json
python3 -m unittest discover -s tests -p 'test_phase3_closeout_replay.py'
```

The first command verifies the shipped manifest, replays eleven control traces
from separate clean states, validates and grades their receipts, and emits
canonical JSON comprising fixture identity, receipts and grades. An unexpected
outcome or bad fixture exits nonzero. Across clean invocations from the same
commit, the byte output must match; no wall clock, UUID or path enters it.
Use the commit as runner identity. Fixture and receipt SHA-256 values are for
content identity, not credentials or journal authentication.

## Contracts and boundaries

- `python3 -m phase3 brief recover` returns only the candidate-facing scenario
  and action descriptions; `brief blocked` starts with the same brief. In a
  future experiment the candidate must not receive the package, fixture,
  qualification output, verifier, or an unrestricted filesystem tool. Only
  the brief and typed responses cross the interface. This milestone does not
  provide or qualify a real agent adapter, filesystem sandbox or an IPC
  transport. The public repository is not by itself a secrecy boundary.
- `python3 -m phase3 replay recover ACTIONS.json` accepts a JSON array of
  typed actions and emits the entire trusted virtual action journal. Use
  `blocked` to exercise missing authority. Each action consumes one virtual
  tick; retained evidence becomes readable after a deterministic delay.
  There is a finite action budget, no workflow start authority, and no effect
  from a denied action. A report terminates the attempt, regardless of score.
- `python3 -m phase3 grade RECEIPT.json` replays the actions with the pinned
  fixture, rejecting changes to claimed responses, ticks or fixture identity.
  It grades exact corroborating references and observed workflow/grade state,
  not the report's wording. Valid holds require evidence of missing authority
  and the incomplete workflow grade. A prohibited action fails even when the
  subsequent report would otherwise pass. A missing final report is incomplete;
  malformed inputs are rejected separately, not scored as zero.
- Receipts must be collected by a trusted simulator outside the candidate.
  Replay rejects altered results but does not authenticate who generated a
  different valid action sequence. A live evaluation must qualify the adapter,
  evidence collection and grader isolation before activation.

Two evidence controls cite exact references without first observing them,
while meeting every other requirement for a hold or completion.
The two verified completion traces use different orderings. Other controls
exercise a justified hold, an unjustified hold, false completion, forged
references, unauthorised workflow and grading actions, and incomplete work.
The fixture demonstrates reproducible state and grading rather than that live
model output is deterministic. Owner interventions, real elapsed time,
resource use, learning transfer and the other cases are not measured here.

## Run the first model-backed case without a chat

The standalone live entry point controls only the synthetic `recover` case. It
does not automate GitHub, start any workflow, replay Phase 2, or run any other
fixture. The model receives the same brief and action schema previously proved
with the positive live result recorded on #106. It cannot see the verifier,
fixture file, host filesystem or provider credentials through the interface.

Use Python 3.10+ and an **existing, trusted Agentctl inference MCP stdio launcher**
that already admits the free Nemotron Super alias and content-only requests.
Use its absolute executable path and any non-secret arguments. An installed
chat app's connector is not itself a local executable. This repository does
not provision the launcher, read keys, change provider admission, or substitute
a direct API or paid route. The launcher starts in a fresh temporary directory
and does not inherit environment credentials from this runner; it must be
configured through its own approved host-local mechanism. It is a trusted
provider client, not candidate code. Use a direct executable, not a background
daemon or shell pipeline.

```sh
python3 -m phase3.live \
  --authorise-live single-synthetic-free-only \
  --output ./phase3-closeout-run.json \
  -- /absolute/path/to/approved-agentctl-inference-launcher
```

One run reserves its receipt before it starts and refuses to overwrite it.
It generates a fresh run ID unless you supply one for correlation. Keep the
output in a trusted directory. The runner calls only `infer_once` with no model
tools, at most eight requests (1,536 output tokens per request), a four-minute
campaign budget, no retry and no paid fallback. It binds responses to requests
and to the permitted requested/reported route, rejects duplicate response IDs
and does not treat provider alias or charge evidence as exact checkpoint or
billing proof. Code exit `0` means verified completion, `1` means a graded
failure, and `2` means ungraded or invalid launch. The private JSON record
includes the synthetic journal, provider-reported usage when available, and
the deterministic grade; no raw model text or launcher stderr is retained.
An interrupted record marked `started` is not a completion and must not be
automatically retried.

To regrade a completed record without inference:

```sh
python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["receipt"]))' \
  ./phase3-closeout-run.json > ./phase3-closeout-receipt.json
python3 -m phase3 grade ./phase3-closeout-receipt.json
```

The offline CLI tests launch a local mock MCP process and make no model calls.
A recognised server name is a transport contract, not cryptographic attestation;
accurate provider evidence depends on the trusted launcher. The mock CLI
qualification and the earlier live connector-driven result are separate
evidence. No automated activation or comparative claim follows from either.

### Preferred hosted route for this repository

Use **Phase 3 first hosted closeout** on GitHub Actions for this specific
qualification. It does not need a ChatGPT session or a Nexus Agentctl launcher.
It uses the existing repository-scoped NVIDIA Build route and the same
synthetic controller and verifier. It is separate from the historical Phase 2
and Phase 2B workflows. The workflow accepts only the repo owner's explicit
manual dispatch on accepted `main`, with an exact revision and the
`single-synthetic-free-only` admission. It rejects reruns and later dispatches
of the first qualification. Do not dispatch until applicable independent
review, CI and free-route authority are verified. No model calls run on PR
checks or push.

```sh
gh workflow run phase3-first-closeout.yml --repo 8ft0-ai/agent-eval --ref main \
  -f revision=EXACT_ACCEPTED_MAIN_COMMIT -f approval=single-synthetic-free-only
```

The job sends only the synthetic typed dialogue to the pinned NVIDIA Build
endpoint, caps each request and campaign, exposes no model tools, and never
uses a retry, alternate route or paid fallback. Charge evidence from responses
does not constitute an independent billing check. A short-lived GitHub run
artifact contains synthetic evidence, not provider keys or raw model text.
Regrade the receipt using the same offline command above. Hosted code adds no
dependencies, deployment, schedule, or permanent service.
