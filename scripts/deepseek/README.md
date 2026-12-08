# DeepSeek Harness — offline integration qualification

Version 0.2.2-rc.5, exact upstream source tag 9c2670d3bce5275e0d1610272958121af87787bb.
Dependency lock copied byte-for-byte from Agent Harness Lab candidate
228ec79dd98a099e6dc4962eed0ffc70961b7eb0, PR #9, SHA-256
e698ccc70d017fca3d65f81e18cb6bcad74b51ba89117b3eb1e7b858aa8d5035.
Lab CI 47583436873 and one mediated tool-free Lightning inference passed;
this is not a claim of native hosted streaming/tool compatibility.

This candidate tests actual stock headless tool execution against a two-response
synthetic SSE fixture through Agent Eval's existing Unix socket relay, launcher,
network namespace, disposable workspace and independent fixture test. No live
credentials, external inference, graded benchmark cells or legacy runner
changes. A successful probe is prerequisite to a separate bounded live
qualification. The existing MiniMax latch and historical evidence are unchanged.

The first qualification (47905939239) reached two requests, correctly modified
the fixture, and correlated the tool result, but missed the agent-side test
marker. Upstream workspace-write policy confines writes to /task and temporary
directories; the existing fixture additionally requires /test-evidence, already
a dedicated disposable writable mount in the unchanged outer sandbox. The
offline-only invocation explicitly grants that directory using stock --add-dir
and invokes the read-only test by absolute path. The second request must now
contain a zero exit marker and the genuine test marker; the fixture proof file
must match the input digest before independent replay. No broad access, network,
host path, approval escalation or scored execution permission is added.
The exact original missing-marker cause remains a hypothesis until rerun.

The second qualification (47907164619) restored the tool test marker and
agent-side test evidence. It failed only on the erroneous requirement for
a literal [exit code: 0]. The exact upstream renderer
packages/shell/tool-bash/src/render.ts at 9c2670d3bce5275e0d1610272958121af87787bb
omits the exit marker when exitCode is zero; nonzero exits, signals,
timeouts, sandbox denials and stderr add extra text. Require the exact
expected digest-bearing stdout line (optional final LF), and independently
verify the regular single-link proof file before replay. Reject unexpected
text, malformed content and wrong markers. No acceptance criterion is
removed; the native success representation is corrected. Original missing
marker cause was not isolated between the two initial changes.

## Bounded live route candidate

Separate trusted manual first-attempt workflow, never default CI. Uses the same
stock configuration and existing isolated relay; checks the synthetic fixture
proof before independent replay. Fixed order Lightning, Ultra, Super; stop on
first failed route. Maximum eight upstream requests per route, no upstream or
agent-provider retries, maximum 4096 output tokens per request, 240 seconds
agent wall-clock bound, 25-minute workflow bound. A 200 must be SSE and ledger
must attest successful tool-call and stop, consistent allowlisted identity,
complete provider-reported usage, and genuine proof. The Super alias is
explicitly route-qualified only, not verified checkpoint identity. No alternate
provider, no score, no replay, no billable fallback. Actual charges remain
unverified by this technical probe. Sanitised receipt and validated request
ledger retained as bounded Actions artefacts; no prompts, content or tool args.
No change to frozen runner files, old registration, controller or result rows.
The live workflow must be integrated and offline checks pass before one manual
dispatch. This is a separate qualification, not authority to start scoring.

## Live qualification disposition (8 December 2026)

Run 47952895894, exact revision fb68db6f1c5a9f76c2edb8890886fd8af6ac139d,
artefact 16120611230 (ZIP SHA256
107474d71c2f2b974ab433b305338c9cac41fc6d7563554ed3fb84a537eed083):
Lightning PASS (4/4, 28437 tokens, 18.18 s), Ultra PASS (5/5, 34019
tokens, 24.27 s); Super HOLD (3/4, 20160 known tokens, 17.14 s,
final HTTP 503, exit 126, independent and pre-replay proof PASS).
All six files, per-route ledger hashes, identities and request sequences
independently verified. Super served the previously qualified route alias;
checkpoint identity remains unverified. No retries or fallback; billing
unverified. These are non-scored qualification observations only.

Owner authorised one additional Super-only qualification after the above
failure. Retain Lightning and Ultra passes, never replay those fixtures
for this follow-up. The new explicit workflow scope changes selection
only; exact package, adapter, relay, fixture, request limits and evidence
contract remain unchanged. Dispatch once on reviewed main with scope
super-only and authorise_qualification=true, first attempt only. Stop
again on failure; no automatic retry or further follow-up authorisation.

## Scored cohort

Super-only follow-up 47968135873 PASS: six successful requests, 42568
reported tokens, 29.26 s, zero retries, clean exit, independent test and
pre-replay proof PASS. Artifact 16125993146, ZIP SHA256
897b272db4471da545794ff46945045fc04d891eeaa8dd730ddaafbeb5c29eeb;
both evidence files, hashes, identities, sequence and usage independently
verified. Preserve the original 503 failure. Lightning and Ultra remain PASS.

Owner authorised scored integration and evaluation: separate
deepseek-24-v1-20261208 cohort, one repetition of each of eight existing
tasks on Lightning, Ultra and Super (24 total). Freeze the reviewed merged
source as standalone-deepseek-v1, pass the exact SHA to the existing master
controller, first-attempt main workflow only, max_cells=24, no recursion.
No changes to v11/v12 tags, tasks, independent grader or historical receipts.
Use existing sandbox, scored pacing, retry/circuit breakers and source-only
collection. Stock DSH configuration retains qualified 32768 context and
4096 output ceiling, native retries disabled; existing relay retries remain
bounded as with other scored agents. No alternate provider/paid fallback.
All input is public benchmark material; previously documented dependency
risks are restricted to this isolated execution. Super alias is a route
claim, not checkpoint verification. Billing is unverified.
Stop on provenance, provider or collection HOLD; no automatic replay.
Offline smoke uses a synthetic edit of a real frozen task, verifies native
tool result, patch, telemetry and independent grader; no inference and no
publication of a score from that test.
