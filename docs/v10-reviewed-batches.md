# Reviewed v10 batches: 16 now, larger cohorts later

The 440 first-pass benchmark is a deterministic grid of 11 agents, five
model profiles and eight tasks. Earlier 105 v7/v9 first-pass records and the
first 24 accepted v10 first passes are retained. No historical receipt or
runner tag is rewritten to gain capacity.

## Control and release separation

1. **Propose a manifest:** `scripts/matrix110/v10_reviewed_batch.json` pins
   the batch ID, immutable runner revision, configuration, accepted-count
   baseline commit and an **ordered list of exact 24-character attempt IDs**.
   Candidate IDs must match the *immediate* next first-pass queue positions
   after the original 105 exclusions and the frozen accepted prefix. Newly
   written results cannot move this list.
2. **Review controls and manifest:** Run offline CI, a fresh full clone and
   independent pinned-head review before merging. The source-level approval
   digest (`V10_REVIEWED_BATCH_APPROVED_SHA256`) is empty in the controls
   candidate and **remains closed after that merge**.
3. **Freeze then separately release:** The controls PR pins
   `V10_REVIEWED_BATCH_FROZEN_SHA256` to the reviewed manifest bytes.
   **Every** entrypoint, including a dry-run on push, rejects a different
   manifest SHA-256. Separately, a distinct reviewed, owner-authorised source
   change sets `V10_REVIEWED_BATCH_APPROVED_SHA256` to the same digest.
   Changing the manifest requires a new review of the frozen digest; neither
   changing the manifest nor merging a controls PR grants live inference.
   Merge/push performs read-only preflight only.
4. **Explicitly dispatch one chunk:** Use the manual
   `v10-reviewed-batch-release.yml` workflow with
   `authorise_batch=true` and the desired zero-based `chunk_index`.
   The default is `false`. Preflight verifies pinned runner tags,
   all historical/accepted evidence, manifest digest and exact chunk; only
   the manual dispatch job launches one master workflow.
5. **Verify and continue:** After a successful chunk, inspect the GitHub
   Actions status, persisted result receipts and failure-stop outcomes.
   Further chunks require a new explicit manual workflow invocation. They
   do **not** recursively continue, and a later chunk cannot start until
   every earlier chunk has a clean, hashed, accepted grade.

## Capacity without unsafe long jobs

| Manifest batch | Serial controller invocations | Per-invocation cap |
| --- | ---: | ---: |
| 16 cells (current) | 1 | 16 |
| 32 cells (future, separately reviewed) | 2 | 16 |
| 48 cells (future) | 3 | 16 |
| 64 cells (future ceiling) | 4 | 16 |

A current master workflow has a 340-minute cap, while an individual candidate
can run for up to 900 seconds. A 32-cell *single* job could therefore exceed
the workflow budget; instead, the manifest can approve 32/48/64 cells while
execution stays in separately dispatched serial chunks of at most 16.
Increasing the **manifest ceiling beyond 64** requires a separately
reviewed implementation change, not just an input override.

No workflow input can set an arbitrary candidate list or increase the
16-cell per-job limit. A changed manifest fails even an offline dry-run
unless its separately reviewed frozen digest is updated. The `--max-cells` argument must exactly match the
number of IDs in the selected manifest chunk, including the final shorter
chunk. The master controller rejects automatic recursion, unsupported
configurations, legacy mixed release flags and batch indices outside the
manifest.

## Failure and evidence rules

- Original 105 historical records are checked against their frozen v7/v9
  cohort and Git baseline.
- The first 24 v10 records are checked through the accepted first/second/
  third-eight verifiers, preserving the earlier 75% Goose refactor result.
- Every accepted later batch receipt is required to have clean exit and
  exact served-model identity, valid public grader, and source-patch and
  telemetry SHA-256 that match committed bytes.
- Previously accepted result paths are compared against the manifest's
  immutable baseline commit. A missing, partial, duplicate, modified,
  provider-blocked, unverified-identity or ungradeable new receipt is a HOLD
  requiring explicit recovery assessment; it is not silently replayed.
- Provider upstream transport errors and prolonged 429/503 are not changed
  by this batching design. There is no paid-model fallback and no grading
  downgrade or replacement of earlier outcomes.
- An unapproved direct master dispatch and any push-triggered attempt to
  run candidates must fail or skip. `--dry-run` is credential-free.

## Current proposed manifest

`lightning-next16-after129-20261201` starts after 129 accepted first passes
and selects **two Pi Lightning security/performance cells, eight Copilot
Lightning cells and six Claude Lightning cells**. It contains 16 fixed IDs,
runs as one serial 16-cell chunk, and is **not an inference authorisation**
until the separately reviewed digest release and explicit manual dispatch.

After these cells complete, the next manifest must freeze an updated accepted
prefix and baseline. No already-completed cell may be counted as a new
first-pass result. If the owner decides a larger cohort is appropriate, the
same schema supports up to 64 IDs in four independent 16-cell chunks.
