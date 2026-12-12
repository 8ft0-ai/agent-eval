# Phase 2 production release contract (#94)

This implementation is **not activated**. The approved design JSON and all
96 ordered cells remain unchanged. Phase 2 has its own owner-local receipt
ledger and uses the existing candidate sandbox, relay, installation scripts,
GitHub transport and independent evaluator boundary. Historical workflows and
results are not repurposed.

- `scripts/phase2/release.py`: canonical release draft/freeze; validates exact
  runner, eight fixture digests, order, grader release, harness environment,
  route receipts and proposed ceilings. The private evaluator revision and
  release manifest are pinned separately. The owner-side grading entry point
  verifies the selected evaluator against the frozen bundle digest before
  dispatch, grading or stored-evidence reuse, and checks it again before
  retaining new observations. The manifest binds the owner-selected reviewer.
  No private tests are committed.
- `scripts/phase2/runner.py` and `phase2-candidate.yml`: prospective hosted
  candidate path. The pull-request job qualifies installed environments only;
  it has no provider credential. The candidate job is default-deny without
  the exact independently activated release SHA-256 and a 12-cell window.
  Preflight checks repository, revision, attempt, first workflow attempt and
  ordinal before installation or inference. Every installed environment must
  match the frozen receipt before a provider key is used.
- `scripts/phase2/controller.py` / `standalone.phase2_candidate_cell`: one
  dispatch intent before mutation, exact run reconciliation, no implicit
  retry, source-only artefact intake and separate private grading. A terminal
  observation is replayed from durable evidence, not a candidate rerun.
- `source_review.py`: independent source-review receipts bind exact fixture,
  candidate patch, attempt, sealed case, rubric, grader, reviewer and private
  evidence digest. Missing review is pending, not a guessed score. The owner
  chooses and authorises the independent reviewer; reviewer identity is an
  owner-local trust boundary, not cryptographic proof of independence.
- `callbacks.py` / `transport.py`: externally recorded callback RPCs, strict
  correlation and sequence, bounded messages, helper I/O, agent output and
  wall time. In-process correlation alone cannot establish callback provenance.
  Before callback-dependent cases can contribute to a grade, the owner-authorised
  independent reviewer must corroborate the callback behaviour for the exact
  source and sealed case under a distinct rubric. The sealed dynamic
  assertions and their scoring weights are retained. Missing corroboration
  stays pending. An inconclusive review holds the grade. Local worker teardown
  is attempted even after Docker errors. Unconfirmed cleanup is recorded
  separately from an evaluator timeout.

Proposed ceilings: 128 upstream requests, 3.1m provider-reported total tokens,
900 s agent, 25 min workflow, max 12 serial cells per owner-approved window,
A$0 and no paid fallback. Token usage arrives after a provider response: a
single in-flight request can cross the threshold. Stop further admission and
retain the over-cap/missing-accounting outcome; never claim billed cost or a
strict provider-side pre-request token estimate. Missing usage stops further
admission even during retries. Keep exact Super alias/checkpoint caveat.

Before actual dispatch: complete and independently review exact-head offline
qualification, pin the actual harness/environment receipts and route evidence,
obtain explicit owner budget and live release approval, then activate the
owner-approved digest/window and immutable runner tag. Do not create them
as a side effect of this PR. A missing artefact, ambiguous run or unresolved
review stops serial continuation. No historical benchmark replay is required.
