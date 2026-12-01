# v10 source-rejection recovery — preserve ungradeable ninth, run only seven pending

**Status: controls proposal only — source release locked and no inference authorised.**

## Frozen scientific disposition

The owner-authorised [next-16 Lightning batch](https://github.com/8ft0-ai/agent-eval/actions/runs/46626064041) stopped after the ninth attempt. The controller ended **FAILURE**, correctly refusing to advance after a terminal ungradeable receipt. The failure is an agent source-boundary violation, not provider transport or model identity.

- **Prior accepted baseline:** 129 first-pass configurations, immutable.
- **First eight of this batch:** graded, 28/32 visible tests passing, 195/195 HTTP 200. Copilot feature remains **20% (1/5)**; do not upgrade or replay.
- **Ninth:** Copilot × Lightning security, attempt `db7cfb6684f4762e4d46c479`, run [#46629410456](https://github.com/8ft0-ai/agent-eval/actions/runs/46629410456), `ungradeable` / `source_rejected` / `non_source_changes`.
- **Rejected paths:** `tests/test_authorised.py` and `visible_tests/test_security_boundary.py`. Both remain prohibited. Neither a passing grade nor a patch may be manufactured for the ninth.
- **Unattempted within original reviewed batch:** seven exact attempt IDs, already frozen in the unchanged `v10_reviewed_batch.json`.
- **Outside the manifest:** 295 first-pass configurations remain wholly on HOLD.

## Recovery control — bounded scientific terminal exception

The source-only restriction is **unchanged**. The recovery does not regrade, retry or reinterpret the ninth attempt. It recognises *only the exact recorded failure* as a scientific terminal outcome, allowing distinct, previously unattempted cells to be run after a separate release and manual owner decision.

The implementation verifies:

1. Original immutable v10 runner, manifest SHA-256 and all 105 historical + first 24 v10 results.
2. Exact eight previously graded batch receipts using their public grades, patch SHA-256, telemetry SHA-256 and exact served model identities.
3. The ninth rejected receipt's exact bytes (SHA-256 `0cbc86e951b9c46d6ce5e53611d236e15e545952bcbcef23e30015f208995949`), classification, rejected paths, provider HTTP 200 sequence and telemetry SHA-256 `c716912e8a87df3f7689926a2dab5c58dc8163c374c7d06d038fcaf5dd7b2a0f`.
4. Git ancestry from the accepted [nine-attempt evidence baseline](https://github.com/8ft0-ai/agent-eval/commit/d94a0c3675e4f1444c958cc16446e8698e1b4e5b) and no modification of its 26 preserved result/patch/telemetry paths.
5. Exact seven remaining frozen attempt IDs, with `max_cells=7`, chunk index 0 and no recursion or unrelated release flags. Any later source-rejected, partial, failed or provider-blocked receipt triggers the existing HOLD; valid grades are never rerun.
6. The old 16-cell entrypoint continues to stop on the ninth ungradeable receipt. The new exception cannot be invoked without `--v10-recovery-seven` and explicit reviewed-manifest mode.

The source flag `V10_RECOVERY_SEVEN_RELEASED = False` remains **False** in this controls-only candidate. A distinct, independently reviewed and owner-approved source release must set it True before live execution. The new `v10-seven-recovery.yml` manual gate defaults `authorise_recovery=false`, runs credential-free preflight on merges, and can dispatch exactly **one** seven-cell serial controller only through explicit manual authorisation.

## Exact recovery candidates (no additional cells)

| Index in original 16 | Agent / model | Task | Frozen ID |
| --- | --- | --- | --- |
| 10 | Copilot × Lightning | Performance | `418721d46edb6a87e9c534c9` |
| 11 | Claude × Lightning | Root cause | `1b228f2d137437d2aba0a49d` |
| 12 | Claude × Lightning | Feature | `e410944b4251a15267d71c4a` |
| 13 | Claude × Lightning | Review | `1ad484c55f7b3e91adf50598` |
| 14 | Claude × Lightning | Recovery | `f7675f169be4f860468545b4` |
| 15 | Claude × Lightning | Diagnostics | `494c39c31ef7bbf7adea98d6` |
| 16 | Claude × Lightning | Refactor | `caf6c8fb103e93c6f9e3db07` |

The recovered ninth is recorded as **ungradeable, not scored zero or completed successfully**. Reporting must distinguish graded count, ungradeable attempted count, and completely unattempted count.

### Required gates

1. Exact-head offline CI and fresh-clone acceptance tests, including immutability, negative/mutated evidence, direct master bypass, replay and source-only controls.
2. Independent read-only review with GO on the exact head.
3. Separate owner authorisation for a controls-only merge; verify post-merge main and Actions, no inference.
4. Separate, independently reviewed **source release** changing only the default-False recovery flag.
5. Separate explicit owner authorisation to dispatch **exactly the seven pending IDs** from the frozen batch. Never repeat the ninth or expand into the other 295.
6. Record all seven outcomes, preserving any valid partial grades and stopping again at the first material failure.

No paid inference fallback, background dispatch, altered grader, reclassification of earlier evidence or workflow recursion.
