# Phase 2 comparative research — interim scientific disposition

**Execution complete; independent numerical assessment incomplete. Analysis ready for independent review, not integration.** Governing [issue #94](https://github.com/8ft0-ai/agent-eval/issues/94); working [PR #98](https://github.com/8ft0-ai/agent-eval/pull/98). Accepted execution and grading reconciliation: [17 December checkpoint](https://github.com/8ft0-ai/agent-eval/issues/94#issuecomment-7804626129).

## Executive conclusions

- 96/96 distinct attempted and terminal cells; 18 full and clean, 25 partial, 14 zero, 9 historical ungradeable, 2 execution failures, 28 unresolved assessments. 57 numerical grades, 68 resolved dispositions, 88 clean exits. Full pass uses all attempts (18.75%), not only graded cases. No missing numerical score is recorded as zero.
- Super route has the strongest observed screening profile: 12/32 full, 31/32 clean, median 259 s and 275,114 strict reported tokens (32/32 measured). Ultra 6/32 full; Lightning 0/32. Super is an alias route, not independently verified checkpoint evidence.
- **Provisional default for difficult work: OpenCode/Super**, conditional on continued route availability/qualification. DeepSeek/Super is the leading alternative. Both have 4/8 confirmed full successes, one unresolved callback-limited task each; OpenCode had 8/8 clean exits versus 7/8 and lower reported token use. No definitive superiority claim. DeepSeek/Ultra is an exact-provider-response alternative with 2/8 confirmed successes and 8/8 clean exits, four unresolved assessments; OpenCode/Ultra has 2/8, 7/8 clean, no unresolved independent assessment but three historical ungradeables.
- Pi/Super is the low-resource exploratory alternative (median 230 s, 149,361 tokens, 8/8 clean), but 2/8 confirmed full and three unresolved, so not a default for demanding tasks. Deprioritise Lightning for hard tasks on observed results; retain for simpler workloads and later evaluation, not retirement. No harness or checkpoint retirement is supported.
- The frozen design's primary Lightning/Ultra matched comparisons do not establish a harness ranking: pair denominators 14–16, at most one net confirmed success difference, descriptive intervals include zero, and missingness bounds admit reversals. Super alias evidence is not pooled for decision ranking.

## Evidence and reproducibility

[Generated comparative tables](comparative-tables.md) cover all harnesses, routes, tasks and pairings, exact-response and alias strata; missingness, reliability by runner revision, duration, requests, retries, known and strict reported tokens, coverage, per-confirmed-success screening resource ratios, paired discordances, descriptive exact-binomial tests, predeclared task-cluster percentile bootstrap (seed 94, 10,000 resamples) and leave-one-task-out differences, paired efficiency in both directions, and missing-grade bounds.

Run offline with Python 3 (standard library only):
```sh
python3 scripts/phase2/comparative.py /owner/local/consolidated-96.csv > comparative-tables.md
```
The companion final-reconciliation.json must be beside the CSV. The script verifies both SHA-256 identities, uniqueness and balanced grid, dispositions and coverage before calculating aggregate output. Accepted CSV SHA-256: `fe54c61f31ab7962a07c5621248208f969b689c180944e0bf5ecaf89660f086a`; companion: `b4b4188e1354012bfa5af4c6d81c0e963b2e5d03fb1b6e17fd0a5c3595a68f8a`. The owner-local evidence and frozen evaluator are not published. Two deterministic executions on Nexus yielded byte-identical tables; no candidate or reviewer execution. The report is independently auditable by an authorised owner-local reviewer, not fully replicable from public data alone.

## Comparative interpretation

| Pairing | Full/8 | Clean/8 | Pending | Median seconds | Median strict tokens | Measured strict tokens / confirmed success |
|---|---:|---:|---:|---:|---:|---:|
| OpenCode/Super | 4 | 8 | 1 | 275 | 247,094 | 546,834 |
| DeepSeek/Super | 4 | 7 | 1 | 291 | 345,463 | 846,234 |
| Pi/Super | 2 | 8 | 3 | 230 | 149,361 | 1,103,606 |
| Cline/Super | 2 | 8 | 2 | 274 | 315,216 | 1,467,821 |
| DeepSeek/Ultra | 2 | 8 | 4 | 310 | 407,707 | 1,489,472 |
| OpenCode/Ultra | 2 | 7 | 0 | 406 | 267,918 (7/8) | 932,115 (7/8) |

Per-confirmed-success ratios include failed and unresolved attempts within the measured subset, not just successful runs. They are descriptive screening ratios, sensitive to missing grades. On the two mutually successful Super cells, OpenCode's median relative strict-token reduction versus DeepSeek is 57.4%, stable under task omission where a pair remains, but its median time reduction of 23.3% reverses on one task omission. The primary exact-response comparison has only one mutually successful pair (DeepSeek faster, OpenCode less token-intensive). The 15% efficiency threshold does not establish a general win. On three mutually successful Ultra/Super route contrasts, Super has 56.6% median time and 17.1% strict-token reduction but both reverse under omission. No mutually successful Lightning cells exist for the prescribed efficiency contrast.

All-attempt totals: 35,218 s, 2,153 provider requests and zero **reported** retries; 47,621,531 known reported token subtotal across 94 cells and 44,562,481 strict reported tokens across 90 cells. These are not billed amounts; no paid fallback per accepted reconciliation, actual billing not independently verified. Super has the smallest all-attempt median time, requests (16) and strict-token count; Lightning has the highest strict-token median (762,138 across 31/32) despite smaller nominal model size. Model size is not a useful standalone efficiency proxy here.

## Reliability and containment

88/96 clean. Pi and OpenCode 23/24, DeepSeek 22/24, Cline 20/24. Two DeepSeek nonzero exits are candidate/harness-attributable at the combined level, not independently isolated to a model or harness defect. Three transport-flagged cells, three non-200/null provider-status cells, three source rejections, four budget terminations, two timeouts; categories overlap. Three of the four Cline nonclean exits involved transport; do not equate that with intrinsic Cline weakness. One source rejection was clean-exiting; clean termination alone is not correctness. Thirty evaluator/review-limited cells include 28 unresolved assessments and two historical observation limitations.

Final V4 window 28/28 attempted without owner intervention per accepted execution evidence; 27/28 clean vs 61/68 earlier, with one timeout and two source rejections in the final window. Contained failures did not stop the benchmark; zero duplicate scored attempts. This demonstrates operational containment/continuation, not causal improvement in candidate effectiveness: 11 runner revisions, changing limits/order/provider conditions, only one repetition. Final runner a0e44de2e1b8dec6f60a88cd1952cd0bfd896497; its last revision was CI watchdog-only per issue record. Separate two pre-inference setup failures from 96 attempted cells. No reruns.

## Scientific uncertainty and decision sensitivity

Missingness is structurally nonrandom: pipeline regression 0/12 scores (10 frozen empty-operation callback limitations, two historical observation limitations), event ledger 4/12, plugin lifecycle 5/12. Configuration migration 12/12, snapshot consistency 11/12 (seven zero scores); resumable import has 6/12 confirmed successes. Do not rank pipeline capability by its apparent zero observed successes.

All-score worst/best bounds (hypothetical 0–100 for all 39 missing scores) span 31.8–72.4 overall. Operational combined-success bounds preserve historical ungradeable/execution failures as non-successes under the frozen definition, while permitting unresolved clean assessments to become full successes: DeepSeek 25.0–58.3%, OpenCode 25.0–45.8%, Pi 12.5–45.8%, Cline 12.5–41.7%; Super 37.5–59.4%, Ultra 18.8–46.9%, Lightning 0–37.5%. Every harness comparison remains indeterminate; Super cannot be overtaken by Lightning by resolving the 28 pending cells alone (tie possible), and Ultra could overtake Super. Wider hypothetical all-score bounds do not imply the same operational guarantee. Super/DeepSeek and Super/OpenCode each 50–62.5%; neither can beat the other robustly.

The matched Lightning-minus-Super route contrast is -37.5 pp across 32 matched cells (0:12 discordances; descriptive 95% task-cluster interval -59.4 to -18.8 pp; pending bounds -59.4 to 0 pp). This is route-level evidence with shared task/provider effects, not exact-checkpoint or confirmatory evidence. Primary identity is qualified by provider response for 62/64 Lightning/Ultra cells; two are unverified; 32 Super cells are alias-qualified, not exact. No primary comparison satisfies the complete 16-cell, two-net-success decision criterion with stable uncertainty and omission sensitivity. Exact-response route comparisons and alias contrasts remain descriptive.

## Targeted grading and research priorities

1. Fix and prospectively qualify callback measurement with nonempty operation sequences and negative controls, especially pipeline regression; do not alter this cohort's frozen rubric or grades. Ten unresolved cells cannot be recovered by further reviewer sampling under the original measurement.
2. Improve deterministic source adjudication and explicit evidence requirements for atomicity, bounded work and rollback. Eighteen conflicting/insufficient reviewer assessments are potentially informative, but resampling until a desirable answer is not acceptable. A new independently justified adjudication protocol would be required. Within Super, OpenCode/DeepSeek's only unresolved cell each is the callback blocker; Pi's two other unresolved and Cline's one other unresolved can narrow or tie observed leaders, not reverse them absent protocol changes. Across routes, Ultra's six non-callback unresolved could tie Super's current 12; Lightning's nine cannot. Additional reviewer sampling is not decision-critical for the provisional default; do not perform now.
3. Resolve route/checkpoint qualification, stable resource limits, and provider interruption instrumentation. Preserve failure and token coverage; clarify retry field semantics (zero reported retries is not proof no transport-level recovery).
4. Once measurement is corrected and stable release frozen, consider predeclared matched repeats on influential discordant task/route pairs under separate authority; no new execution now. If exact-route preference becomes operationally necessary, targeted independent adjudication of DeepSeek/Ultra and Pi/Ultra could materially change that choice, but cannot repair the primary identity/replication gaps.
5. Retain historical original benchmark separately: 247/264 (93.6%) visible-test first-pass full passes versus 18/96 (18.75%) confirmed Phase 2 combined successes. Different tasks, grading, runner revisions and missingness mean no pooled estimate or causal decline. Original Pi led common-subset time and strict tokens; Phase 2 OpenCode/Super and DeepSeek/Super are more promising for harder engineering, with Pi/Super a low-resource alternative. Preserve the original baseline rather than replace it.

**Emergent synthesis handover:** harder benchmark discriminates observed outcomes; Super alias route promising, OpenCode/Super provisional operational preference, DeepSeek/Super alternative, Pi/Super resource-efficient exploratory option, Lightning deprioritised for hard tasks; no definitive harness ranking or checkpoint superiority. Correct measurement before further benchmark investment. This is a screening recommendation, not a production deployment or integration authorisation.

Independent review of methodology, aggregate reproduction and conclusions is required before final integration. No candidate reruns, additional inference/reviewer sampling, Emergent mutation, merge or closure. No additional paid operation requested.
