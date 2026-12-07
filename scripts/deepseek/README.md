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
