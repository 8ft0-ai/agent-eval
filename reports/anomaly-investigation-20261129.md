# 32-cell v3 anomaly investigation — 29 November 2026

**Verdict: CHANGES REQUIRED (bounded prospective fix).** Historical cohort `matched-2x2x8-v3-20261129` is immutable. This investigation did not repeat any model inference or regrade any candidate.

## Four source-only rejections

The v3 runner, at `8ec369e22e5b4473ee455eea2ed93a554d742c46`, stages the candidate workspace with `git add -f .`, compares tracked names against the baseline and rejects whenever one or more changed paths do not start with `src/` (`scripts/hosted-screen.py`, `run_score`). The rejection happens **before** writing `result.patch`. Its `run.json` records a count and reason, but not changed paths or an inspectable patch. Published attempt receipts keep `non_source_changes` but not even the count. The workflow log contains only the non-zero exit. Thus no exact file identity or diff is recoverable from the committed evidence; do not fabricate one.

| Attempt | Agent/model/task | Verified outcome | Classification |
|---|---|---|---|
| `fa1970040963f3b0e6b5ec20` | OpenCode / Ultra / recovery | Clean agent exit; 16 HTTP 200; rejected before patch persistence | **Inconclusive:** scope mismatch confirmed, exact files and provenance unavailable |
| `be8ee99b9a1a53c46c7f3e69` | mini-SWE-agent / Ultra / recovery | Clean agent exit; 26 HTTP 200; rejected before patch persistence | **Inconclusive:** same |
| `90302992dd1725561871eb45` | OpenCode / Lightning / feature | Clean agent exit; 18 HTTP 200; rejected before patch persistence | **Inconclusive:** same |
| `7a7a6eb61f641506ad515103` | OpenCode / Lightning / refactor | Clean agent exit; 26 HTTP 200; rejected before patch persistence | **Inconclusive:** same |

The task prompts discourage unrelated changes (and refactoring expressly prohibits test edits), but they do not uniformly state that *any* change outside `src/` makes the candidate ungradeable. This is a task-instruction ambiguity. The public grader independently enforces `src/` patch paths and safe operations. All successful patches must pass both runner and grader boundaries. No basis was found to relax that rule or retrospectively recategorise any of the four historical failures.

**Prospective minimal correction:** append an explicit source-only notice when presenting existing tasks to agents; retain bounded, sanitised off-scope filenames and counts in rejected candidate receipts and the durable attempt ledger. Retain source-only enforcement. Add offline tests. This changes future agent-visible instruction context, so future results require a separately pinned runner revision/cohort. The old v3 tag and four historical classifications must not change.

## Provider response/retry reconciliation

Affected attempt `fb594d8ab4e30a9407899a38` (mini / Ultra / security): **38 logical requests, 87 upstream attempts, 49 retries; 20 HTTP 200 and 67 HTTP 429 responses**. Of the 67 throttles, 49 had an attached retry backoff; 18 were terminal 429 responses. Backoff totals **71 s**; all HTTP 429 response latencies sum to **3.606 s**; wall time **245.10 s**; 3/3 public visible tests passed.

Affected attempt `0528db74537ddc6164f63952` (mini / Ultra / performance): **29 logical requests, 61 upstream attempts, 32 retries; 19 HTTP 200 and 42 HTTP 429 responses**. Of the 42 throttles, 32 led to another attempt; 10 were terminal. Backoff totals **44 s**; HTTP 429 response latencies total **2.587 s**; wall time **214.29 s**; 2/2 public visible tests passed.

Combined: **67 logical requests, 148 upstream attempts, 81 actual retransmissions, 109 HTTP 429 responses (81 retried + 28 terminal), 115 s configured backoff, and 6.193 s HTTP 429 response latency**. Backoff alone represents 25.0% of the affected runs' combined 459.39 s wall time. The relayed code creates a new HTTPS request per upstream attempt and records upstream HTTP statuses and strictly consecutive retry ordinals. The policy retries status 429/503 at most twice, defaulting to 1 s and 2 s; the mini adapter config disables its own retries. There were **no HTTP 5xx or transport failures** in these two runs. Neither exhausted the local 128-attempt limit; both completed before the 600 s agent timeout. No local budget rejection/circuit-breaker was indicated by the receipts.

Matched comparisons: OpenCode / Ultra security had 14/14 HTTP 200 and 30.81 s wall time; OpenCode / Ultra performance 17/17 HTTP 200 and 45.22 s. mini / Lightning security had 24/24 HTTP 200 and 58.74 s; mini / Lightning performance had 26 HTTP 200 plus one transport event (no retries), 122.84 s. The 429 bursts occurred in consecutive mini / Ultra jobs; upstream rate limiting is observed, but the specific provider quota/threshold cannot be proven without provider-side identifiers or quota data. Do not classify the 81 retransmissions as 81 distinct agent planning steps, or 109 throttles as 109 retries.

**Disposition:** real upstream throttling and bounded successful recovery, not a demonstrated telemetry counting or relay defect. Account for upstream attempts, retry waiting and provider errors separately in comparative efficiency. No provider-policy change is required for this investigation.

## Strict token completeness

In this 32-cell cohort **29/32** attempts have complete strict request-level token totals. The incomplete attempts are:

- `fb594d8ab4e30a9407899a38`: 20/87 responses have complete usage, all 20 successful HTTP 200 responses covered; known input/output subtotals 107,994 / 4,041.
- `0528db74537ddc6164f63952`: 19/61 complete, all 19 successful HTTP 200 covered; known subtotals 90,824 / 4,066.
- `eeab2ead572d7720665f75e7`: 26/27 complete, all 26 successful HTTP 200 covered; one null-status transport event; known subtotals 188,102 / 6,383.

Missing usage is confined to 109 non-successful HTTP 429 responses and one transport failure. Strict totals for the three attempts are correctly null, not zero; known subtotals remain available. Actual tool execution instrumentation remains unavailable, not zero, and is not in scope for this correction.

## Infrastructure and readiness

The four source rejections are correctly represented as ungradeable under v3; the lack of retained paths prevents adjudicating genuine agent edits versus incidental generated/tooling files. Missing explicit eligibility instructions also impair the fairness and interpretation of future comparisons. Correct both without reopening historical results. No telemetry hash/model identity mismatch or result persistence defect was established. The 109 upstream 429s and 81 retries reflect actual provider behaviour and are appropriately bounded.

**CHANGES REQUIRED before GO TO 440:** merge independently reviewed minimal source-boundary notice + diagnostic receipt correction, verify offline regressions and CI, pin a new immutable runner tag, and conduct a small model-free synthetic rejected-path publication test (and one live smoke only if the new prompt/adapter path materially needs verification). Confirm the 440-cell controller points to the new revision. No 32-cell rerun or paid inference is required.
