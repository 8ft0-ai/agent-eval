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
