# Issue #110 — serial agent × model matrix

This driver uses the public GitHub Actions agent-eval runner and the private
GitHub Actions grader. It does not run candidate patches locally, handle model
credentials, create a new grading service, or alter frozen tasks.

* Run it on an authorised machine with an authenticated gh CLI (Voyager).
* Public runner SHA is frozen to the immutable `runner-110-v1` tag, and recorded in the journal. Publishing reports to `main` does not invalidate or change experiment source. The private grader main SHA is recorded at
  first dispatch. Stop and reconcile after either repository changes.
* Every GitHub dispatch is journalled before submission. On interruption,
  rerunning the same command resumes the known run or reconciles the one
  possible GitHub run. It never silently sends a duplicate attempt.
* At most one candidate and its private grade are processed at a time.
  The existing GitHub Actions public and private job limits remain active.
* Frozen candidate grades are reported out of 90; no hidden test material,
  candidate patches or credentials enter the generated results Markdown.
* The default model subset is Ultra, Lightning and Bolt. Super VL requires
  verified model identity; MiniMax requires reliable NVIDIA capacity.
  Explicitly extend --models only after the route is admitted.

Example pilot (one task per pair):

    python3 scripts/matrix110/serial.py --pilot \
      --models ultra,lightning --max-cells 2 \
      --state ~/.local/state/agent-eval/matrix110.json

Continue the same pilot by omitting max-cells, then finish remaining tasks
by omitting --pilot. The journal persists on the authorised host; its companion
.md is a sanitised results table suitable for copying to the repository.
Do not launch two drivers against the same journal concurrently.

A full 11 × 5 × 8 grid is 440 *target* cells. Unsupported or provider-blocked
cells are explicitly unscored, not treated as zero. Historical #88–#104 runs
are retained separately and never pooled with this policy cohort.
