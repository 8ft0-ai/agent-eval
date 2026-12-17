# Phase 2 comparative tables

Accepted dataset SHA-256: `fe54c61f31ab7962a07c5621248208f969b689c180944e0bf5ecaf89660f086a`. Reconciliation SHA-256: `b4b4188e1354012bfa5af4c6d81c0e963b2e5d03fb1b6e17fd0a5c3595a68f8a`.
96 unique planned cells, 96 attempted and terminal; 57 numeric grades, 68 resolved dispositions. Two pre-inference setup failures outside the grid are not counted. No reruns. Data are owner-local; only aggregate results are published.

## Engineering effectiveness

Combined = validated full score AND clean exit. Full and combined rates use all attempted cells. Scored mean is descriptive only. All-score bounds assign every missing numerical score a hypothetical 0 or 100; these are mathematical bounds, not imputed observations. *Combined bounds retain historical ungradeable/execution failures as non-successes under the frozen operational endpoint and allow unresolved clean assessments to succeed. They do not predict missing grades.

| Group | N | Full | Partial | Zero | Hist. U | Exec fail | Pending | Scored | Full/N | Combined/N | Scored mean | All-score bounds | Combined bounds* |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All | 96 | 18 | 25 | 14 | 9 | 2 | 28 | 57 | 18.8% | 18.8% | 53.5 | 31.8–72.4 | 18.8%–47.9% |
| cline | 24 | 3 | 6 | 4 | 4 | 0 | 7 | 13 | 12.5% | 12.5% | 46.2 | 25.0–70.8 | 12.5%–41.7% |
| deepseek | 24 | 6 | 5 | 3 | 0 | 2 | 8 | 14 | 25.0% | 25.0% | 58.9 | 34.4–76.0 | 25.0%–58.3% |
| opencode | 24 | 6 | 5 | 4 | 4 | 0 | 5 | 15 | 25.0% | 25.0% | 55.0 | 34.4–71.9 | 25.0%–45.8% |
| pi | 24 | 3 | 9 | 3 | 1 | 0 | 8 | 15 | 12.5% | 12.5% | 53.3 | 33.3–70.8 | 12.5%–45.8% |
| lightning | 32 | 0 | 10 | 7 | 2 | 1 | 12 | 17 | 0.0% | 0.0% | 25.0 | 13.3–60.2 | 0.0%–37.5% |
| super | 32 | 12 | 8 | 4 | 0 | 1 | 7 | 24 | 37.5% | 37.5% | 69.8 | 52.3–77.3 | 37.5%–59.4% |
| ultra | 32 | 6 | 7 | 3 | 7 | 0 | 9 | 16 | 18.8% | 18.8% | 59.4 | 29.7–79.7 | 18.8%–46.9% |
| cline / lightning | 8 | 0 | 3 | 1 | 1 | 0 | 3 | 4 | 0.0% | 0.0% | 37.5 | 18.8–68.8 | 0.0%–37.5% |
| cline / super | 8 | 2 | 2 | 2 | 0 | 0 | 2 | 6 | 25.0% | 25.0% | 50.0 | 37.5–62.5 | 25.0%–50.0% |
| cline / ultra | 8 | 1 | 1 | 1 | 3 | 0 | 2 | 3 | 12.5% | 12.5% | 50.0 | 18.8–81.2 | 12.5%–37.5% |
| deepseek / lightning | 8 | 0 | 2 | 2 | 0 | 1 | 3 | 4 | 0.0% | 0.0% | 18.8 | 9.4–59.4 | 0.0%–37.5% |
| deepseek / super | 8 | 4 | 2 | 0 | 0 | 1 | 1 | 6 | 50.0% | 50.0% | 83.3 | 62.5–87.5 | 50.0%–62.5% |
| deepseek / ultra | 8 | 2 | 1 | 1 | 0 | 0 | 4 | 4 | 25.0% | 25.0% | 62.5 | 31.2–81.2 | 25.0%–75.0% |
| opencode / lightning | 8 | 0 | 1 | 2 | 1 | 0 | 4 | 3 | 0.0% | 0.0% | 8.3 | 3.1–65.6 | 0.0%–50.0% |
| opencode / super | 8 | 4 | 2 | 1 | 0 | 0 | 1 | 7 | 50.0% | 50.0% | 75.0 | 65.6–78.1 | 50.0%–62.5% |
| opencode / ultra | 8 | 2 | 2 | 1 | 3 | 0 | 0 | 5 | 25.0% | 25.0% | 55.0 | 34.4–71.9 | 25.0%–25.0% |
| pi / lightning | 8 | 0 | 4 | 2 | 0 | 0 | 2 | 6 | 0.0% | 0.0% | 29.2 | 21.9–46.9 | 0.0%–25.0% |
| pi / super | 8 | 2 | 2 | 1 | 0 | 0 | 3 | 5 | 25.0% | 25.0% | 70.0 | 43.8–81.2 | 25.0%–62.5% |
| pi / ultra | 8 | 1 | 3 | 0 | 1 | 0 | 3 | 4 | 12.5% | 12.5% | 68.8 | 34.4–84.4 | 12.5%–50.0% |
| configuration_subsystem_migration | 12 | 2 | 10 | 0 | 0 | 0 | 0 | 12 | 16.7% | 16.7% | 60.4 | 60.4–60.4 | 16.7%–16.7% |
| incremental_pipeline_regression | 12 | 0 | 0 | 0 | 2 | 0 | 10 | 0 | 0.0% | 0.0% | — | 0.0–100.0 | 0.0%–83.3% |
| interval_scheduler | 12 | 3 | 1 | 5 | 2 | 1 | 0 | 9 | 25.0% | 25.0% | 41.7 | 31.2–56.2 | 25.0%–25.0% |
| plugin_lifecycle | 12 | 1 | 3 | 1 | 2 | 0 | 5 | 5 | 8.3% | 8.3% | 55.0 | 22.9–81.2 | 8.3%–50.0% |
| reconcile_event_ledger | 12 | 1 | 3 | 0 | 0 | 0 | 8 | 4 | 8.3% | 8.3% | 50.0 | 16.7–83.3 | 8.3%–75.0% |
| resumable_import | 12 | 6 | 2 | 0 | 1 | 1 | 2 | 8 | 50.0% | 50.0% | 87.5 | 58.3–91.7 | 50.0%–66.7% |
| schema_evolution | 12 | 3 | 4 | 1 | 2 | 0 | 2 | 8 | 25.0% | 25.0% | 65.6 | 43.8–77.1 | 25.0%–41.7% |
| snapshot_consistency | 12 | 2 | 2 | 7 | 0 | 0 | 1 | 11 | 16.7% | 16.7% | 22.7 | 20.8–29.2 | 16.7%–25.0% |

### Exact-response primary and Super alias strata

| Group | N | Full | Partial | Zero | Hist. U | Exec fail | Pending | Scored | Full/N | Combined/N | Scored mean | All-score bounds | Combined bounds* |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Primary exact-response / cline | 15 | 1 | 4 | 2 | 3 | 0 | 5 | 7 | 6.7% | 6.7% | 42.9 | 20.0–73.3 | 6.7%–40.0% |
| Primary exact-response / deepseek | 16 | 2 | 3 | 3 | 0 | 1 | 7 | 8 | 12.5% | 12.5% | 40.6 | 20.3–70.3 | 12.5%–56.2% |
| Primary exact-response / opencode | 15 | 2 | 3 | 3 | 3 | 0 | 4 | 8 | 13.3% | 13.3% | 37.5 | 20.0–66.7 | 13.3%–40.0% |
| Primary exact-response / pi | 16 | 1 | 7 | 2 | 1 | 0 | 5 | 10 | 6.2% | 6.2% | 45.0 | 28.1–65.6 | 6.2%–37.5% |
| Super alias / cline | 8 | 2 | 2 | 2 | 0 | 0 | 2 | 6 | 25.0% | 25.0% | 50.0 | 37.5–62.5 | 25.0%–50.0% |
| Super alias / deepseek | 8 | 4 | 2 | 0 | 0 | 1 | 1 | 6 | 50.0% | 50.0% | 83.3 | 62.5–87.5 | 50.0%–62.5% |
| Super alias / opencode | 8 | 4 | 2 | 1 | 0 | 0 | 1 | 7 | 50.0% | 50.0% | 75.0 | 65.6–78.1 | 50.0%–62.5% |
| Super alias / pi | 8 | 2 | 2 | 1 | 0 | 0 | 3 | 5 | 25.0% | 25.0% | 70.0 | 43.8–81.2 | 25.0%–62.5% |

Identity qualification: {'provider_response_exact': 62, 'provider_route_alias_checkpoint_unverified': 32, 'model_identity_unverified': 2} 

### Observed combined success / pending (all routes; 24 per harness)

```
cline     ###???????..............  3/24; 7 pending
deepseek  ######????????..........  6/24; 8 pending
opencode  ######?????.............  6/24; 5 pending
pi        ###????????.............  3/24; 8 pending
```
# confirmed full+clean; ? unresolved assessments; . other dispositions.

## Missingness

| Group | N | Numerical missing | C09 protocol | Independent evidence | Other historical/execution |
| --- | --- | --- | --- | --- | --- |
| All | 96 | 39 | 10 | 18 | 11 |
| cline | 24 | 11 | 3 | 4 | 4 |
| deepseek | 24 | 10 | 3 | 5 | 2 |
| opencode | 24 | 9 | 1 | 4 | 4 |
| pi | 24 | 9 | 3 | 5 | 1 |
| lightning | 32 | 15 | 3 | 9 | 3 |
| super | 32 | 8 | 4 | 3 | 1 |
| ultra | 32 | 16 | 3 | 6 | 7 |
| cline / lightning | 8 | 4 | 1 | 2 | 1 |
| cline / super | 8 | 2 | 1 | 1 | 0 |
| cline / ultra | 8 | 5 | 1 | 1 | 3 |
| deepseek / lightning | 8 | 4 | 1 | 2 | 1 |
| deepseek / super | 8 | 2 | 1 | 0 | 1 |
| deepseek / ultra | 8 | 4 | 1 | 3 | 0 |
| opencode / lightning | 8 | 5 | 0 | 4 | 1 |
| opencode / super | 8 | 1 | 1 | 0 | 0 |
| opencode / ultra | 8 | 3 | 0 | 0 | 3 |
| pi / lightning | 8 | 2 | 1 | 1 | 0 |
| pi / super | 8 | 3 | 1 | 2 | 0 |
| pi / ultra | 8 | 4 | 1 | 2 | 1 |
| configuration_subsystem_migration | 12 | 0 | 0 | 0 | 0 |
| incremental_pipeline_regression | 12 | 12 | 10 | 0 | 2 |
| interval_scheduler | 12 | 3 | 0 | 0 | 3 |
| plugin_lifecycle | 12 | 7 | 0 | 5 | 2 |
| reconcile_event_ledger | 12 | 8 | 0 | 8 | 0 |
| resumable_import | 12 | 4 | 0 | 2 | 2 |
| schema_evolution | 12 | 4 | 0 | 2 | 2 |
| snapshot_consistency | 12 | 1 | 0 | 1 | 0 |

## Reliability (overlapping event counts)

| Group | N | Clean | Non-200/null provider | Transport | Nonzero agent | Source reject | Request budget | Timeout | Evaluator/review limitation | Identity unverified |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All | 96 | 88 | 3 | 3 | 2 | 3 | 4 | 2 | 30 | 2 |
| cline | 24 | 20 | 2 | 3 | 0 | 2 | 2 | 2 | 7 | 1 |
| deepseek | 24 | 22 | 0 | 0 | 2 | 0 | 0 | 0 | 8 | 0 |
| opencode | 24 | 23 | 1 | 0 | 0 | 1 | 1 | 0 | 7 | 1 |
| pi | 24 | 23 | 0 | 0 | 0 | 0 | 1 | 0 | 8 | 0 |
| lightning | 32 | 30 | 1 | 1 | 1 | 0 | 1 | 0 | 13 | 1 |
| super | 32 | 31 | 0 | 0 | 1 | 0 | 0 | 0 | 7 | 0 |
| ultra | 32 | 27 | 2 | 2 | 0 | 3 | 3 | 2 | 10 | 1 |
| cline / lightning | 8 | 7 | 1 | 1 | 0 | 0 | 1 | 0 | 3 | 1 |
| cline / super | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| cline / ultra | 8 | 5 | 1 | 2 | 0 | 2 | 1 | 2 | 2 | 0 |
| deepseek / lightning | 8 | 7 | 0 | 0 | 1 | 0 | 0 | 0 | 3 | 0 |
| deepseek / super | 8 | 7 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 |
| deepseek / ultra | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 0 |
| opencode / lightning | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 |
| opencode / super | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| opencode / ultra | 8 | 7 | 1 | 0 | 0 | 1 | 1 | 0 | 1 | 1 |
| pi / lightning | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| pi / super | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 |
| pi / ultra | 8 | 7 | 0 | 0 | 0 | 0 | 1 | 0 | 3 | 0 |
| configuration_subsystem_migration | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| incremental_pipeline_regression | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 0 |
| interval_scheduler | 12 | 9 | 1 | 1 | 1 | 0 | 2 | 0 | 0 | 1 |
| plugin_lifecycle | 12 | 11 | 0 | 1 | 0 | 1 | 0 | 1 | 5 | 0 |
| reconcile_event_ledger | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 |
| resumable_import | 12 | 10 | 1 | 0 | 1 | 1 | 1 | 0 | 2 | 0 |
| schema_evolution | 12 | 10 | 1 | 1 | 0 | 1 | 1 | 1 | 2 | 1 |
| snapshot_consistency | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |

### By runner revision (not randomised; final 28-cell window vs preceding attempts)

| Group | N | Clean | Non-200/null provider | Transport | Nonzero agent | Source reject | Request budget | Timeout | Evaluator/review limitation | Identity unverified |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1a57e601171e008e78b30ecfe65c25fce4b53589 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 590e3f9553bb0f94751aed237db6bc53feff8eb1 | 8 | 7 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 |
| 6812df938c3d68bb06560ab3081e05d467947aba | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 7ec7ada08871647b7f5419c631000fe7123afe8d | 23 | 22 | 1 | 0 | 0 | 1 | 1 | 0 | 9 | 0 |
| 834db4fe17a23b54ab958e9379d17334f0a1e222 | 7 | 5 | 0 | 0 | 2 | 0 | 0 | 0 | 1 | 0 |
| 939217575777d92179a8155821828452abc57449 | 3 | 2 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 1 |
| 99f71aafa870ad4af40c4fd3674c8efb74e4ee8d | 13 | 12 | 1 | 0 | 0 | 0 | 1 | 0 | 5 | 1 |
| a0e44de2e1b8dec6f60a88cd1952cd0bfd896497 | 28 | 27 | 0 | 1 | 0 | 2 | 0 | 1 | 13 | 0 |
| af29e1cd32b1b1537b76a93c3f2d88c4cf58a752 | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dd61452cdebaf3693d3f59e101c235d7d470d2ef | 2 | 1 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| e9b4fe6a2d00ac1cabdd209588d3e7c359889ef7 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| Before final | 68 | 61 | 3 | 2 | 2 | 1 | 4 | 1 | 17 | 2 |
| Final | 28 | 27 | 0 | 1 | 0 | 2 | 0 | 1 | 13 | 0 |

| Failure classification | Count |
| --- | --- |
| agent_or_harness_nonzero_exit | 2 |
| budget_exhausted_usage_incomplete | 1 |
| candidate_source_rejected | 1 |
| evaluator_observation_unverified | 2 |
| evaluator_protocol_limitation | 10 |
| independent_assessment_limitation | 18 |
| none | 57 |
| provider_http_400_identity_unverified | 1 |
| provider_http_502_source_rejected_usage_incomplete | 1 |
| provider_timeout_identity_unverified | 1 |
| provider_transport_and_usage_incomplete | 1 |
| provider_transport_source_rejected_usage_incomplete | 1 |

## Resource consumption

Wall time in seconds; tokens are provider-reported, not bills. Known subtotals can be incomplete; strict totals require complete usage. Per-success ratios include all measured attempts including failures, not just successful attempts; measured-subset denominator is the successes in that same subset. This is a screening resource proxy, not marginal successful-run cost. No numerical imputation.

| Group | N | Success | Clean | Median s [coverage] | Total s | Median req | Total req | Median retry | Total retry | Median known | Known subtotal sum | Median strict | Strict total sum | All s/success | Strict/success on measured subset | Known/success on measured subset |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All | 96 | 18 | 88 | 355 [96/96] | 35,218 | 22 [96/96] | 2,153 | 0 [96/96] | 0 | 411,910 [94/96] | 47,621,531 | 419,541 [90/96] | 44,562,481 | 1,957 | 2,475,693 [90/96; 18 successes] | 2,645,641 [94/96; 18 successes] |
| cline | 24 | 3 | 20 | 315 [24/24] | 9,272 | 21 [24/24] | 516 | 0 [24/24] | 0 | 482,592 [23/24] | 12,918,655 | 504,744 [20/24] | 10,266,529 | 3,091 | 3,422,176 [20/24; 3 successes] | 4,306,218 [23/24; 3 successes] |
| deepseek | 24 | 6 | 22 | 344 [24/24] | 7,962 | 21 [24/24] | 526 | 0 [24/24] | 0 | 427,679 [24/24] | 12,975,025 | 427,679 [24/24] | 12,975,025 | 1,327 | 2,162,504 [24/24; 6 successes] | 2,162,504 [24/24; 6 successes] |
| opencode | 24 | 6 | 23 | 364 [24/24] | 8,368 | 21 [24/24] | 490 | 0 [24/24] | 0 | 297,549 [23/24] | 9,320,265 | 297,549 [23/24] | 9,320,265 | 1,395 | 1,553,378 [23/24; 6 successes] | 1,553,378 [23/24; 6 successes] |
| pi | 24 | 3 | 23 | 362 [24/24] | 9,616 | 26 [24/24] | 621 | 0 [24/24] | 0 | 386,248 [24/24] | 12,407,586 | 365,572 [23/24] | 12,000,662 | 3,205 | 4,000,221 [23/24; 3 successes] | 4,135,862 [24/24; 3 successes] |
| lightning | 32 | 0 | 30 | 370 [32/32] | 11,986 | 23 [32/32] | 785 | 0 [32/32] | 0 | 762,138 [31/32] | 23,668,275 | 762,138 [31/32] | 23,668,275 | — | — | — |
| super | 32 | 12 | 31 | 259 [32/32] | 9,588 | 16 [32/32] | 517 | 0 [32/32] | 0 | 275,114 [32/32] | 10,715,131 | 275,114 [32/32] | 10,715,131 | 799 | 892,928 [32/32; 12 successes] | 892,928 [32/32; 12 successes] |
| ultra | 32 | 6 | 27 | 406 [32/32] | 13,644 | 26 [32/32] | 851 | 0 [32/32] | 0 | 365,572 [31/32] | 13,238,125 | 363,999 [27/32] | 10,179,075 | 2,274 | 1,696,512 [27/32; 6 successes] | 2,206,354 [31/32; 6 successes] |
| cline / lightning | 8 | 0 | 7 | 315 [8/8] | 2,491 | 22 [8/8] | 160 | 0 [8/8] | 0 | 757,098 [7/8] | 4,724,711 | 757,098 [7/8] | 4,724,711 | — | — | — |
| cline / super | 8 | 2 | 8 | 274 [8/8] | 2,440 | 16 [8/8] | 127 | 0 [8/8] | 0 | 315,216 [8/8] | 2,935,642 | 315,216 [8/8] | 2,935,642 | 1,220 | 1,467,821 [8/8; 2 successes] | 1,467,821 [8/8; 2 successes] |
| cline / ultra | 8 | 1 | 5 | 506 [8/8] | 4,341 | 28 [8/8] | 229 | 0 [8/8] | 0 | 519,188 [8/8] | 5,258,302 | 555,783 [5/8] | 2,606,176 | 4,341 | 2,606,176 [5/8; 1 successes] | 5,258,302 [8/8; 1 successes] |
| deepseek / lightning | 8 | 0 | 7 | 383 [8/8] | 2,861 | 26 [8/8] | 191 | 0 [8/8] | 0 | 826,975 [8/8] | 6,611,143 | 826,975 [8/8] | 6,611,143 | — | — | — |
| deepseek / super | 8 | 4 | 7 | 291 [8/8] | 2,679 | 18 [8/8] | 139 | 0 [8/8] | 0 | 345,463 [8/8] | 3,384,938 | 345,463 [8/8] | 3,384,938 | 670 | 846,234 [8/8; 4 successes] | 846,234 [8/8; 4 successes] |
| deepseek / ultra | 8 | 2 | 8 | 310 [8/8] | 2,422 | 24 [8/8] | 196 | 0 [8/8] | 0 | 407,707 [8/8] | 2,978,944 | 407,707 [8/8] | 2,978,944 | 1,211 | 1,489,472 [8/8; 2 successes] | 1,489,472 [8/8; 2 successes] |
| opencode / lightning | 8 | 0 | 8 | 383 [8/8] | 3,294 | 21 [8/8] | 185 | 0 [8/8] | 0 | 642,746 [8/8] | 5,268,697 | 642,746 [8/8] | 5,268,697 | — | — | — |
| opencode / super | 8 | 4 | 8 | 275 [8/8] | 2,369 | 17 [8/8] | 133 | 0 [8/8] | 0 | 247,094 [8/8] | 2,187,338 | 247,094 [8/8] | 2,187,338 | 592 | 546,834 [8/8; 4 successes] | 546,834 [8/8; 4 successes] |
| opencode / ultra | 8 | 2 | 7 | 406 [8/8] | 2,704 | 24 [8/8] | 172 | 0 [8/8] | 0 | 267,918 [7/8] | 1,864,230 | 267,918 [7/8] | 1,864,230 | 1,352 | 932,115 [7/8; 2 successes] | 932,115 [7/8; 2 successes] |
| pi / lightning | 8 | 0 | 8 | 391 [8/8] | 3,339 | 30 [8/8] | 249 | 0 [8/8] | 0 | 879,202 [8/8] | 7,063,724 | 879,202 [8/8] | 7,063,724 | — | — | — |
| pi / super | 8 | 2 | 8 | 230 [8/8] | 2,100 | 12 [8/8] | 118 | 0 [8/8] | 0 | 149,361 [8/8] | 2,207,213 | 149,361 [8/8] | 2,207,213 | 1,050 | 1,103,606 [8/8; 2 successes] | 1,103,606 [8/8; 2 successes] |
| pi / ultra | 8 | 1 | 7 | 589 [8/8] | 4,176 | 32 [8/8] | 254 | 0 [8/8] | 0 | 386,248 [8/8] | 3,136,649 | 365,572 [7/8] | 2,729,725 | 4,176 | 2,729,725 [7/8; 1 successes] | 3,136,649 [8/8; 1 successes] |
| configuration_subsystem_migration | 12 | 2 | 12 | 267 [12/12] | 3,559 | 18 [12/12] | 238 | 0 [12/12] | 0 | 285,825 [12/12] | 4,107,456 | 285,825 [12/12] | 4,107,456 | 1,780 | 2,053,728 [12/12; 2 successes] | 2,053,728 [12/12; 2 successes] |
| incremental_pipeline_regression | 12 | 0 | 12 | 287 [12/12] | 3,338 | 18 [12/12] | 225 | 0 [12/12] | 0 | 276,052 [12/12] | 4,169,514 | 276,052 [12/12] | 4,169,514 | — | — | — |
| interval_scheduler | 12 | 3 | 9 | 428 [12/12] | 4,558 | 24 [12/12] | 291 | 0 [12/12] | 0 | 426,332 [11/12] | 5,887,037 | 442,795 [10/12] | 5,480,113 | 1,519 | 1,826,704 [10/12; 3 successes] | 1,962,346 [11/12; 3 successes] |
| plugin_lifecycle | 12 | 1 | 11 | 431 [12/12] | 5,450 | 26 [12/12] | 319 | 0 [12/12] | 0 | 509,904 [12/12] | 7,566,414 | 521,832 [11/12] | 7,319,033 | 5,450 | 7,319,033 [11/12; 1 successes] | 7,566,414 [12/12; 1 successes] |
| reconcile_event_ledger | 12 | 1 | 12 | 336 [12/12] | 4,325 | 22 [12/12] | 266 | 0 [12/12] | 0 | 389,270 [12/12] | 5,775,183 | 389,270 [12/12] | 5,775,183 | 4,325 | 5,775,183 [12/12; 1 successes] | 5,775,183 [12/12; 1 successes] |
| resumable_import | 12 | 6 | 10 | 365 [12/12] | 4,187 | 20 [12/12] | 231 | 0 [12/12] | 0 | 367,106 [12/12] | 5,004,661 | 368,076 [11/12] | 4,638,524 | 698 | 773,087 [11/12; 6 successes] | 834,110 [12/12; 6 successes] |
| schema_evolution | 12 | 3 | 10 | 430 [12/12] | 5,165 | 26 [12/12] | 310 | 0 [12/12] | 0 | 663,168 [11/12] | 9,182,930 | 642,900 [10/12] | 7,144,322 | 1,722 | 2,381,441 [10/12; 3 successes] | 3,060,977 [11/12; 3 successes] |
| snapshot_consistency | 12 | 2 | 12 | 330 [12/12] | 4,634 | 24 [12/12] | 273 | 0 [12/12] | 0 | 421,193 [12/12] | 5,928,336 | 421,193 [12/12] | 5,928,336 | 2,317 | 2,964,168 [12/12; 2 successes] | 2,964,168 [12/12; 2 successes] |

### All-attempt duration distributions (seconds)

| Group | Min | Median | Max | Nonclean median | Nonclean max |
| --- | --- | --- | --- | --- | --- |
| All | 1.5 | 355.0 | 900.0 | 193.1 | 900.0 |
| cline | 92.1 | 314.8 | 900.0 | 597.0 | 900.0 |
| deepseek | 38.5 | 343.8 | 731.6 | 42.3 | 46.0 |
| opencode | 1.5 | 363.8 | 711.2 | 1.5 | 1.5 |
| pi | 141.9 | 361.7 | 644.5 | 613.9 | 613.9 |
| lightning | 46.0 | 369.8 | 711.2 | 69.1 | 92.1 |
| super | 38.5 | 259.4 | 731.6 | 38.5 | 38.5 |
| ultra | 1.5 | 405.7 | 900.0 | 613.9 | 900.0 |

## Matched comparisons

A minus B combined-success percentage points; discordances A-only:B-only; exact two-sided binomial p descriptive. Bootstrap and leave-one-task-out (LOTO) follow design seed 94, eight task clusters, 10,000 replicates. LOTO columns ordered lexicographically: configuration_subsystem_migration, incremental_pipeline_regression, interval_scheduler, plugin_lifecycle, reconcile_event_ledger, resumable_import, schema_evolution, snapshot_consistency. Incomplete primary identity coverage and unresolved grades block definitive ranking; interval describes observed confirmed-success endpoint, not missing-grade uncertainty. Pending bound handles the latter. Jointly scored median paired score difference is a selected-subset diagnostic.

| Comparison | Stratum | N | Discordant | Observed diff | p | 95% cluster interval | Valid boot | LOTO pp | Pending diff bounds | Joint scored N; median diff |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cline vs deepseek | Primary exact-response | 15 | 0:1 | -6.7% | 1.0000 | -20.0% to 0.0% | 10000 | -7.7%, -7.7%, -7.1%, -7.7%, -7.7%, -7.7%, 0.0%, -7.7% | -53.3% to 26.7% | 5; 0.0 |
| cline vs deepseek | Super alias | 8 | 0:2 | -25.0% | 0.5000 | -62.5% to 0.0% | 10000 | -28.6%, -28.6%, -28.6%, -28.6%, -14.3%, -28.6%, -14.3%, -28.6% | -37.5% to 0.0% | 5; 0.0 |
| cline vs deepseek | All routes descriptive | 24 | 0:3 | -12.5% | 0.2500 | -29.2% to 0.0% | 10000 | -14.3%, -14.3%, -14.3%, -14.3%, -9.5%, -14.3%, -4.8%, -14.3% | -45.8% to 16.7% | 10; 0.0 |
| cline vs opencode | Primary exact-response | 14 | 0:1 | -7.1% | 1.0000 | -21.4% to 0.0% | 10000 | -8.3%, -8.3%, -7.7%, -8.3%, -8.3%, 0.0%, -7.7%, -8.3% | -35.7% to 28.6% | 5; 0.0 |
| cline vs opencode | Super alias | 8 | 1:3 | -25.0% | 0.6250 | -75.0% to 25.0% | 10000 | -42.9%, -28.6%, -28.6%, -14.3%, -28.6%, -28.6%, -14.3%, -14.3% | -37.5% to 0.0% | 6; -12.5 |
| cline vs opencode | All routes descriptive | 24 | 1:4 | -12.5% | 0.3750 | -29.2% to 4.2% | 10000 | -19.0%, -14.3%, -14.3%, -9.5%, -14.3%, -9.5%, -9.5%, -9.5% | -33.3% to 16.7% | 11; 0.0 |
| cline vs pi | Primary exact-response | 15 | 1:1 | 0.0% | 1.0000 | -18.8% to 23.1% | 10000 | 0.0%, 0.0%, -7.1%, 0.0%, 0.0%, 7.7%, 0.0%, 0.0% | -33.3% to 33.3% | 4; 0.0 |
| cline vs pi | Super alias | 8 | 1:1 | 0.0% | 1.0000 | -37.5% to 37.5% | 10000 | -14.3%, 0.0%, 0.0%, 0.0%, 0.0%, 0.0%, 0.0%, 14.3% | -37.5% to 25.0% | 5; 0.0 |
| cline vs pi | All routes descriptive | 24 | 2:2 | 0.0% | 1.0000 | -16.7% to 16.7% | 10000 | -4.8%, 0.0%, -4.8%, 0.0%, 0.0%, 4.8%, 0.0%, 4.8% | -33.3% to 29.2% | 9; 0.0 |
| deepseek vs opencode | Primary exact-response | 15 | 0:1 | -6.7% | 1.0000 | -20.0% to 0.0% | 10000 | -7.7%, -7.7%, -7.7%, -7.7%, -7.7%, 0.0%, -7.1%, -7.7% | -33.3% to 40.0% | 6; 0.0 |
| deepseek vs opencode | Super alias | 8 | 2:2 | 0.0% | 1.0000 | -50.0% to 50.0% | 10000 | -14.3%, 0.0%, 0.0%, 14.3%, -14.3%, 0.0%, 0.0%, 14.3% | -12.5% to 12.5% | 6; 0.0 |
| deepseek vs opencode | All routes descriptive | 24 | 3:3 | 0.0% | 1.0000 | -20.8% to 20.8% | 10000 | -4.8%, 0.0%, 0.0%, 4.8%, -4.8%, 4.8%, -4.8%, 4.8% | -20.8% to 33.3% | 12; 0.0 |
| deepseek vs pi | Primary exact-response | 16 | 2:1 | 6.2% | 1.0000 | -12.5% to 25.0% | 10000 | 7.1%, 7.1%, 0.0%, 7.1%, 7.1%, 14.3%, 0.0%, 7.1% | -25.0% to 50.0% | 6; 0.0 |
| deepseek vs pi | Super alias | 8 | 3:1 | 25.0% | 0.6250 | -25.0% to 62.5% | 10000 | 14.3%, 28.6%, 28.6%, 28.6%, 14.3%, 28.6%, 14.3%, 42.9% | -12.5% to 37.5% | 4; 12.5 |
| deepseek vs pi | All routes descriptive | 24 | 5:2 | 12.5% | 0.4531 | -8.4% to 33.3% | 10000 | 9.5%, 14.3%, 9.5%, 14.3%, 9.5%, 19.0%, 4.8%, 19.0% | -20.8% to 45.8% | 10; 0.0 |
| opencode vs pi | Primary exact-response | 15 | 1:0 | 6.7% | 1.0000 | 0.0% to 20.0% | 10000 | 7.7%, 7.7%, 0.0%, 7.7%, 7.7%, 7.7%, 7.1%, 7.7% | -26.7% to 33.3% | 5; 0.0 |
| opencode vs pi | Super alias | 8 | 2:0 | 25.0% | 0.5000 | 0.0% to 62.5% | 10000 | 28.6%, 28.6%, 28.6%, 14.3%, 28.6%, 28.6%, 14.3%, 28.6% | -12.5% to 37.5% | 5; 0.0 |
| opencode vs pi | All routes descriptive | 24 | 3:0 | 12.5% | 0.2500 | 4.2% to 25.0% | 10000 | 14.3%, 14.3%, 9.5%, 9.5%, 14.3%, 14.3%, 9.5%, 14.3% | -20.8% to 33.3% | 10; 0.0 |
| lightning vs ultra | Exact-response route descriptive | 30 | 0:5 | -16.7% | 0.0625 | -35.7% to 0.0% | 10000 | -19.2%, -19.2%, -11.1%, -19.2%, -19.2%, -11.5%, -14.8%, -19.2% | -46.7% to 20.0% | 12; -25.0 |
| lightning vs super | Alias contrast descriptive | 32 | 0:12 | -37.5% | 0.0005 | -59.4% to -18.8% | 10000 | -35.7%, -42.9%, -42.9%, -39.3%, -39.3%, -28.6%, -35.7%, -35.7% | -59.4% to 0.0% | 15; -50.0 |
| ultra vs super | Alias contrast descriptive | 32 | 3:9 | -18.8% | 0.1460 | -40.6% to 12.5% | 10000 | -14.3%, -21.4%, -32.1%, -17.9%, -17.9%, -14.3%, -17.9%, -14.3% | -40.6% to 9.4% | 14; -12.5 |

### Matched efficiency: mutually combined-successful cells

Positive reduction favours A; reverse direction is explicitly reported. 15% median reduction and >=80% complete coverage are provisional meaningful criteria, subject to effectiveness, task omission and metric consistency. Empty comparisons cannot support a decision.

| A vs B | Stratum | Metric | Eligible | Complete positive | Coverage | Median reduction | LOTO reductions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cline vs deepseek | Primary exact-response | wall_s | 1 | 1 | 100.0% | -33.4% | -33.4%, -33.4%, —, -33.4%, -33.4%, -33.4%, -33.4%, -33.4% |
| cline vs deepseek | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | -30.4% | -30.4%, -30.4%, —, -30.4%, -30.4%, -30.4%, -30.4%, -30.4% |
| deepseek vs cline | Primary exact-response | wall_s | 1 | 1 | 100.0% | 25.0% | 25.0%, 25.0%, —, 25.0%, 25.0%, 25.0%, 25.0%, 25.0% |
| deepseek vs cline | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | 23.3% | 23.3%, 23.3%, —, 23.3%, 23.3%, 23.3%, 23.3%, 23.3% |
| cline vs deepseek | Super alias | wall_s | 2 | 2 | 100.0% | 17.6% | 20.2%, 17.6%, 17.6%, 17.6%, 17.6%, 15.1%, 17.6%, 17.6% |
| cline vs deepseek | Super alias | strict_tokens | 2 | 2 | 100.0% | 14.5% | 21.0%, 14.5%, 14.5%, 14.5%, 14.5%, 8.1%, 14.5%, 14.5% |
| deepseek vs cline | Super alias | wall_s | 2 | 2 | 100.0% | -21.5% | -25.3%, -21.5%, -21.5%, -21.5%, -21.5%, -17.7%, -21.5%, -21.5% |
| deepseek vs cline | Super alias | strict_tokens | 2 | 2 | 100.0% | -17.7% | -26.5%, -17.7%, -17.7%, -17.7%, -17.7%, -8.8%, -17.7%, -17.7% |
| cline vs deepseek | All routes descriptive | wall_s | 3 | 3 | 100.0% | 15.1% | -6.6%, 15.1%, 17.6%, 15.1%, 15.1%, -9.2%, 15.1%, 15.1% |
| cline vs deepseek | All routes descriptive | strict_tokens | 3 | 3 | 100.0% | 8.1% | -4.7%, 8.1%, 14.5%, 8.1%, 8.1%, -11.1%, 8.1%, 8.1% |
| deepseek vs cline | All routes descriptive | wall_s | 3 | 3 | 100.0% | -17.7% | -0.1%, -17.7%, -21.5%, -17.7%, -17.7%, 3.6%, -17.7%, -17.7% |
| deepseek vs cline | All routes descriptive | strict_tokens | 3 | 3 | 100.0% | -8.8% | -1.6%, -8.8%, -17.7%, -8.8%, -8.8%, 7.2%, -8.8%, -8.8% |
| cline vs opencode | Primary exact-response | wall_s | 1 | 1 | 100.0% | -3.7% | -3.7%, -3.7%, —, -3.7%, -3.7%, -3.7%, -3.7%, -3.7% |
| cline vs opencode | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | -104.6% | -104.6%, -104.6%, —, -104.6%, -104.6%, -104.6%, -104.6%, -104.6% |
| opencode vs cline | Primary exact-response | wall_s | 1 | 1 | 100.0% | 3.6% | 3.6%, 3.6%, —, 3.6%, 3.6%, 3.6%, 3.6%, 3.6% |
| opencode vs cline | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | 51.1% | 51.1%, 51.1%, —, 51.1%, 51.1%, 51.1%, 51.1%, 51.1% |
| cline vs opencode | Super alias | wall_s | 1 | 1 | 100.0% | -101.8% | -101.8%, -101.8%, -101.8%, -101.8%, -101.8%, —, -101.8%, -101.8% |
| cline vs opencode | Super alias | strict_tokens | 1 | 1 | 100.0% | -80.6% | -80.6%, -80.6%, -80.6%, -80.6%, -80.6%, —, -80.6%, -80.6% |
| opencode vs cline | Super alias | wall_s | 1 | 1 | 100.0% | 50.4% | 50.4%, 50.4%, 50.4%, 50.4%, 50.4%, —, 50.4%, 50.4% |
| opencode vs cline | Super alias | strict_tokens | 1 | 1 | 100.0% | 44.6% | 44.6%, 44.6%, 44.6%, 44.6%, 44.6%, —, 44.6%, 44.6% |
| cline vs opencode | All routes descriptive | wall_s | 2 | 2 | 100.0% | -52.8% | -52.8%, -52.8%, -101.8%, -52.8%, -52.8%, -3.7%, -52.8%, -52.8% |
| cline vs opencode | All routes descriptive | strict_tokens | 2 | 2 | 100.0% | -92.6% | -92.6%, -92.6%, -80.6%, -92.6%, -92.6%, -104.6%, -92.6%, -92.6% |
| opencode vs cline | All routes descriptive | wall_s | 2 | 2 | 100.0% | 27.0% | 27.0%, 27.0%, 50.4%, 27.0%, 27.0%, 3.6%, 27.0%, 27.0% |
| opencode vs cline | All routes descriptive | strict_tokens | 2 | 2 | 100.0% | 47.9% | 47.9%, 47.9%, 44.6%, 47.9%, 47.9%, 51.1%, 47.9%, 47.9% |
| cline vs pi | Primary exact-response | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| cline vs pi | Primary exact-response | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| pi vs cline | Primary exact-response | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| pi vs cline | Primary exact-response | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| cline vs pi | Super alias | wall_s | 1 | 1 | 100.0% | -28.1% | -28.1%, -28.1%, -28.1%, -28.1%, -28.1%, —, -28.1%, -28.1% |
| cline vs pi | Super alias | strict_tokens | 1 | 1 | 100.0% | -34.8% | -34.8%, -34.8%, -34.8%, -34.8%, -34.8%, —, -34.8%, -34.8% |
| pi vs cline | Super alias | wall_s | 1 | 1 | 100.0% | 21.9% | 21.9%, 21.9%, 21.9%, 21.9%, 21.9%, —, 21.9%, 21.9% |
| pi vs cline | Super alias | strict_tokens | 1 | 1 | 100.0% | 25.8% | 25.8%, 25.8%, 25.8%, 25.8%, 25.8%, —, 25.8%, 25.8% |
| cline vs pi | All routes descriptive | wall_s | 1 | 1 | 100.0% | -28.1% | -28.1%, -28.1%, -28.1%, -28.1%, -28.1%, —, -28.1%, -28.1% |
| cline vs pi | All routes descriptive | strict_tokens | 1 | 1 | 100.0% | -34.8% | -34.8%, -34.8%, -34.8%, -34.8%, -34.8%, —, -34.8%, -34.8% |
| pi vs cline | All routes descriptive | wall_s | 1 | 1 | 100.0% | 21.9% | 21.9%, 21.9%, 21.9%, 21.9%, 21.9%, —, 21.9%, 21.9% |
| pi vs cline | All routes descriptive | strict_tokens | 1 | 1 | 100.0% | 25.8% | 25.8%, 25.8%, 25.8%, 25.8%, 25.8%, —, 25.8%, 25.8% |
| deepseek vs opencode | Primary exact-response | wall_s | 1 | 1 | 100.0% | 22.2% | 22.2%, 22.2%, —, 22.2%, 22.2%, 22.2%, 22.2%, 22.2% |
| deepseek vs opencode | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | -56.9% | -56.9%, -56.9%, —, -56.9%, -56.9%, -56.9%, -56.9%, -56.9% |
| opencode vs deepseek | Primary exact-response | wall_s | 1 | 1 | 100.0% | -28.6% | -28.6%, -28.6%, —, -28.6%, -28.6%, -28.6%, -28.6%, -28.6% |
| opencode vs deepseek | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | 36.3% | 36.3%, 36.3%, —, 36.3%, 36.3%, 36.3%, 36.3%, 36.3% |
| deepseek vs opencode | Super alias | wall_s | 2 | 2 | 100.0% | -70.4% | -70.4%, -70.4%, -70.4%, -70.4%, -70.4%, 12.1%, -152.9%, -70.4% |
| deepseek vs opencode | Super alias | strict_tokens | 2 | 2 | 100.0% | -134.9% | -134.9%, -134.9%, -134.9%, -134.9%, -134.9%, -141.2%, -128.5%, -134.9% |
| opencode vs deepseek | Super alias | wall_s | 2 | 2 | 100.0% | 23.3% | 23.3%, 23.3%, 23.3%, 23.3%, 23.3%, -13.8%, 60.5%, 23.3% |
| opencode vs deepseek | Super alias | strict_tokens | 2 | 2 | 100.0% | 57.4% | 57.4%, 57.4%, 57.4%, 57.4%, 57.4%, 58.5%, 56.2%, 57.4% |
| deepseek vs opencode | All routes descriptive | wall_s | 3 | 3 | 100.0% | 12.1% | 12.1%, 12.1%, -70.4%, 12.1%, 12.1%, 17.2%, -65.3%, 12.1% |
| deepseek vs opencode | All routes descriptive | strict_tokens | 3 | 3 | 100.0% | -128.5% | -128.5%, -128.5%, -134.9%, -128.5%, -128.5%, -99.1%, -92.7%, -128.5% |
| opencode vs deepseek | All routes descriptive | wall_s | 3 | 3 | 100.0% | -13.8% | -13.8%, -13.8%, 23.3%, -13.8%, -13.8%, -21.2%, 15.9%, -13.8% |
| opencode vs deepseek | All routes descriptive | strict_tokens | 3 | 3 | 100.0% | 56.2% | 56.2%, 56.2%, 57.4%, 56.2%, 56.2%, 47.4%, 46.3%, 56.2% |
| deepseek vs pi | Primary exact-response | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| deepseek vs pi | Primary exact-response | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| pi vs deepseek | Primary exact-response | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| pi vs deepseek | Primary exact-response | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| deepseek vs pi | Super alias | wall_s | 1 | 1 | 100.0% | -60.5% | -60.5%, -60.5%, -60.5%, -60.5%, -60.5%, —, -60.5%, -60.5% |
| deepseek vs pi | Super alias | strict_tokens | 1 | 1 | 100.0% | -70.6% | -70.6%, -70.6%, -70.6%, -70.6%, -70.6%, —, -70.6%, -70.6% |
| pi vs deepseek | Super alias | wall_s | 1 | 1 | 100.0% | 37.7% | 37.7%, 37.7%, 37.7%, 37.7%, 37.7%, —, 37.7%, 37.7% |
| pi vs deepseek | Super alias | strict_tokens | 1 | 1 | 100.0% | 41.4% | 41.4%, 41.4%, 41.4%, 41.4%, 41.4%, —, 41.4%, 41.4% |
| deepseek vs pi | All routes descriptive | wall_s | 1 | 1 | 100.0% | -60.5% | -60.5%, -60.5%, -60.5%, -60.5%, -60.5%, —, -60.5%, -60.5% |
| deepseek vs pi | All routes descriptive | strict_tokens | 1 | 1 | 100.0% | -70.6% | -70.6%, -70.6%, -70.6%, -70.6%, -70.6%, —, -70.6%, -70.6% |
| pi vs deepseek | All routes descriptive | wall_s | 1 | 1 | 100.0% | 37.7% | 37.7%, 37.7%, 37.7%, 37.7%, 37.7%, —, 37.7%, 37.7% |
| pi vs deepseek | All routes descriptive | strict_tokens | 1 | 1 | 100.0% | 41.4% | 41.4%, 41.4%, 41.4%, 41.4%, 41.4%, —, 41.4%, 41.4% |
| opencode vs pi | Primary exact-response | wall_s | 1 | 1 | 100.0% | 17.9% | 17.9%, 17.9%, 17.9%, 17.9%, 17.9%, —, 17.9%, 17.9% |
| opencode vs pi | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | 54.4% | 54.4%, 54.4%, 54.4%, 54.4%, 54.4%, —, 54.4%, 54.4% |
| pi vs opencode | Primary exact-response | wall_s | 1 | 1 | 100.0% | -21.8% | -21.8%, -21.8%, -21.8%, -21.8%, -21.8%, —, -21.8%, -21.8% |
| pi vs opencode | Primary exact-response | strict_tokens | 1 | 1 | 100.0% | -119.3% | -119.3%, -119.3%, -119.3%, -119.3%, -119.3%, —, -119.3%, -119.3% |
| opencode vs pi | Super alias | wall_s | 2 | 2 | 100.0% | 1.2% | 1.2%, 1.2%, 1.2%, 1.2%, 1.2%, -34.1%, 1.2%, 36.5% |
| opencode vs pi | Super alias | strict_tokens | 2 | 2 | 100.0% | -29.7% | -29.7%, -29.7%, -29.7%, -29.7%, -29.7%, -84.8%, -29.7%, 25.4% |
| pi vs opencode | Super alias | wall_s | 2 | 2 | 100.0% | -16.0% | -16.0%, -16.0%, -16.0%, -16.0%, -16.0%, 25.4%, -16.0%, -57.5% |
| pi vs opencode | Super alias | strict_tokens | 2 | 2 | 100.0% | 6.0% | 6.0%, 6.0%, 6.0%, 6.0%, 6.0%, 45.9%, 6.0%, -34.0% |
| opencode vs pi | All routes descriptive | wall_s | 3 | 3 | 100.0% | 17.9% | 17.9%, 17.9%, 17.9%, 17.9%, 17.9%, -34.1%, 17.9%, 27.2% |
| opencode vs pi | All routes descriptive | strict_tokens | 3 | 3 | 100.0% | 25.4% | 25.4%, 25.4%, 25.4%, 25.4%, 25.4%, -84.8%, 25.4%, 39.9% |
| pi vs opencode | All routes descriptive | wall_s | 3 | 3 | 100.0% | -21.8% | -21.8%, -21.8%, -21.8%, -21.8%, -21.8%, 25.4%, -21.8%, -39.7% |
| pi vs opencode | All routes descriptive | strict_tokens | 3 | 3 | 100.0% | -34.0% | -34.0%, -34.0%, -34.0%, -34.0%, -34.0%, 45.9%, -34.0%, -76.7% |
| lightning vs ultra | Exact-response route descriptive | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| lightning vs ultra | Exact-response route descriptive | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| ultra vs lightning | Exact-response route descriptive | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| ultra vs lightning | Exact-response route descriptive | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| lightning vs super | Alias contrast descriptive | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| lightning vs super | Alias contrast descriptive | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| super vs lightning | Alias contrast descriptive | wall_s | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| super vs lightning | Alias contrast descriptive | strict_tokens | 0 | 0 | — | — | —, —, —, —, —, —, —, — |
| ultra vs super | Alias contrast descriptive | wall_s | 3 | 3 | 100.0% | -130.3% | -130.3%, -130.3%, -130.3%, -130.3%, -130.3%, 37.5%, -164.0%, -130.3% |
| ultra vs super | Alias contrast descriptive | strict_tokens | 3 | 3 | 100.0% | -20.6% | -20.6%, -20.6%, -20.6%, -20.6%, -20.6%, 29.8%, -59.0%, -20.6% |
| super vs ultra | Alias contrast descriptive | wall_s | 3 | 3 | 100.0% | 56.6% | 56.6%, 56.6%, 56.6%, 56.6%, 56.6%, -59.9%, 61.5%, 56.6% |
| super vs ultra | Alias contrast descriptive | strict_tokens | 3 | 3 | 100.0% | 17.1% | 17.1%, 17.1%, 17.1%, 17.1%, 17.1%, -42.4%, 33.2%, 17.1% |

