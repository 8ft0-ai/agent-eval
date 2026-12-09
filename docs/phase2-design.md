# Phase 2 — design candidate (issue #94)

Status: **design only / NOT FROZEN / NO LIVE EXECUTION**. The companion
`phase2-design-candidate.json` is a proposed order, not a controller input
or dispatch manifest. Null pins and limits intentionally block release.
The historical comparison remains at 32bba91237057f47c1ec61b0014124524732f8e2;
this design starts from 69ca39bfa27f9c3a96287bef9bde34dbdbc6e2e4.

## Task portfolio

Create eight independent, small but nontrivial synthetic repositories with
multi-file changes, realistic public requirements and executable visible
smoke tests. No original task is renamed or reused. The following are
candidate task briefs, not complete fixtures, and do not contain holdout
test implementations or expected reference patches.

| Candidate | Engineering problem | Primary discriminating capability |
| --- | --- | --- |
| reconcile_event_ledger | Correct reconciliation of an append-only event ledger after late corrections and duplicate input; preserve accounting invariants. | Cross-module state and invariant reasoning |
| resumable_import | Restore deterministic continuation of a streaming file importer across interrupted commits and changed batch sizes. | Failure recovery and durable checkpoints |
| schema_evolution | Evolve a local document store to support two persisted formats and safe migration while keeping existing readers working. | Data compatibility and migration |
| interval_scheduler | Repair a resource scheduler with overlapping intervals, calendar boundaries and cancellation semantics. | Ambiguous interacting defects and boundary reasoning |
| snapshot_consistency | Implement consistent snapshots across a local index and materialised view with staged writes and failures. | Architectural reasoning and atomicity |
| plugin_lifecycle | Repair dependency ordering and rollback of a synthetic in-process plugin manager; preserve documented public interfaces. | Lifecycle and recovery across modules |
| typed_config_precedence | Repair typed configuration merging across defaults, file and explicit overrides; distinguish missing from explicitly empty values. | API contracts and configuration semantics |
| bounded_batch_processing | Fix a local batch processor that retains unnecessary intermediate data; preserve order and output semantics under a specified memory bound. | Resource reasoning and regression prevention |

Each fixture needs a clear public behaviour contract, pinned dependencies,
initial failing smoke tests where appropriate, known-good reference
implementation, independently authored acceptance tests, and a verified
negative control (unmodified fixture does not fully pass). Prefer deterministic
standard-library fixtures and objective correctness assertions. Avoid
real credentials, production targets and external network dependencies.

## Blind grading and forkability

Keep candidate-visible requirements sufficient to solve the task. Keep
reference patches, held-out case inputs and grader internals outside the
candidate checkout, logs and candidate-visible artefacts. Public fixtures
and public smoke tests remain forkable. Use the existing source-only patch
collection and isolated grader boundary, with a separate independently
controlled holdout bundle supplied only to the grading stage. Publish its
immutable digest before execution and preserve it for independent audit;
do not commit unreleased held-out tests to public Git history, even on a
temporary branch. No candidate gets grader secrets or repository write
credentials. If a separately isolated holdout cannot be demonstrated,
stop for a scientific decision; do not label a public grade blind.

Before freeze, independently verify baseline failures, reference passes,
representative incomplete implementations failing holdouts, reproducibility
and non-flaky resource checks. Grade the same cases for every combination.
Full pass means every mandatory acceptance assertion passes with valid
evidence. Partial grades use an explicit frozen assertion/group rubric;
record zero, ungradeable and infrastructure failure separately. Never
expose grader feedback to an ongoing candidate.

## Fixed design and order

Four harnesses (Pi, Cline, OpenCode, DeepSeek), three free routes (Lightning,
Ultra, Super), eight tasks, one first pass per combination. Super is a
route-alias stratum unless exact checkpoint identity is independently
established. Record requested and served identities; do not relabel alias
evidence as exact-model evidence.

The proposed schedule uses eight blocks of 12 serial cells. Number harnesses
and models in manifest order; pair index p = 3*h + m. For zero-based block r
and position j, p = (r + 5*j) mod 12; task index = (r + p) mod 8.
No stochastic seed is needed (deterministic schedule version 1). Each block
contains every harness/model pair exactly once, and across eight blocks
each pair sees every task exactly once. Route and harness order are
interleaved rather than grouped. This mitigates but does not eliminate
time/provider confounding. Preserve the actual order and timestamps.

## Execution bounds (proposed)

A$0 additional expenditure; approved free routes only, no paid fallback.
At most 96 distinct first passes, serial execution, at most 12 cells per
bounded release, no automatic recursive dispatch. Reuse the existing
25-minute candidate workflow timeout as a provisional upper ceiling;
verify the common runner and shorter internal limits before freeze.
Establish equal provider-request, retry and reported-token limits from
the existing runner and baseline distributions before release; null
limits in this design candidate are deliberate blockers, not unlimited
budgets. Missing usage is not evidence of low resource consumption.
The final freeze must bind task and grader digests, immutable runner,
adapter/dependency versions, route receipts, instructions and limits to a
distinct Phase 2 configuration and per-cell identity.

Preserve all first-pass outcomes. Resume only undispatched cells; a
candidate with an ambiguous dispatch or terminal failure must not be
silently repeated. Reconcile durable receipts before continuation.
Pause on uncertain accounting, identity, isolation, telemetry or persistent
provider failure. No live inference is authorised by this document.

## Predeclared analysis proposal

Report planned, dispatched, attempted and terminal counts, with all attempted
cells in the full-pass denominator; ungradeable outcomes are not successes.
Report partial/zero/ung­radeable outcomes and distinguish provider, setup,
agent, timeout and collection failures. Also report clean termination,
wall time, provider requests, retries and strict reported tokens with coverage;
known token subtotals are not billed cost or complete totals.

Compare harnesses on the same task/route combinations; show paired full-pass
differences, discordant counts and raw denominators. Use an exact paired
McNemar/binomial comparison descriptively, and task-cluster bootstrap
intervals (resample eight task blocks with replacement, fixed seed, 10,000
replicates), explicitly noting the small number of tasks and shared provider
effects. Report per-route and pooled route-stratified results; keep exact
identity and alias strata separate. No causal or general population claim.

Prioritise effectiveness and clean termination. A provisional practical
difference is two of 24 matched first-pass cells per harness (8.3 percentage
points); finalise this threshold before seeing any Phase 2 scores. If
effectiveness/reliability differences are smaller or uncertainty spans a
material difference, treat the result as unresolved rather than force a
ranking. Compare time and tokens on mutually successful matched cells,
alongside all-attempt wall time and coverage; report medians, paired
differences and uncertainty. Efficiency cannot compensate for material
effectiveness loss. If ambiguous, propose a separately authorised
targeted repeat or fresh holdout; do not select repeats after observing
scores without recording the selection rule.

## Implementation and release sequence

1. Review task portfolio against original eight tasks; build and validate
   genuinely new fixtures and independent held-out grading. Keep the
   existing #5 tasks, runner, results and reports unchanged.
2. Reuse the existing master controller and common runner components
   wherever credible. The current hard-coded task/agent enumerations
   and DeepSeek-only cohort branch require prospective integration;
   do not repurpose historical configuration names or pins.
3. Complete the immutable manifest, resource ceilings and offline synthetic
   transport, isolation, grading, accounting, resume/stop and no-duplicate
   checks. Verify historical artefacts unchanged.
4. Obtain fresh independent review of material scientific changes, then
   separate owner authorisation of the pinned bounded live execution.
5. Publish Phase 2 results separately and retain all original evidence.

This candidate closes no acceptance checkbox. It introduces no executable
runner, grading fixture, credentials, workflow change or hosted inference.
