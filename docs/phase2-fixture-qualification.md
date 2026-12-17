# Phase 2 fixture qualification and independent grading

Status: prospective, not frozen. This public catalogue contains eight separate
multi-component Python starters, each with a written contract and three visible smoke
checks. They are deliberately defective. No reference implementations or
actual held-out tests are stored here. Use Python 3.13 standard library only;
pin the exact runner image/runtime before freezing.

Materialise one task into a new directory:
`python3 scripts/phase2/materialise.py phase2.resumable_import /tmp/new-fixture`

Run the offline starter qualification with
`python3 -m unittest discover -s tests -p test_phase2_starters.py`.
Only trusted starter code is executed by this qualification. Never run a
submitted patch directly on the controller or host. The three smoke checks
per task are not a difficulty qualification or evidence of correctness.

## Independent grading plan

Use a fresh reviewer/author working from public contracts (not this author's
private cases or solutions). They prepare separately controlled reference
implementations, independently authored held-out checks and incomplete
solutions. Keep the actual bundle and reference source outside public Git
history; commit only a SHA-256 commitment and public protocol when frozen.
Use a separately controlled grading environment, not a candidate job or
a credential mounted into a candidate process. Prefer the existing
source-only collection and networkless unprivileged grader design.

For each fixture require:
- original starter: at least one mandatory held-out group fails;
- independent reference: every group passes, with repeatable results;
- representative incomplete repairs: fail at least one held-out group;
- public interface compatibility and deterministic execution;
- clear, objective assertion semantics and no hidden requirements.

Predeclare equally weighted mandatory groups per task: core correctness,
boundary cases, preservation/compatibility, and recovery or resource
constraints as applicable. Full pass requires all four groups. A group
passes only when all its frozen assertions pass. Report 0/25/50/75/100
for valid group evidence; timeout, grader failure, malformed source
or missing evidence must retain explicit ungradeable/failed dispositions,
not fabricate an assertion score. Keep clean termination separate.

## Isolation acceptance before scoring

Use a fresh grading job with no candidate credentials, no network, no
privileges, bounded processes/memory/time and no writable host mount.
The grader verifies the task, patch and holdout commitment before applying
source-only changes inside isolation. Separate trusted scoring assertions
from candidate-writable test files and receipt generation. Use adversarial
synthetic fixtures to verify candidate code cannot replace assertions,
forge scores, read reference source or expose held-out test content to the
candidate environment. If in-process testing cannot preserve score
integrity, use a trusted external driver with a constrained subprocess
interface; do not claim isolation merely from Docker use. No hidden test
inputs, outputs or failure diagnostics are sent back to the candidate.
Only sanitised group outcomes and integrity metadata leave the grader.

The selected architecture is a locally controlled private bundle and trusted
external driver. Its concrete custody location and execution boundary are not
qualified by this commit. No actual blind grade exists yet. If separate
holdout handling proves unavailable, stop for a scientific decision rather
than call visible testing blind. The original #5 grader remains unchanged.

## Release blockers

Independent references and difficulty calibration; actual sealed holdout
bundle; qualification of its custody and score integrity; immutable
runtime/dependency/fixture pins; common adapter/runner integration;
resource and route limits; offline resume/stop tests; fresh scientific
review and separate bounded execution authorisation. No acceptance
checkbox on #94 is closed by adding these candidates.

## Offline scoring contract

`scripts/phase2/scoring.py` defines the prospective `phase2_heldout_candidate_v1`
observation contract. It derives group pass/fail and score solely from complete
assertion counts against independently supplied frozen group sizes. Each
observation must match the expected task, attempt, fixture, patch, holdout and
grader revision. Missing evidence and infrastructure failures are ungradeable
with null scores, not zero. The synthetic unit tests cover all 16 combinations
of four group outcomes and malformed or mismatched observations.

This validates arithmetic and receipt shape only. It neither authenticates a
receipt nor demonstrates that a candidate cannot influence a trusted grader.
The separately controlled execution boundary, independent assertion authorship,
actual bundle commitments and trusted observation provenance remain release gates.
Run `python3 -m unittest discover -s tests -p 'test_phase2_*.py'` for the local
starter and synthetic scoring qualifications.

## Review corrections and qualification plan

The independent CHANGES REQUIRED review of head
74a3e88ef13a0ca08b7aaeb4ad3c53e6b291dbe5 identified a second ceiling risk.
The revised catalogue v2 expands all six retained tasks and replaces the
two weakest tasks; the manifest changes only their identities and prospective
configuration version, retaining the same 96 positions. The public tests
require two existing behaviours to pass and one target regression to fail
by assertion, rather than a broken import or unexpected exception.

The following is the public partition of contractual behaviour, not actual
private test cases or frozen assertion counts. Each behaviour has one primary
group; the independent grader author must resolve overlap and freeze counts.

| Task | Correctness | Boundaries | Compatibility | Recovery/resources |
| --- | --- | --- | --- | --- |
| Ledger | Current winning revisions and reports | Validation and conflict rejection | Journal replay and duplicate semantics | Incremental work and detached results |
| Import | Final committed row ordering | Source identity and argument validation | Legacy schema and cross-source semantics | Atomic audit/checkpoint and resume |
| Catalogue | Canonical reads, search and export | Invalid formats and identifiers | Legacy projections and lossless migration | Rejected writes preserve disk; atomic replacement |
| Scheduler | Reservation policies and reports | Offset, endpoints and invalid requests | Existing reserve/cancel/booked interfaces | Failed reschedule preserves old booking |
| Snapshot | Consistent record/index/summary views | Batch validation and repeated-key semantics | Revision rules and detached snapshots | Rollback and incremental update scope |
| Lifecycle | Dependency closure and activation order | Graph and target validation | Existing start/stop/status semantics | Shared dependency preservation and rollback |
| Configuration migration | Canonical precedence across consumers | Type and format validation | Legacy shape and v2 migration | Atomic publication and reload generation |
| Pipeline regression | Report/detail/snapshot correctness | Invalid and repeated changes | Public API and output semantics | Deterministic transform count and incremental scope |

For each task, independent authors supply a correct reference, at least one
alternative correct solution, and representative incomplete repairs spanning
the main obligations. Require both correct implementations to pass all
groups, original starter not full pass, and incomplete repairs to fail
their intended groups. Repeat grading at least twice with identical
outcomes. Inspect complexity claims against actual code/data access and
measure deterministic operation counts using public contracts; do not
enforce private implementation structure or noisy wall-clock cutoffs.
Where an incremental complexity constraint cannot be tested or independently
reviewed fairly across alternative designs, revise the public contract
before freeze. This is objective offline qualification, not an empirical
estimate of agent solve rate.

## Selected private custody and execution architecture

Use an owner-local private, versioned bundle outside public Git and candidate
workspace, backed up by the owner. No additional service or repository is
required. A fresh author receives only the public contracts and starter;
a separate reviewer or author develops and qualifies held-out assertions.
Record bundle digest, grader revision, fixture digest and frozen assertion
counts before execution. No private cases, reference sources or candidate
feedback in public logs. Forks may supply their own bundles. Actual location,
access control, backup verification and immutable digest remain outstanding;
do not pretend they have been provisioned.

The trusted external driver retains tests and expected results outside the
candidate runtime. The isolated candidate process receives only public
fixture source, source-only patch and test inputs required for its operations;
the driver alone evaluates responses, verifies termination and emits counts
bound to the frozen identity. Use the existing networkless/unprivileged
grader infrastructure as a starting point, not as proof of score integrity.
Test each boundary with synthetic trusted fixtures before admitting any
candidate code. No scoring assertion or reference material is mounted in
the candidate execution environment. The driver must retain infrastructure
errors separately from candidate-attributable failures. A valid negative
assertion yields a group failure; malformed or incomplete observations
yield no numerical score. Preserve group outcomes and failure attribution.

No independent reference, alternative repair, private assertion bundle,
difficulty result or isolation acceptance is claimed in this revision.

## Re-review F1–F3 closure design (prospective)

The re-review of 073dee831ceb3fd26029f5918ddbd0324d458f13 accepted the
portfolio and identified remaining public-contract clarifications. The v3
candidate retains all eight identities, starter modules, smoke tests and
96 cell positions. It permits indexed historical revision lookup in the
ledger, binds empty import sources, clarifies catalogue enumeration and
malformed-document behaviour, validates scheduler construction and reporting,
and preserves requested plugin state on failed reconfiguration. Canonical
active order is distinct from chronological start order.

### Resource evidence

Resource constraints concern externally specified work, not named internal
classes, containers, functions or a particular reference algorithm.
For the pipeline, the trusted driver counts calls to the public supplied
transform callback for each apply and compares against the contractual count
derived from the before/after records. No wall-clock cutoffs or candidate
self-reported counters serve as correctness evidence. A separate public
contract requires incremental source access for ledger, snapshot and
pipeline; transform counts alone cannot establish that requirement.

For each of these three tasks, the independent grader must predeclare one
mandatory recovery/resources assertion for incremental-work compliance.
Use a deterministic, implementation-neutral observation where demonstrably
valid for both correct alternatives; otherwise use documented independent
inspection of the exact submitted patch and resulting source. Inspect
reachable update paths (including helpers, copies, queries, rebuilds and
fallbacks) and whether work enumerates unrelated records/categories or
replays the full journal. Indexed key lookups, affected-record/category
updates and valid initial reconstruction or output enumeration are permitted
as stated in the public contracts. The reviewer records the task/patch/
fixture identity, inspected paths, concrete evidence and pass or fail,
without requiring a particular representation or reference code match.
Keep review evidence privately auditable; publish only the group outcome
and integrity metadata. The trusted driver combines this mandatory assertion
with other frozen group counts; no candidate-supplied assertion outcome is
accepted. A demonstrated prohibited scan is a failed assertion; uncertainty,
missing review or insufficient evidence yields ungradeable, not an invented
pass or failure. Apply the same procedure to the starter, reference, alternate
correct implementation and incomplete controls before freeze. If a fair,
reproducible judgement cannot be demonstrated, revise the requirement before
freeze; do not silently drop it or change it after observing scores.

Actual independent references, private cases, evidence procedures and
custody/isolation acceptance remain pending. These changes resolve design
wording only; no difficulty or live-execution qualification is claimed.
