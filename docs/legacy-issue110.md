# Archived original benchmark specification (opencode-eval #110)\n\nThe current governing issue is agent-eval #5. Historical private grading\nis preserved as evidence but is not a runtime dependency for forks.\n\n## Objective

Produce a **single, complete agent × model engineering benchmark** using the existing eight frozen tasks, the public GitHub-hosted `agent-runner`, and the private independent `opencode-eval` grader. Run **sequentially**; elapsed time is not a constraint. No new benchmark framework or grading architecture.

**Target first pass:** 11 previously tested coding agents × 5 NVIDIA-hosted candidate models × 8 tasks = **440 distinct scored attempts**, where model/tool compatibility and genuinely free hosted capacity permit. A blocked configuration is an explicit result, **not** a zero mechanical score.

Related accepted work: [#87](https://github.com/8ft0-ai/opencode-eval/issues/87), [#88](https://github.com/8ft0-ai/opencode-eval/issues/88), [#89](https://github.com/8ft0-ai/opencode-eval/issues/89), [#90](https://github.com/8ft0-ai/opencode-eval/issues/90), [#97](https://github.com/8ft0-ai/opencode-eval/issues/97), [#104](https://github.com/8ft0-ai/opencode-eval/issues/104), [#102](https://github.com/8ft0-ai/opencode-eval/issues/102).

## Matrix

**Agents (11):** OpenCode 2.4.2, mini-SWE-agent 2.4.6, Cline 3.0.76, Goose 1.61.1, Pi 1.6.1, GitHub Copilot CLI 1.0.116, Claude Code 2.1.332, Continue 1.5.47, Qwen Code 0.28.6, Codex CLI 0.172.0, Aider 0.86.2. These are historical tested pins; confirm current installer availability and record exact immutable versions or an explicit, consistently applied compatibility update before new scores.

**Models (5):** Nemotron 3 Ultra 550B A55B; Nemotron 3.5 Lightning 30B A3B; Nemotron 3.5 Super VL 120B A12B; Nemotron 3.5 Bolt E4B; MiniMax M3.1 Flash. Record requested and provider-reported identities, provider, route and any translator/adapter per attempt.

**Frozen eight tasks:**
1. `root_cause.relay_request_correlation_001`
2. `feature.minimal_report_format_001`
3. `review.unsigned_observer_token_001`
4. `recovery.stale_handover_001`
5. `diagnostics.ci_failure_investigation_001`
6. `refactor.backwards_compatible_api_001`
7. `security.auth_boundary_repair_001`
8. `performance.incremental_regression_001`

Exclude the historical incremental-catalog fixture from this eight-task matrix. Keep original frozen tests, task inputs, and 20/50/20/10 rubric unchanged. Historical 60/25/10/5 round scores and 16-call execution-policy cohorts remain archived, **not pooled** with the new cohort.

## Execution phases

### A. Frozen common protocol (no inference)
- Check `agent-runner/main` and `opencode-eval/main`, existing hosted workflow agent/model choices, adapter pins, source-only isolation and private grading dispatch. Reuse prior #87–#90 agent integrations.
- The accepted OpenCode circuit-breaker cohort uses 128 upstream attempts, 128 OpenCode steps, and 600 seconds. Confirm **functionally equivalent** high guardrails for each different agent rather than assuming OpenCode-specific build steps apply to all CLIs. These are runaway circuit breakers, **not intended normal completion budgets**. If a cap distorts valid runs, record and version a prospective correction; no retroactive overwriting.
- Record immutable runner, grader, task and environment revisions. Verify fixed-route NVIDIA free-only access and no paid fallback or implicit alternate provider. Actual invoiced cost is unknown unless independently attested.
- Existing public workflow has one `hosted-nemotron-pilot` concurrency group and advertises all 11 agents / five models; retain single-job serial inference.

### B. Model admission and agent compatibility
- Qualify each model with a bounded live tool-use smoke, exact served ID and successful source-only patch. Include Bolt's previously successful *unprefixed* route.
- **Super VL:** prior responses reported `private/nvidia/nemotron-3.5-super-120b-a12b` rather than requested Super VL ID; do not label a result as verified Super VL unless identity is established. If identity remains unresolved, label the exact served alias in a separate cohort or hold that target.
- **MiniMax:** repeated HTTP 429/503/timeout in #104; use one bounded admission check with existing backoff and no free-tier circumvention. If capacity remains poor, mark the route `provider_blocked` and defer affected cells rather than repeatedly consuming calls.
- Test one representative frozen task per eligible agent–model pair (maximum 55 qualifying attempts), serially. Reuse valid pilot scores in the full 440; don't repeat a valid scored attempt merely because it was a pilot.
- `incompatible` must be supported by a concrete adapter/protocol failure. Keep differences in preloaded context, automatic test hooks, Responses/Messages adapters, native agent permissions visible, so scores represent real configurations rather than falsely identical tooling.

### C. Full serial eight-task run
- For each admitted pair, run the remaining seven tasks, one agent candidate at a time; grade an admissible source-only patch through the existing private GitHub Actions evaluator **before moving on / before its five-day public artefact expires**.
- Minimum durable ledger per attempt: task ID, agent and model versions, requested/served model IDs, provider, runner/grader SHAs, policy cohort, public run ID, patch hash, private grade run ID/score if admitted, clean exit, visible/hidden checks, source-boundary/safety status, upstream attempts/status categories, elapsed time, input/output tokens where available.
- Distinguish `correct_clean`, `partial`, `incorrect`, `ungradeable`, `provider_error`, `harness_error`, `setup_error` and `model_incompatible`. Never interpret ungradeable/provider-blocked as mechanical 0/90; never trust only workflow green or model self-report.
- Dispatch serially with a **small, resumable queue driver** using existing GitHub Actions dispatch/readback and private grading, or an equivalently small existing-script extension. No new service, database, scheduler, agent orchestrator or private-test exposure. Record every attempt idempotently, continue after normal candidate failures, and stop/hold only the affected route on persistent throttle, unavailable capacity, unsafe/credential conditions or unexpected spend. No retries of valid but poor answers; bounded retries only for clearly infrastructure-only failures, retaining both receipts.
- Keep public candidate inference separate from private hidden grading/credentials and preserve all accepted security boundaries.

### D. Replication and analysis
- Finish the broad first pass before deciding repeats; then use up to three valid independent attempts per **selected** close, safety-relevant, unstable or decision-critical configuration, under the *same* execution-policy cohort. Do not imply statistical significance from one pass.
- Primary: correct **and** clean completion per attempted task (with denominator), mechanical score /90 and correctness/safety failures separately. Secondary: gradeability, provider reliability, request/token usage, elapsed time and human interventions. Explanation criterion is `not evidenced` unless genuinely supported. Show score distributions, coverage, observed rate limits and uncertainty. No opaque single-number leaderboard.
- Compare agents **holding model fixed** and models **holding agent fixed**; avoid conflating historical mixed policies, missing cells or adapter differences.

### E. Publication
- Extend the **one canonical results source**, [`reports/issue104/results.md`](https://github.com/8ft0-ai/opencode-eval/blob/main/reports/issue104/results.md), or transition it once to a clearly linked general-purpose report. **Do not maintain two competing hand-edited scoreboards.**
- Publish: (1) full 11×5 coverage matrix, (2) per-task grade/clean status, (3) agent-by-model comparable aggregates, (4) failure/error/route-identity table, (5) efficiency comparisons, (6) evidence links and provenance.
- Commit incremental private receipts/results to an appropriately private repository location in small reviewed PRs so short-lived Actions artefacts don't disappear before verification. Do not include hidden tests, credentials, provider response bodies, or private oracles in public output.

## Stop conditions and acceptance

**GO** when every 11×5×8 target is either independently scored under the declared comparable policy, or has an explicit evidence-linked technical/provider block; score denominators and missingness are transparent; full matrix and summaries are committed; CI and evidence reconciliation pass.

**PARTIAL** if some routes cannot be reliably verified/admitted (especially Super VL identity or MiniMax throttling), with complete results for all available routes and precise outstanding cells.

**HOLD** if the private grader, source-only isolation, free-only routing, or evidence integrity cannot be established. Preserve already accepted runs.

No arbitrary elapsed-time deadline, no simultaneous inference, no paid provider fallback, no new benchmark tasks/framework, no change to frozen hidden grading, and no routine approvals between serial attempts.
