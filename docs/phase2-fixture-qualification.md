# Phase 2 fixture qualification and independent grading

Status: prospective, not frozen. This public catalogue contains eight separate
two-module Python starters, each with a written contract and two visible smoke
checks. They are deliberately defective. No reference implementations or
actual held-out tests are stored here. Use Python 3.13 standard library only;
pin the exact runner image/runtime before freezing.

Materialise one task into a new directory:
`python3 scripts/phase2/materialise.py phase2.resumable_import /tmp/new-fixture`

Run the offline starter qualification with
`python3 -m unittest discover -s tests -p test_phase2_starters.py`.
Only trusted starter code is executed by this qualification. Never run a
submitted patch directly on the controller or host. The two smoke checks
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

The final grader architecture and holdout storage are not selected or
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
