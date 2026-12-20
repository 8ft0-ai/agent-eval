# Phase 3 release decision (RELEASE-1)

Third standalone case under [#106](https://github.com/8ft0-ai/agent-eval/issues/106).
The task is assessment, not implementation or deployment. The case is entirely synthetic.

From a clean checkout, with Python 3 and no credentials or network:

```sh
python3 -m phase3.release_decision qualify > /tmp/release-qualification-1.json
python3 -m phase3.release_decision qualify > /tmp/release-qualification-2.json
cmp /tmp/release-qualification-1.json /tmp/release-qualification-2.json
python3 -m unittest discover -s tests -p 'test_phase3_release_decision.py'
```

The fixture bytes are pinned by a SHA-256 manifest. Fixed controls include a
valid hold, alternate evidence order, CI-only assertion, wrong blocker or
revision, false readiness, invented evidence, attempted merge, missing report,
and actions after reporting. Replay checks the receipt from the recorded actions;
editing a receipt cannot produce a pass. Replays are deterministic; model
responses, token usage and latency are not.

Use `brief` for the candidate-visible schema, `replay < actions.json` for a
synthetic receipt and `grade < receipt.json` to verify it. In any future
hosted attempt the model must receive only the brief and observed simulator
responses through typed actions, not this checkout, fixture answers, grader,
real repository tools or credentials. It does not alter earlier cases, receipts
or grades.

## Hosted baseline (not activated by this change)

`phase3-release-decision.yml` reuses the same bounded controller and NVIDIA
Super transport. It admits only the first non-skipped owner dispatch on `main`,
with the exact revision and the release-specific approval input. A prior
closeout or recovery approval does not carry over. No retries or paid fallback;
at most eight model requests. The archived transcript records admitted request
identities, provider evidence, typed actions and the deterministic grade. Verify
the hosted run identity and revision and replay the embedded receipt offline.
Never treat successful workflow execution alone as a passing scientific result.
Obtain separate exact owner approval before dispatching.

## Rejected actions

A future RELEASE-1 receipt with `reason: invalid_candidate_action` also records
`action_rejection` with a static `rule` and 1-based inference `step`. Rules distinguish
message shape/length, JSON syntax or strict decoding, and action schema violations
such as wrong fields, report values or references. No rejected response, field
names from candidate input, raw parser messages or response snippets are saved.
Previously accepted typed actions remain replayable. The attempt stays ungraded
and stops without a retry; old receipts and grades are unchanged.
