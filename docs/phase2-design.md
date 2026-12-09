# Phase 2 — design candidate (issue #94)

Status: **revised offline fixture candidate / NOT FROZEN / NO LIVE EXECUTION**. The companion
`phase2-design-candidate.json` is a proposed order, not a controller input
or dispatch manifest. Null pins and limits intentionally block release.
The historical comparison remains at 32bba91237057f47c1ec61b0014124524732f8e2;
this design starts from 69ca39bfa27f9c3a96287bef9bde34dbdbc6e2e4.

## Task portfolio

Create eight independent, small but nontrivial synthetic repositories with
multi-file changes, realistic public requirements and executable visible
smoke tests. No original task is renamed or reused. The following revised task contracts are implemented as public starter fixtures;
no actual holdout tests or reference patches are included.

| Candidate | Engineering problem | Primary discriminating capability |
| --- | --- | --- |
| reconcile_event_ledger | Journal replay, incremental account and daily projections after historical corrections; preserve accounting invariants. | Cross-module state and invariant reasoning |
| resumable_import | Restore atomic SQLite continuation, audit history, immutable source identity and legacy-state compatibility. | Failure recovery and durable checkpoints |
| schema_evolution | Evolve a document catalogue with atomic format migration, legacy export and consistent search. | Data compatibility and migration |
| interval_scheduler | Repair interacting opening-window, conflict, atomic rescheduling and reporting policies. | Ambiguous interacting defects and boundary reasoning |
| snapshot_consistency | Maintain transactional records, incremental category index and aggregate summary. | Architectural reasoning and atomicity |
| plugin_lifecycle | Repair dependency closure, incremental reconfiguration and rollback across lifecycle components. | Lifecycle and recovery across modules |
| configuration_subsystem_migration | Versioned configuration migration across legacy workers, reporting and live reload. | Cross-component compatibility and publication |
| incremental_pipeline_regression | Repair repeated whole-source work in an existing report pipeline with deterministic work bounds. | Algorithmic diagnosis and regression prevention |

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

## Predeclared analysis and decision rules (prospective)

This section is the single authoritative analysis proposal. Finalise it
before freeze and before observing Phase 2 scores. This is an exploratory
screening experiment, not a confirmatory superiority trial.

Report planned, dispatched, attempted and terminal counts. Full correctness
AND clean termination is the primary combined engineering-success endpoint.
Report both marginal endpoints and the full-pass denominator over all
attempted cells. Ungradeable, setup, provider and candidate failures are not
combined successes; incomplete dispatch is reported separately. Distinguish
candidate-attributable failures from grading infrastructure errors. Numerical
correctness scores require complete trusted assertion evidence. Report partial,
zero and ungradeable outcomes, wall time, provider requests, retries, strict
reported tokens and coverage. Known token subtotals are not billed cost or
complete token totals.

Compare harnesses on matched task/route cells. Report paired differences,
discordant counts and raw denominators. Exact-checkpoint and unresolved
route-alias results are separate strata. Do not pool them for decision ranking.
The primary comparison uses Lightning and Ultra (16 matched cells per harness,
subject to exact identity verification); report Super separately even if its
identity is later established, unless the design is explicitly revised before
freeze. The route-labelled 24-cell grid may be summarised descriptively but
cannot establish exact-model superiority. If paired identity or attempt
coverage is incomplete, report actual denominators and leave the ranking
unresolved. An exact paired McNemar/binomial comparison is descriptive only,
because observations within tasks and routes share influences.

Use a task-cluster percentile bootstrap for each paired combined-success
difference: resample eight task IDs with replacement, keeping all eligible
matched route observations for each sampled task and counting repeated task
clusters with multiplicity. For each of 10,000 replicates compute the
difference in combined-success proportions using the resulting paired
denominator. Sort the eight task IDs lexicographically; initialise a fresh
Python random.Random(94) per comparison and sample eight indices with
randrange(8) per replicate. Report a two-sided 95% percentile interval using
the 2.5th and 97.5th percentiles, with linear interpolation at index
(N-1)*p in the sorted replicate values. For incomplete descriptive strata,
omit and count zero-denominator replicates, report the valid replicate count,
and mark an interval unavailable if fewer than 9,500 replicates are valid.
Do not use the interval as a confirmatory claim. Report all eight
leave-one-task-out paired differences and whether direction or materiality
changes. Eight clusters and shared provider effects limit inference.

For the complete primary 16-cell paired comparison, two net additional
combined successes (12.5 percentage points) is the provisional material
effectiveness difference. Treat differences smaller than this threshold,
intervals spanning zero or the material threshold, or direction/materiality
changes under task omission as unresolved rather than claiming superiority.
The original two-of-24 threshold is only a descriptive comparison for the
route-labelled grid, not an alternative decision rule.

Compare time and strict reported tokens only on mutually combined-successful
matched cells; separately report all-attempt duration and failure/timeout
distributions. For each metric compute median paired relative reduction
(1 - challenger / baseline), using finite positive baseline and challenger
values and complete measurements for both harnesses. Report both directions,
eligible and complete denominators, coverage, and missingness; never impute
zeros. At least 15% median paired reduction and at least 80% coverage of
eligible mutually successful cells are provisional meaningful efficiency
criteria. Report leave-one-task-out efficiency sensitivity. Efficiency cannot
offset a material loss of combined success; no claim if coverage is inadequate,
direction changes on task omission, or time and token measures materially
conflict. An unresolved effectiveness difference cannot be converted into a
claim of effectiveness superiority by efficiency; report the trade-off.

Replication is not part of the first release. If, after the complete first
pass, the decision is unresolved because of task-sensitive effectiveness or
efficiency, propose one additional matched repeat of influential task/route
pairs for both relevant harnesses, capped at 12 additional cells. For the
endpoint causing uncertainty, prioritise completed discordant combined-success
pairs by absolute paired difference, or complete eligible efficiency pairs by
absolute paired relative difference in lexicographic harness direction; break
ties by earliest manifest ordinal. Do not use incomplete infrastructure or
missing-identity outcomes as replacements. Retain first-pass evidence unchanged.
Repeat results are separately labelled and require separate owner authority.
If multiple endpoints or comparisons compete for the cap, request a new
design decision rather than choosing after observing results.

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

This candidate closes no acceptance checkbox. It introduces no dispatchable
runner, private holdout, credentials, workflow change or hosted inference.
