# Prospective Phase 2B controls (Agent Eval #104)

The module is an opt-in, read-only owner-local closeout check for a future
sealed release. It does not modify an existing ledger, start runs, rerun
candidates, execute an evaluator, change scoring, or grant approval to
benchmark. Do not use it to reinterpret historical grades or Phase 2B #101.

Before a future run, in the repo checkout at its exact agreed revision:

```sh
python3 -m scripts.phase2b.prospective_closeout
python3 -m unittest discover -s tests -p 'test_phase2b_prospective_closeout.py'
```

These controls exercise the existing trusted receiver using a fixed transport
exchange: a non-empty matching callback plus final value, the same value with
a genuinely empty callback trace, and rejected bad-correlation, bad-sequence
and incomplete exchanges. They fail if the positive callback disappears,
even when the candidate's value would still look correct. They qualify the
local protocol, not private task assertions or independent source evidence.
The future sealed evaluator must run matching task-specific controls and
establish positive/negative discrimination before any live benchmark.

After execution, a future approved owner-local collector should pass the
exact eligible attempt inventory from the sealed release to
`check_closeout`. Pass normalised workflow terminals only after hosted
intake has verified the workflow/revision, first attempt and artefacts.
Supply the exact canonical terminal receipt bytes and exact independently
validated grade or non-score evidence bytes. The caller-provided verifier
must independently validate the evaluator/reviewer identity, rubric,
disposition and, for numerical grades, the score arithmetic. A SHA-256
match binds bytes but does not establish that a candidate or self-reported
receipt is trustworthy. No default verifier exists.

The closeout check requires a terminal and independently evidenced grade
or reason for no score on every eligible attempt, all bound to the same
release/runner/evaluator and a unique first workflow attempt. A true zero
score remains a numerical result. Missing, duplicate, conflicting, stale
or mismatched records must not be reported as completion. Non-eligible
configurations are tracked separately outside the eligible set. Never
retry an ambiguous dispatch merely to make grading complete.

This is not enabled in the frozen launchers or GitHub Actions. A later
release must explicitly bind the new control, supply the verified
workflow/independent-evidence adapter, and qualify it end to end offline
before integration into a live execution/closeout route.
