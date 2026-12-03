# Standalone public-visible benchmark

Protocol: public_visible_v1 — visible-test pass percentage, **not** historical private /90.
Unattempted and ungradeable cells have no numerical score.
Across-revision totals are inventory ONLY, never a comparable leaderboard.

## Separated frozen runner cohorts (do not pool results)

| Runner revision | Configuration | Graded | Terminal | Attempts |
|---|---|---:|---:|---:|
| `20525640c5379226e89f4e39feb2ce91114692c6` | `full-440-v11-remaining-20261202` | 16 | 18 | 19 |
| `2370b8e0646922ee34a0f2fb0a41fcf646c4c29e` | `full-440-v10-remaining-20261201` | 45 | 47 | 47 |
| `34553b200c0172cf5e35de844558d296967a635a` | `full-440-v7-route-qualified-20261130` | 73 | 77 | 77 |
| `460b7d92f387db356bfbce38942502a7e67b5317` | `credential-acceptance-20261129` | 1 | 1 | 1 |
| `460b7d92f387db356bfbce38942502a7e67b5317` | `smoke-no-credential` | 0 | 1 | 1 |
| `73978049ccea58747b234b0c201adb81a0490ea1` | `matched-2x2x2-20261129` | 8 | 8 | 8 |
| `73978049ccea58747b234b0c201adb81a0490ea1` | `telemetry-v2-smoke` | 1 | 1 | 1 |
| `8c0795c5e107a3826a97503fa88c43fe04f74358` | `ultra-paced-v5-20261129` | 16 | 16 | 16 |
| `8ec369e22e5b4473ee455eea2ed93a554d742c46` | `matched-2x2x8-v3-20261129` | 28 | 32 | 32 |
| `8ec369e22e5b4473ee455eea2ed93a554d742c46` | `telemetry-v3-smoke` | 1 | 1 | 1 |
| `a931a56c7d80d39f70f989f2f048dc0e7f226bb7` | `full-440-v4-20261129` | 25 | 28 | 28 |
| `d62bf8161aa269e217dc57595218c1ba8afd0e28` | `full-440-v6-20261130` | 1 | 2 | 2 |
| `d62bf8161aa269e217dc57595218c1ba8afd0e28` | `timeout-900-v6-20261130` | 1 | 1 | 1 |
| `d862ada762deefe2c534d5a92e0ce549a315b4ec` | `v8-bridge-recovery-20261201` | 0 | 1 | 1 |
| `fcfe616f129650984fff1a6abaee3569476a039b` | `full-440-v9-remaining-20261201` | 22 | 28 | 28 |
| `fcfe616f129650984fff1a6abaee3569476a039b` | `v9-upstream-recovery-20261201` | 1 | 1 | 1 |

## Agent × model: pooled inventory only (8 first-pass tasks)

| Agent | ultra | lightning | bolt | super | minimax |
|---|---:|---:|---:|---:|---:|
| opencode | 32/34/34 | 15/18/18 | 2/2/2 | 1/2/2 | 1/1/1 |
| mini | 28/30/30 | 17/18/18 | 0/0/0 | 0/0/0 | 0/0/0 |
| cline | 20/21/21 | 8/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| goose | 14/16/16 | 8/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| pi | 7/8/8 | 8/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| copilot | 8/8/8 | 7/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| claude | 7/8/8 | 7/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| continue | 8/8/8 | 8/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| qwen | 8/8/8 | 7/8/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| codex | 8/10/10 | 6/7/8 | 0/0/0 | 0/0/0 | 0/0/0 |
| aider | 4/8/8 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |

## LLM telemetry (instrumented attempts only)

Instrumented: 261; historical/unavailable: 3.
Strict token totals remain unavailable if *any* upstream attempt lacks usage.
Known subtotals include only provider-reported usage; they are not full billed totals or estimates.

| ID | Provider attempts | Retries | Error rate | p50 ms | p95 ms | Strict input | Strict output | Known input | Known output | Successful response usage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0091d8012f821ab11387e414 | 23 | 0 | 0.0 | 1429.0 | 5396.5 | 228367 | 4772 | 228367 | 4772 | 1.0 |
| 00a34bb61e9169fa2be64d45 | 30 | 0 | 0.0 | 1344.5 | 6628.5 | 184426 | 4126 | 184426 | 4126 | 1.0 |
| 0127e2d352d0e0073877271d | 16 | 0 | 0.0 | 1815.0 | 12143.5 | 79772 | 2859 | 79772 | 2859 | 1.0 |
| 01e9496470e0b68408a44601 | 21 | 0 | 0.0 | 1245.0 | 6181.0 | 190778 | 4887 | 190778 | 4887 | 1.0 |
| 02d28a558ff82f86350faea2 | 25 | 0 | 0.0 | 1850.0 | 8067.2 | 144422 | 3083 | 144422 | 3083 | 1.0 |
| 044a63151acd1de5930b5123 | 13 | 0 | 0.0 | 808.0 | 5260.2 | 53748 | 3259 | 53748 | 3259 | 1.0 |
| 0528db74537ddc6164f63952 | 61 | 32 | 0.6885 | 63.0 | 5517.0 | — | — | 90824 | 4066 | 1.0 |
| 0681a993690cd64e9a743fcc | 21 | 0 | 0.0 | 732.0 | 11254.0 | 172799 | 8503 | 172799 | 8503 | 1.0 |
| 06c2e382b459ff65c026164e | 18 | 0 | 0.0 | 1243.0 | 8450.0 | 107997 | 4954 | 107997 | 4954 | 1.0 |
| 071dfbaf5af6c3a8cc9a050b | 19 | 0 | 0.0 | 1798.0 | 14863.0 | 114972 | 4113 | 114972 | 4113 | 1.0 |
| 07ae422845436aa93e68bcd7 | 30 | 8 | 0.2667 | 1576.5 | 4529.8 | — | — | 110386 | 2595 | 1.0 |
| 095bab0a97c4c7d673c46109 | 21 | 0 | 0.0 | 2309.0 | 6301.0 | 168646 | 3468 | 168646 | 3468 | 1.0 |
| 096d3599453fc2dbee135ee4 | 13 | 0 | 0.0 | 1446.0 | 7403.6 | 61661 | 3361 | 61661 | 3361 | 1.0 |
| 09c11380e0ff7b78b07dd7fc | 18 | 0 | 0.0 | 2062.0 | 8571.9 | 99022 | 2934 | 99022 | 2934 | 1.0 |
| 09e3f923690628434b07ab41 | 23 | 0 | 0.0 | 1993.0 | 5173.1 | 84165 | 3058 | 84165 | 3058 | 1.0 |
| 09f03e8babb53faa8119b9c3 | 20 | 0 | 0.0 | 2091.0 | 6816.9 | 138880 | 2906 | 138880 | 2906 | 1.0 |
| 0b642aa43b5d401893ac524d | 17 | 0 | 0.0 | 3069.0 | 7753.8 | 81809 | 3236 | 81809 | 3236 | 1.0 |
| 0c315e632033eaca307232d2 | 29 | 0 | 0.0 | 1856.0 | 8527.0 | 166020 | 3709 | 166020 | 3709 | 1.0 |
| 0c83e61836ad4d9ceb530a79 | 18 | 0 | 0.0 | 2663.5 | 24781.8 | 101403 | 3063 | 101403 | 3063 | 1.0 |
| 0e9fadc0301cb99f58fa7428 | 18 | 0 | 0.0 | 4142.0 | 14119.4 | 152807 | 3306 | 152807 | 3306 | 1.0 |
| 0f234e980e87c13698451fa4 | 18 | 0 | 0.0 | 1381.5 | 6477.7 | 184824 | 7107 | 184824 | 7107 | 1.0 |
| 0f7aea0730dad852da6773df | 18 | 0 | 0.0 | 2554.5 | 6320.9 | 82976 | 2217 | 82976 | 2217 | 1.0 |
| 0f9cef3c4d96dd8420751d51 | 39 | 0 | 0.0 | 2010.0 | 9901.2 | 217665 | 4212 | 217665 | 4212 | 1.0 |
| 104edfe91bec5394ed0700b6 | 12 | 0 | 0.0 | 2283.5 | 9751.3 | 58187 | 3728 | 58187 | 3728 | 1.0 |
| 108e82edd8b6ff9789478580 | 28 | 0 | 0.0 | 1367.5 | 7331.2 | 121242 | 5892 | 121242 | 5892 | 1.0 |
| 111a4269f35c7a4f679ac2f6 | 25 | 0 | 0.0 | 720.0 | 3048.8 | 118135 | 3572 | 118135 | 3572 | 1.0 |
| 130b848ac4e116a641589e8d | 23 | 0 | 0.0 | 2396.0 | 8980.3 | 216437 | 3890 | 216437 | 3890 | 1.0 |
| 13377398ceffd993fdff5f19 | 44 | 23 | 0.7273 | 43.0 | 4369.3 | — | — | 68337 | 1690 | 1.0 |
| 139a1f69837b13072aa4a2da | 20 | 0 | 0.0 | 1728.0 | 22160.7 | 346559 | 8546 | 346559 | 8546 | 1.0 |
| 143d1f6c2c369297251ab73b | 16 | 0 | 0.0 | 2941.0 | 7635.2 | 118504 | 2380 | 118504 | 2380 | 1.0 |
| 147c4b72e62f699c3775aca6 | 22 | 0 | 0.0 | 3087.0 | 38093.1 | 183616 | 6274 | 183616 | 6274 | 1.0 |
| 14ee97d4a9158fbd3befcb05 | 15 | 0 | 0.0 | 2678.0 | 10015.8 | 68611 | 1795 | 68611 | 1795 | 1.0 |
| 15c633df9f03eb6039a25ad9 | 24 | 0 | 0.0 | 587.5 | 9539.2 | 135038 | 6631 | 135038 | 6631 | 1.0 |
| 16a47fa5a92ae1bff6bf7948 | 18 | 3 | 0.2222 | 2130.5 | 15577.2 | — | — | 80795 | 1724 | 1.0 |
| 179dc71940ad0a9ed7bc52e9 | 8 | 0 | 0.0 | 3443.5 | 7172.0 | 28427 | 835 | 28427 | 835 | 1.0 |
| 17c8b4d127f470d95fce48ef | 18 | 0 | 0.0 | 3582.0 | 16957.2 | 139688 | 3783 | 139688 | 3783 | 1.0 |
| 1872c07d2e5e0837b94c72e6 | 128 | 79 | 0.8828 | 18.0 | 1874.9 | — | — | 67873 | 7529 | 1.0 |
| 19c2d436b732b9d8fb618119 | 18 | 0 | 0.0 | 2738.0 | 12894.1 | 139587 | 3248 | 139587 | 3248 | 1.0 |
| 1ad484c55f7b3e91adf50598 | 20 | 0 | 0.0 | 1083.5 | 7632.1 | 75787 | 5143 | 75787 | 5143 | 1.0 |
| 1b228f2d137437d2aba0a49d | 23 | 0 | 0.0 | 1134.0 | 8977.9 | 138078 | 6097 | 138078 | 6097 | 1.0 |
| 1e615d3ad47c4b5e7e8fd1e9 | 28 | 0 | 0.0 | 682.0 | 6265.4 | 120750 | 3475 | 120750 | 3475 | 1.0 |
| 1ed5acd78f1d9b9576a71014 | 3 | 0 | 0.3333 | 2698.0 | 31820.2 | — | — | 13522 | 246 | 1.0 |
| 200d95ffef6cd80c8b546696 | 11 | 0 | 0.0 | 2751.0 | 7505.0 | 180819 | 1473 | 180819 | 1473 | 1.0 |
| 216a43743b946b37d9581f5b | 18 | 0 | 0.0 | 1075.0 | 4310.0 | 344919 | 4005 | 344919 | 4005 | 1.0 |
| 24e3ce1daf4aec80fe260107 | 14 | 0 | 0.0 | 2026.5 | 16052.0 | 85017 | 2014 | 85017 | 2014 | 1.0 |
| 24fd23f4eda5ea40bbc5f8d1 | 23 | 0 | 0.0 | 3468.0 | 14146.0 | 132126 | 3357 | 132126 | 3357 | 1.0 |
| 2586b6bd0b697db97f6f177f | 16 | 0 | 0.0 | 1313.0 | 5055.0 | 76016 | 3673 | 76016 | 3673 | 1.0 |
| 2873be51709084505dfb2a11 | 32 | 7 | 0.2188 | 2196.5 | 6744.3 | — | — | 106038 | 2094 | 1.0 |
| 2a0b9454c30765b302672ab0 | 18 | 5 | 0.2778 | 1502.0 | 9110.1 | — | — | 55135 | 1706 | 1.0 |
| 2b5b6fea5f7298a1e8d1cfb0 | 23 | 6 | 0.2609 | 1928.0 | 8972.0 | — | — | 144962 | 1941 | 1.0 |
| 2cce975ab0baa4f766e08d93 | 16 | 0 | 0.0 | 1577.0 | 3505.0 | 72495 | 2139 | 72495 | 2139 | 1.0 |
| 2d7eccb2d996f307caedd758 | 14 | 0 | 0.0 | 907.5 | 8759.1 | 74871 | 4783 | 74871 | 4783 | 1.0 |
| 2daf93a536108eba00ce4228 | 13 | 0 | 0.0 | 647.0 | 12803.6 | 55419 | 7715 | 55419 | 7715 | 1.0 |
| 2e49eca9d537789c83f74b50 | 69 | 0 | 0.0 | 1565.0 | 7383.4 | 1494554 | 17907 | 1494554 | 17907 | 1.0 |
| 3008e4b40f9ea3f06390f522 | 17 | 0 | 0.0 | 2960.0 | 6607.0 | 112149 | 2580 | 112149 | 2580 | 1.0 |
| 303573d6a336b8f81c3f618a | 15 | 0 | 0.0 | 6995.0 | 41125.6 | 193929 | 3761 | 193929 | 3761 | 1.0 |
| 307c82e753599058e43dc029 | 40 | 0 | 0.025 | 493.0 | 2747.9 | — | — | 212669 | 4882 | 1.0 |
| 31f19713014c189296da2b0c | 18 | 0 | 0.0 | 2223.0 | 19320.5 | 110697 | 6531 | 110697 | 6531 | 1.0 |
| 3206ad1f0d061560c7294fef | 29 | 0 | 0.0 | 1038.0 | 10447.2 | 240173 | 10148 | 240173 | 10148 | 1.0 |
| 32274e5a0194cfa4f1a589f7 | 22 | 0 | 0.0 | 1213.5 | 8876.3 | 201134 | 11128 | 201134 | 11128 | 1.0 |
| 325b04a8b462235455ba6728 | 15 | 0 | 0.0 | 671.0 | 5610.4 | 54536 | 3124 | 54536 | 3124 | 1.0 |
| 32ca6b2f97541a34a0c00c20 | 29 | 0 | 0.069 | 5379.0 | 32318.4 | — | — | 116696 | 5001 | 1.0 |
| 34a96d398644101c1c307321 | 21 | 6 | 0.2857 | 2518.0 | 6794.0 | — | — | 107768 | 2754 | 1.0 |
| 34c94284ee3f83c6a1052cc3 | 19 | 0 | 0.0 | 1577.0 | 8699.0 | 400911 | 7806 | 400911 | 7806 | 1.0 |
| 358bbcd86f046eece8af8b80 | 31 | 0 | 0.0 | 744.0 | 4505.5 | 168275 | 4728 | 168275 | 4728 | 1.0 |
| 36cba66089cf9e49f7fae5f5 | 16 | 0 | 0.0 | 2431.0 | 10197.0 | 71633 | 2687 | 71633 | 2687 | 1.0 |
| 3714ce0567fa7b4a11f8aefc | 24 | 0 | 0.0 | 2368.0 | 15242.5 | 221328 | 3863 | 221328 | 3863 | 1.0 |
| 39073ea82786bc8390e39215 | 22 | 0 | 0.0 | 1107.0 | 5714.8 | 127606 | 4603 | 127606 | 4603 | 1.0 |
| 39621a5ec5985e6e7e51c937 | 18 | 0 | 0.0 | 2290.5 | 17142.1 | 145914 | 4263 | 145914 | 4263 | 1.0 |
| 39d54de8edf30bdf567dbd75 | 17 | 0 | 0.0 | 1481.0 | 3957.4 | 75530 | 2154 | 75530 | 2154 | 1.0 |
| 3a671bbc7520c411d7f28b5e | 16 | 0 | 0.0 | 4252.5 | 9744.8 | 263688 | 2387 | 263688 | 2387 | 1.0 |
| 3da44ee9dd1a43f51a7bb1a7 | 14 | 0 | 0.0 | 899.5 | 8582.6 | 100600 | 4062 | 100600 | 4062 | 1.0 |
| 3f28342b2a9491c145503eb1 | 15 | 0 | 0.0 | 3910.0 | 12514.0 | 264919 | 2861 | 264919 | 2861 | 1.0 |
| 40a7653f5644a664ff9626e3 | 14 | 1 | 0.0714 | 2602.5 | 10281.1 | — | — | 58246 | 2321 | 1.0 |
| 411be5caa118be61cc308a4e | 26 | 12 | 0.5769 | 48.5 | 6838.0 | — | — | 54733 | 1403 | 1.0 |
| 41798e8d8503fd5505922a93 | 24 | 0 | 0.0 | 3597.0 | 33789.6 | 151465 | 5365 | 151465 | 5365 | 1.0 |
| 418721d46edb6a87e9c534c9 | 18 | 0 | 0.0 | 958.5 | 12950.9 | 394970 | 8727 | 394970 | 8727 | 1.0 |
| 41af56771e7cdefa0d2501a3 | 30 | 7 | 0.2333 | 2089.5 | 11645.7 | — | — | 140959 | 4416 | 1.0 |
| 41deb23e808ea6bbf6c8b04e | 23 | 7 | 0.3043 | 1751.0 | 8046.0 | — | — | 73408 | 2337 | 1.0 |
| 420acda943f7a965a0124fe8 | 28 | 0 | 0.0 | 1340.5 | 21357.1 | 352768 | 10209 | 352768 | 10209 | 1.0 |
| 42a406f0fdfa39d745e3cb59 | 14 | 3 | 0.2143 | 2089.0 | 8476.3 | — | — | 66009 | 1463 | 1.0 |
| 450fcae5a79fd0455706bae2 | 23 | 0 | 0.0 | 1153.0 | 13713.2 | 359173 | 16046 | 359173 | 16046 | 1.0 |
| 45752fbcad5ce0c0c50ca819 | 7 | 1 | 0.1429 | 4145.0 | 60673.5 | — | — | 2964 | 241 | 0.3333 |
| 45d693df6c480e8148c3d6a8 | 20 | 0 | 0.0 | 794.0 | 4800.4 | 181343 | 2403 | 181343 | 2403 | 1.0 |
| 4686cac9e914f3abed24c3fa | 16 | 0 | 0.0 | 1213.5 | 27548.8 | 144811 | 11070 | 144811 | 11070 | 1.0 |
| 46a3ffef40566a638c43545f | 37 | 9 | 0.2432 | 1660.0 | 4831.0 | — | — | 137922 | 2977 | 1.0 |
| 46e658e639a9053d5d5b69ea | 40 | 8 | 0.3 | 3949.0 | 35056.0 | — | — | 138756 | 6224 | 1.0 |
| 48aecac108aa4fe8b11962f0 | 23 | 7 | 0.3478 | 1378.0 | 16454.2 | — | — | 124117 | 843 | 1.0 |
| 494c39c31ef7bbf7adea98d6 | 20 | 0 | 0.0 | 1375.5 | 8700.4 | 71706 | 7073 | 71706 | 7073 | 1.0 |
| 49b00f2d67bcceeda0dd6450 | 17 | 0 | 0.0 | 1524.0 | 4097.8 | 86227 | 3461 | 86227 | 3461 | 1.0 |
| 49c7530a3350d8178685ee92 | 31 | 0 | 0.0 | 1846.0 | 10208.0 | 234333 | 7826 | 234333 | 7826 | 1.0 |
| 4b038138e73bb4199b8f747d | 32 | 0 | 0.0 | 1198.0 | 4221.3 | 158370 | 3431 | 158370 | 3431 | 1.0 |
| 4d10ced04421eff3bb6cbfc4 | 15 | 0 | 0.0 | 2008.0 | 8448.1 | 116367 | 3536 | 116367 | 3536 | 1.0 |
| 4e03a1870d61c78e46242def | 14 | 0 | 0.0 | 3117.5 | 16096.1 | 247369 | 2033 | 247369 | 2033 | 1.0 |
| 4e0f67e4da4c6bddd16f69fa | 24 | 12 | 0.6667 | 45.5 | 2364.4 | — | — | 44789 | 1265 | 1.0 |
| 4eb1d7b8573df2627c0c385f | 16 | 0 | 0.0 | 7506.0 | 30053.8 | 240319 | 3968 | 240319 | 3968 | 1.0 |
| 4f903b7b30b1fbcb0d61f896 | 2 | 0 | 0.0 | 16135.5 | 19421.8 | — | — | — | — | 0.0 |
| 4f96d9a19463d085dcdfc199 | 34 | 0 | 0.0 | 2228.0 | 14758.3 | 262111 | 7339 | 262111 | 7339 | 1.0 |
| 500c897e7c438a40dbad1cbe | 23 | 0 | 0.0 | 1494.0 | 5445.2 | 115388 | 3201 | 115388 | 3201 | 1.0 |
| 526c34a6e7f9dfd8ef855ca0 | 21 | 0 | 0.0 | 2817.0 | 7096.0 | 113065 | 3544 | 113065 | 3544 | 1.0 |
| 52884ea9284de8d3dc8d9a42 | 11 | 0 | 0.0 | 740.0 | 5010.5 | 42495 | 2358 | 42495 | 2358 | 1.0 |
| 541a0e6189a49fc8068fdb1a | 37 | 1 | 0.027 | 2765.0 | 12111.0 | — | — | 185321 | 4233 | 1.0 |
| 54c650d0ff84eab9608b9a50 | 23 | 0 | 0.0 | 1591.0 | 4930.2 | 128642 | 4205 | 128642 | 4205 | 1.0 |
| 55c5c6a731d05762a3bc6b24 | 26 | 8 | 0.3077 | 2016.5 | 9037.0 | — | — | 158513 | 2601 | 1.0 |
| 5649d9768431606aa294b524 | 21 | 0 | 0.0 | 1304.0 | 5935.0 | 123047 | 6127 | 123047 | 6127 | 1.0 |
| 57604906ec541cdc4b0a1971 | 19 | 0 | 0.0 | 3593.0 | 20700.1 | 114923 | 4190 | 114923 | 4190 | 1.0 |
| 5b95bd883b0ee897de2d16c3 | 18 | 0 | 0.0 | 755.0 | 7853.2 | 72213 | 3643 | 72213 | 3643 | 1.0 |
| 5c8d32794c5e40b851b4e10c | 16 | 0 | 0.0 | 1993.0 | 5574.2 | 113016 | 2502 | 113016 | 2502 | 1.0 |
| 5d386de8d1c86cb72731b777 | 17 | 0 | 0.0 | 3439.0 | 10517.2 | 67466 | 2390 | 67466 | 2390 | 1.0 |
| 5df501a22662ba3fca4a2ef9 | 17 | 0 | 0.0 | 1738.0 | 19834.8 | 337916 | 12454 | 337916 | 12454 | 1.0 |
| 5e9064e5ae9d978a5a25c297 | 21 | 0 | 0.0 | 795.0 | 5916.0 | 186436 | 2711 | 186436 | 2711 | 1.0 |
| 5f0888b9fc6c6105de28367a | 19 | 0 | 0.0 | 1963.0 | 18233.7 | 145045 | 13970 | 145045 | 13970 | 1.0 |
| 6022963a88081f47f7ae53cc | 31 | 7 | 0.2258 | 2368.0 | 13972.5 | — | — | 103399 | 2258 | 1.0 |
| 62d069de175c175cd6329927 | 27 | 0 | 0.0 | 1921.0 | 7536.5 | 132980 | 3120 | 132980 | 3120 | 1.0 |
| 64c82ef845ad42772631abbf | 10 | 0 | 0.0 | 1333.0 | 8028.9 | 44948 | 3091 | 44948 | 3091 | 1.0 |
| 66363637d69cd9365ff37f87 | 19 | 0 | 0.0 | 2668.0 | 13684.5 | 101704 | 4188 | 101704 | 4188 | 1.0 |
| 66c83e9453df608e436d6cac | 17 | 0 | 0.0 | 1547.0 | 2915.0 | 54135 | 1417 | 54135 | 1417 | 1.0 |
| 676807020d97d02980217010 | 22 | 0 | 0.0 | 2588.5 | 6757.0 | 191910 | 4908 | 191910 | 4908 | 1.0 |
| 67f03f0b68da8469bcce4cef | 16 | 0 | 0.0 | 855.0 | 18900.2 | 219881 | 13122 | 219881 | 13122 | 1.0 |
| 685cf4f3cba1b6c9315cdf3b | 17 | 0 | 0.0 | 830.0 | 10297.6 | 187801 | 6101 | 187801 | 6101 | 1.0 |
| 6884d91c5bc04d7a9367c2e2 | 25 | 0 | 0.0 | 1173.0 | 4421.2 | 141356 | 5847 | 141356 | 5847 | 1.0 |
| 6c8bbfaf21302b6d05af10fd | 22 | 7 | 0.3182 | 2589.5 | 22469.4 | — | — | 225864 | 3272 | 1.0 |
| 6d28fd07aae91073dc7283d7 | 30 | 0 | 0.0 | 826.0 | 2838.0 | 211994 | 4795 | 211994 | 4795 | 1.0 |
| 6f756f1eda78e3964d361a2e | 10 | 0 | 0.0 | 6908.0 | 28565.9 | 37467 | 3576 | 37467 | 3576 | 1.0 |
| 71204d355f3a3db36de7c95c | 15 | 0 | 0.0 | 820.0 | 9083.4 | 83069 | 5654 | 83069 | 5654 | 1.0 |
| 71591133ee3259fa53373c64 | 22 | 0 | 0.0 | 2601.5 | 11269.6 | 88533 | 3078 | 88533 | 3078 | 1.0 |
| 732a034a4abfd2087e1249cb | 27 | 0 | 0.0 | 1230.0 | 9676.0 | 151352 | 6256 | 151352 | 6256 | 1.0 |
| 732d785664b9f8c84bd592e1 | 128 | 0 | 0.0 | 1702.5 | 7336.4 | 2859034 | 26735 | 2859034 | 26735 | 1.0 |
| 73405d4298ba0d1568510ae7 | 20 | 0 | 0.0 | 3416.5 | 17885.5 | 185480 | 5615 | 185480 | 5615 | 1.0 |
| 74adc5d21f48fb5934532ae3 | 19 | 0 | 0.0 | 1660.0 | 6875.3 | 122415 | 1678 | 122415 | 1678 | 1.0 |
| 74e4e472fb8160141d07d6c4 | 27 | 0 | 0.0 | 714.0 | 5696.5 | 144687 | 5012 | 144687 | 5012 | 1.0 |
| 76eeb9fb3423bb246b4e3529 | 38 | 0 | 0.0 | 3871.5 | 13507.8 | 870879 | 31840 | 870879 | 31840 | 1.0 |
| 7736b1052701122862bed4ae | 23 | 0 | 0.0 | 2734.0 | 12714.9 | 124408 | 4308 | 124408 | 4308 | 1.0 |
| 784181b247b045c90e460ee7 | 15 | 0 | 0.0 | 1921.0 | 8150.3 | 76063 | 2543 | 76063 | 2543 | 1.0 |
| 786c281ab147b53a07fc9c08 | 19 | 0 | 0.0 | 760.0 | 5293.0 | 113796 | 3931 | 113796 | 3931 | 1.0 |
| 78e5839dc4346307c5743df7 | 16 | 0 | 0.0 | 4924.0 | 17977.8 | 128034 | 3573 | 128034 | 3573 | 1.0 |
| 7a1e867cdf9e106efde77bad | 15 | 0 | 0.0 | 621.0 | 10072.6 | 52327 | 3747 | 52327 | 3747 | 1.0 |
| 7a7a6eb61f641506ad515103 | 26 | 0 | 0.0 | 1242.5 | 7495.8 | 199153 | 23610 | 199153 | 23610 | 1.0 |
| 7b0bd5f2f0dc035c77945949 | 16 | 0 | 0.0 | 1369.0 | 5293.8 | 71643 | 2072 | 71643 | 2072 | 1.0 |
| 7bd0a7a16c8fc427c68bad61 | 16 | 0 | 0.0 | 2215.0 | 6658.2 | 72087 | 2220 | 72087 | 2220 | 1.0 |
| 7c13e0fe3b5d868f81150ae8 | 25 | 0 | 0.0 | 695.0 | 4477.4 | 211982 | 9740 | 211982 | 9740 | 1.0 |
| 7cd7ff1bf10bab26252e7ade | 14 | 0 | 0.0 | 2498.5 | 6247.0 | 232869 | 1656 | 232869 | 1656 | 1.0 |
| 7cd933dd9428ef56c6a4108a | 22 | 6 | 0.2727 | 1859.5 | 6260.6 | — | — | 103450 | 2874 | 1.0 |
| 80d7007e68ff08042b4958db | 9 | 0 | 0.0 | 1884.0 | 7510.6 | 42440 | 2875 | 42440 | 2875 | 1.0 |
| 838a42a143a9efc0f5c4afab | 1 | 0 | 0.0 | 6683.0 | 6683.0 | — | — | — | — | 0.0 |
| 83de6cde82bb0e42c0174d83 | 19 | 0 | 0.0 | 1645.0 | 5678.8 | 315950 | 5671 | 315950 | 5671 | 1.0 |
| 83fbf221d4625df5ee244674 | 22 | 0 | 0.0 | 2405.0 | 8225.4 | 130737 | 4029 | 130737 | 4029 | 1.0 |
| 85010d456bfd2f9e9d06d804 | 24 | 0 | 0.0 | 4836.0 | 17176.3 | 149594 | 6786 | 149594 | 6786 | 1.0 |
| 8635e05b65261fd17dd905b2 | 17 | 7 | 0.4706 | 2258.0 | 10964.0 | — | — | 37249 | 1533 | 1.0 |
| 8947fcb19bea9228bf6acd17 | 11 | 0 | 0.0 | 2604.0 | 12481.5 | 34495 | 1648 | 34495 | 1648 | 1.0 |
| 8a8589196c4ce31c396e7cac | 16 | 0 | 0.0 | 2202.0 | 8949.8 | 274224 | 2350 | 274224 | 2350 | 1.0 |
| 8b960a8132c232af5c6d32e6 | 15 | 0 | 0.0 | 936.0 | 63245.0 | 167089 | 20430 | 167089 | 20430 | 1.0 |
| 8c9dc47629bfada86c51ff65 | 40 | 11 | 0.275 | 1967.5 | 5798.6 | — | — | 152502 | 2991 | 1.0 |
| 8cdb228c82f23f3040844542 | 17 | 0 | 0.0 | 3936.0 | 9792.8 | 130522 | 3136 | 130522 | 3136 | 1.0 |
| 8d9365351f9dfaf72126948d | 33 | 0 | 0.0 | 1012.0 | 4148.4 | 196442 | 4717 | 196442 | 4717 | 1.0 |
| 8e583299cc2aeacb73ef07a2 | 16 | 0 | 0.0 | 3974.5 | 11780.8 | 52184 | 2621 | 52184 | 2621 | 1.0 |
| 8ed7354dd4c933af9fd99c42 | 33 | 11 | 0.3636 | 1755.0 | 10402.2 | — | — | 158274 | 3329 | 1.0 |
| 8f4d20658e188ae8d36b911b | 19 | 0 | 0.0 | 1544.0 | 11176.5 | 96337 | 7923 | 96337 | 7923 | 1.0 |
| 90302992dd1725561871eb45 | 18 | 0 | 0.0 | 2542.5 | 31484.0 | 104147 | 16790 | 104147 | 16790 | 1.0 |
| 9091fc246f76c7d934afb0c2 | 19 | 0 | 0.0 | 2273.0 | 7654.3 | 115223 | 3320 | 115223 | 3320 | 1.0 |
| 90f96f0069776783939e12f9 | 18 | 0 | 0.0 | 4785.0 | 18008.5 | 70548 | 2559 | 70548 | 2559 | 1.0 |
| 93be37d3c83257ba87ffbf0d | 29 | 8 | 0.3448 | 1923.0 | 9731.2 | — | — | 62789 | 2718 | 1.0 |
| 93f0a4348a1061dc6f46bf95 | 17 | 0 | 0.0 | 1401.0 | 4791.2 | 54962 | 1989 | 54962 | 1989 | 1.0 |
| 958fa871194585d09a5d2f82 | 24 | 11 | 0.625 | 89.0 | 4486.8 | — | — | 47492 | 1311 | 1.0 |
| 96f0517a55b6a51c0dc85d6f | 21 | 0 | 0.0 | 2483.0 | 6535.0 | 199617 | 5066 | 199617 | 5066 | 1.0 |
| 970d5ff9b18921a820156c8b | 26 | 6 | 0.2308 | 3256.0 | 18039.5 | — | — | 276339 | 4447 | 1.0 |
| 97c854c9bacd163325e45439 | 32 | 0 | 0.0 | 720.5 | 6649.7 | 232176 | 6062 | 232176 | 6062 | 1.0 |
| 97d64fc55927a8521e8477d4 | 18 | 0 | 0.0 | 936.5 | 5068.2 | 61932 | 2949 | 61932 | 2949 | 1.0 |
| 982ccdbb310c0c15e908207a | 28 | 7 | 0.25 | 2099.0 | 11864.7 | — | — | 91458 | 2191 | 1.0 |
| 996df4dbbb7374df35b8af67 | 19 | 0 | 0.0 | 1785.0 | 8484.7 | 153063 | 4370 | 153063 | 4370 | 1.0 |
| 9a373fddbc7dc73388a0e306 | 8 | 0 | 0.0 | 15826.5 | 71065.1 | — | — | 9976 | 1610 | 0.5 |
| 9cb53ef30a3e529c0bf6e73c | 16 | 0 | 0.0 | 2165.0 | 6486.2 | 84088 | 2447 | 84088 | 2447 | 1.0 |
| 9e78a8d07593f94c36a23669 | 47 | 0 | 0.0 | 1270.0 | 6951.5 | 956381 | 16156 | 956381 | 16156 | 1.0 |
| 9eed020cae9c4ab1af4088b2 | 8 | 0 | 0.0 | 4256.0 | 11004.0 | 52005 | 4931 | 52005 | 4931 | 1.0 |
| 9f5e2c4c5867e878af184db5 | 25 | 11 | 0.6 | 47.0 | 5630.2 | — | — | 64719 | 1121 | 1.0 |
| a1464b8c80ad805b03a8348d | 47 | 26 | 0.7447 | 44.0 | 3518.0 | — | — | 76121 | 2174 | 1.0 |
| a2ae82b47bc29ccf83c18bd0 | 18 | 0 | 0.0 | 1862.5 | 8802.2 | 92426 | 3497 | 92426 | 3497 | 1.0 |
| a3d79e1e03c419b3ec6910dd | 17 | 0 | 0.0 | 1800.0 | 34369.6 | 106060 | 8900 | 106060 | 8900 | 1.0 |
| a478045b69a87160212b81d8 | 26 | 0 | 0.0 | 1477.5 | 4952.5 | 122581 | 3351 | 122581 | 3351 | 1.0 |
| a506690489901d69b71731da | 18 | 0 | 0.0 | 2456.5 | 7550.6 | 128744 | 2659 | 128744 | 2659 | 1.0 |
| a653d56eb542d2432a9b9b22 | 45 | 2 | 0.0444 | 838.0 | 4805.2 | — | — | 306611 | 8695 | 1.0 |
| a6e3804fa5ec7b06e3c922f0 | 13 | 0 | 0.0 | 4656.0 | 31396.0 | 224982 | 3190 | 224982 | 3190 | 1.0 |
| a7559ced7dde1cd1a1e5a46e | 34 | 0 | 0.0294 | 648.0 | 5244.1 | — | — | 224273 | 5674 | 1.0 |
| a88d1552133d4b2ade3348bb | 27 | 0 | 0.0 | 1483.0 | 10203.6 | 184510 | 5628 | 184510 | 5628 | 1.0 |
| a9f72c8a77eed810ba80b624 | 36 | 8 | 0.2222 | 2303.5 | 8043.8 | — | — | 251643 | 2578 | 1.0 |
| aa7992a7e0dfe38a20ff7876 | 15 | 0 | 0.0 | 3702.0 | 12294.9 | 208518 | 5541 | 208518 | 5541 | 1.0 |
| ac1bec68e33353563ab4a177 | 25 | 1 | 0.04 | 1543.0 | 5854.6 | — | — | 87277 | 3394 | 1.0 |
| acc250a0bdbd541f5c6d861f | 15 | 0 | 0.0 | 2267.0 | 11525.0 | 126286 | 1706 | 126286 | 1706 | 1.0 |
| adf4370ed0c3205d093bdec0 | 26 | 0 | 0.0 | 1312.5 | 3085.0 | 117175 | 2619 | 117175 | 2619 | 1.0 |
| ae615e251c3b234588f87d81 | 18 | 3 | 0.1667 | 2695.0 | 12525.8 | — | — | 58924 | 2510 | 1.0 |
| afed2cfd3fd322f27c3bcbff | 27 | 0 | 0.0 | 1505.0 | 13414.9 | 429142 | 9421 | 429142 | 9421 | 1.0 |
| b021bf5efdfb23f6f6b970c9 | 26 | 0 | 0.0 | 1549.0 | 5605.2 | 402650 | 7481 | 402650 | 7481 | 1.0 |
| b090c47d07e60ea0f0618d76 | 107 | 59 | 0.7477 | 46.0 | 2559.0 | — | — | 174169 | 4891 | 1.0 |
| b196417e0a00913a3fba460b | 35 | 19 | 0.6857 | 48.0 | 3183.6 | — | — | 63593 | 1532 | 1.0 |
| b2e418d186d7d0385988bf91 | 22 | 0 | 0.0 | 3450.0 | 12762.1 | 153642 | 7424 | 153642 | 7424 | 1.0 |
| b4618b0f7d03413a2d1826c5 | 13 | 3 | 0.2308 | 8478.0 | 33318.2 | — | — | 133356 | 3004 | 1.0 |
| b7dc8a77c698dba9c31e8be9 | 22 | 0 | 0.0 | 1307.5 | 35962.3 | 227804 | 16170 | 227804 | 16170 | 1.0 |
| b855412dbed21e055610c745 | 18 | 0 | 0.0 | 1075.5 | 14387.6 | 147336 | 5062 | 147336 | 5062 | 1.0 |
| b86ebe64069c315cbfac4281 | 26 | 0 | 0.0 | 1033.5 | 8827.8 | 278668 | 10787 | 278668 | 10787 | 1.0 |
| b9c5af913389b9ce65d76b12 | 23 | 0 | 0.0 | 3091.0 | 8317.7 | 212756 | 2856 | 212756 | 2856 | 1.0 |
| ba047ad0287175ba477cab28 | 14 | 0 | 0.0 | 962.0 | 34150.4 | 80921 | 8482 | 80921 | 8482 | 1.0 |
| bac2ba07a995475f35ec5c6e | 21 | 0 | 0.0 | 1184.0 | 4346.0 | 384202 | 5017 | 384202 | 5017 | 1.0 |
| bb33a2dc50ba323d21175c01 | 2 | 0 | 0.0 | 12779.0 | 13864.4 | — | — | — | — | 0.0 |
| bc2ebc717d1795d8b6a11e28 | 32 | 11 | 0.3438 | 1271.0 | 7701.8 | — | — | 132693 | 3326 | 1.0 |
| be8ee99b9a1a53c46c7f3e69 | 26 | 0 | 0.0 | 1998.0 | 4386.2 | 125484 | 3608 | 125484 | 3608 | 1.0 |
| beddfd7a61084f60d5d7360e | 17 | 0 | 0.0588 | 825.0 | 6541.8 | — | — | 73823 | 3483 | 1.0 |
| c23f7023e2e62137244ee9f9 | 11 | 0 | 0.0 | 2105.0 | 14892.5 | 200920 | 4625 | 200920 | 4625 | 1.0 |
| c43aa8d2409d8f0a6f5dd7fa | 28 | 5 | 0.1786 | 2439.0 | 18141.1 | — | — | 101124 | 2418 | 1.0 |
| c4b0e75600afb79b4ac5c98f | 11 | 0 | 0.0 | 1401.0 | 11088.0 | 137368 | 4570 | 137368 | 4570 | 1.0 |
| c55e5d747f9ad5c90a423fa0 | 24 | 0 | 0.0 | 3287.5 | 12361.9 | 90910 | 3576 | 90910 | 3576 | 1.0 |
| c75007ab96d6366040afcfb4 | 30 | 0 | 0.0 | 1572.5 | 5390.7 | 130979 | 3039 | 130979 | 3039 | 1.0 |
| c9332ad05e0ef757e620d516 | 23 | 0 | 0.0 | 3559.0 | 11414.5 | 117074 | 3918 | 117074 | 3918 | 1.0 |
| caf6c8fb103e93c6f9e3db07 | 42 | 0 | 0.0 | 1720.5 | 12815.8 | 324135 | 22056 | 324135 | 22056 | 1.0 |
| cc0d4c94a6c8d810b3eaddd8 | 18 | 0 | 0.0 | 1222.0 | 11431.8 | 176377 | 7276 | 176377 | 7276 | 1.0 |
| cc2b8d5785ec681cdfb268a9 | 28 | 8 | 0.2857 | 1530.0 | 7555.0 | — | — | 137112 | 2558 | 1.0 |
| ccea403b4c1e62683bd2036f | 22 | 0 | 0.0 | 2150.5 | 5773.7 | 82463 | 2443 | 82463 | 2443 | 1.0 |
| ce8c9406982fd812bab38f15 | 11 | 0 | 0.0 | 6001.0 | 52351.5 | 154849 | 4468 | 154849 | 4468 | 1.0 |
| cf9e914f0a3175372f21ad0d | 12 | 0 | 0.0 | 7793.5 | 27881.4 | 150082 | 3276 | 150082 | 3276 | 1.0 |
| d0b8edc029861d5f5338a49a | 26 | 0 | 0.0 | 1317.0 | 10166.2 | 298949 | 11646 | 298949 | 11646 | 1.0 |
| d1af8a44474b0f3f732dc717 | 24 | 0 | 0.0 | 1407.0 | 7889.3 | 248108 | 10432 | 248108 | 10432 | 1.0 |
| d1d2bc875f3fced35e4e8839 | 35 | 0 | 0.0 | 2964.0 | 10421.7 | 658942 | 22828 | 658942 | 22828 | 1.0 |
| d362e61d05682393cfe865e7 | 22 | 0 | 0.0 | 2759.5 | 14185.3 | 187296 | 3945 | 187296 | 3945 | 1.0 |
| d39c84c47cb4b292180eddc4 | 39 | 11 | 0.2821 | 1866.0 | 7185.4 | — | — | 264567 | 3241 | 1.0 |
| d5ceb1fdad1684a6770434a8 | 30 | 12 | 0.4333 | 1428.0 | 11725.0 | — | — | 119510 | 2338 | 1.0 |
| d7704fb39d29b37585c5fd7b | 16 | 0 | 0.0 | 2772.5 | 13580.8 | 126061 | 3652 | 126061 | 3652 | 1.0 |
| d93cff39e1e855b7142fce69 | 4 | 0 | 0.0 | 7865.5 | 68120.0 | — | — | 1055 | 330 | 0.25 |
| db7cfb6684f4762e4d46c479 | 38 | 0 | 0.0 | 1761.5 | 7048.2 | — | — | 846465 | 10599 | 0.9737 |
| dbfaa487614a75e66ba8eb34 | 17 | 0 | 0.0 | 1024.0 | 8531.0 | 89238 | 4908 | 89238 | 4908 | 1.0 |
| ddddffc0ea62d1c7f336675e | 17 | 0 | 0.0 | 1417.0 | 6244.8 | 83474 | 3539 | 83474 | 3539 | 1.0 |
| de0b32f69334729d1cd3501e | 17 | 0 | 0.0 | 2736.0 | 19310.8 | 283481 | 8698 | 283481 | 8698 | 1.0 |
| de7ce99a64f0f5056b048973 | 40 | 9 | 0.225 | 1849.0 | 5124.7 | — | — | 166527 | 3402 | 1.0 |
| df114ebeabbadfeb2a8a905a | 12 | 0 | 0.0 | 2781.0 | 7729.1 | 62390 | 1563 | 62390 | 1563 | 1.0 |
| e058debc1649fa927c76c292 | 20 | 0 | 0.0 | 4027.0 | 12686.8 | 90888 | 2274 | 90888 | 2274 | 1.0 |
| e20f630a71557172d17185c9 | 9 | 4 | 0.4444 | 1570.0 | 5821.6 | — | — | 15088 | 823 | 1.0 |
| e3f9a5eb7d6576df55d5095f | 38 | 0 | 0.0 | 2344.0 | 23054.0 | 953371 | 27400 | 953371 | 27400 | 1.0 |
| e410944b4251a15267d71c4a | 24 | 0 | 0.0 | 765.0 | 3729.9 | 90040 | 3777 | 90040 | 3777 | 1.0 |
| e4c2113297a7d2e4741f5554 | 18 | 0 | 0.0 | 2849.5 | 24357.6 | 321669 | 3429 | 321669 | 3429 | 1.0 |
| e4f05fe5c7373484d4fa27c8 | 19 | 0 | 0.0 | 856.0 | 6247.6 | 167837 | 3539 | 167837 | 3539 | 1.0 |
| e657aae8c0e99175c8f27ac5 | 21 | 0 | 0.0 | 2189.0 | 14299.0 | 156043 | 14460 | 156043 | 14460 | 1.0 |
| e9bc256a813ae49f4e34ceb1 | 15 | 0 | 0.0 | 2263.0 | 17164.8 | 74067 | 2466 | 74067 | 2466 | 1.0 |
| ec0b5f73ec2b6981f4cc7fd9 | 14 | 0 | 0.0 | 1092.0 | 12911.9 | 68847 | 5688 | 68847 | 5688 | 1.0 |
| eeab2ead572d7720665f75e7 | 27 | 0 | 0.037 | 874.0 | 7931.0 | — | — | 188102 | 6383 | 1.0 |
| ef0453ac7a7a0f531bf53bd9 | 15 | 0 | 0.0 | 1139.0 | 11076.5 | 135103 | 5890 | 135103 | 5890 | 1.0 |
| ef2ab01707ebc8619313777f | 15 | 0 | 0.0 | 2722.0 | 10035.2 | 120362 | 2005 | 120362 | 2005 | 1.0 |
| ef4573074b817c2faebbade3 | 14 | 0 | 0.0 | 1521.0 | 5131.8 | 70773 | 2526 | 70773 | 2526 | 1.0 |
| efdd1164d1051f70db65ca1c | 42 | 2 | 0.0476 | 826.0 | 3038.6 | — | — | 361245 | 8910 | 1.0 |
| f12642f83d52b09a7bffad77 | 20 | 0 | 0.0 | 659.5 | 4052.8 | 134663 | 4165 | 134663 | 4165 | 1.0 |
| f210dcab0e73a6dd723df321 | 21 | 0 | 0.0 | 2971.0 | 6303.0 | 80063 | 3033 | 80063 | 3033 | 1.0 |
| f2baa6880a446655226d2fa3 | 30 | 0 | 0.0 | 757.5 | 13799.4 | 412132 | 16084 | 412132 | 16084 | 1.0 |
| f4598fdfd4969c6dea49839f | 26 | 0 | 0.0 | 1880.5 | 8821.0 | 111901 | 2939 | 111901 | 2939 | 1.0 |
| f6321f7d590f0b089f0faf2c | 24 | 0 | 0.0 | 1374.5 | 6419.7 | 108805 | 3618 | 108805 | 3618 | 1.0 |
| f6b3a95237a87abb4a5eba57 | 17 | 0 | 0.0 | 1541.0 | 5020.6 | 70817 | 2213 | 70817 | 2213 | 1.0 |
| f709cd26fd01c150e6806db7 | 25 | 0 | 0.0 | 1801.0 | 6945.6 | 179110 | 3914 | 179110 | 3914 | 1.0 |
| f7675f169be4f860468545b4 | 24 | 0 | 0.0 | 676.5 | 5349.6 | 92038 | 3583 | 92038 | 3583 | 1.0 |
| f7697d9487f79a5b17036376 | 9 | 0 | 0.1111 | 6433.0 | 282743.8 | — | — | 9219 | 299 | 0.5 |
| fa1970040963f3b0e6b5ec20 | 16 | 0 | 0.0 | 1893.5 | 3434.8 | 74358 | 2324 | 74358 | 2324 | 1.0 |
| fb594d8ab4e30a9407899a38 | 87 | 49 | 0.7701 | 51.0 | 4555.4 | — | — | 107994 | 4041 | 1.0 |
| fcfdbd7fc3bedb700c52b1da | 2 | 0 | 0.0 | 15155.5 | 17807.3 | — | — | — | — | 0.0 |
| fd05de68e8c14525c8092222 | 9 | 0 | 0.0 | 2319.0 | 6323.2 | 32493 | 1348 | 32493 | 1348 | 1.0 |
| ff5cf41ad34a9748b8acd04c | 11 | 0 | 0.0 | 7142.0 | 20805.0 | 144116 | 1903 | 144116 | 1903 | 1.0 |
| ff8860a7778b53a018751f7b | 9 | 0 | 0.0 | 2789.0 | 22865.8 | 114361 | 7147 | 114361 | 7147 | 1.0 |
Input tokens per successfully graded task (strict): unavailable (n=238).
Known input token subtotal across graded tasks: 38368045 (coverage: 185/238 complete attempt totals; not a full billing estimate).
Output tokens per successfully graded task (strict): unavailable (n=238).
Known output token subtotal across graded tasks: 1170413 (coverage: 185/238 complete attempt totals; not a full billing estimate).

## Instrumentation and outcome coverage

| Agent | Attempts | Graded | Clean exits | LLM covered | Lifecycle covered | Tool execution covered |
|---|---:|---:|---:|---:|---:|---:|
| opencode | 57 | 51 | 56 | 55 | 55 | 0 |
| mini | 48 | 45 | 48 | 48 | 48 | 0 |
| cline | 29 | 28 | 25 | 29 | 29 | 0 |
| goose | 24 | 22 | 21 | 24 | 24 | 0 |
| pi | 16 | 15 | 16 | 16 | 16 | 0 |
| copilot | 16 | 15 | 16 | 16 | 16 | 0 |
| claude | 16 | 14 | 16 | 16 | 16 | 0 |
| continue | 16 | 16 | 10 | 16 | 16 | 0 |
| qwen | 16 | 15 | 16 | 16 | 16 | 0 |
| codex | 18 | 14 | 14 | 17 | 17 | 0 |
| aider | 8 | 4 | 8 | 8 | 8 | 0 |

## Attempts

| ID | Agent | Model | Task | Repeat | Status | Identity evidence | Exit | Termination | Visible grade | Workflow |
|---|---|---|---|---:|---|---|---|---|---:|---|
| 0091d8012f821ab11387e414 | codex | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/47020270780) |
| 00a34bb61e9169fa2be64d45 | mini | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46232511356) |
| 0127e2d352d0e0073877271d | opencode | ultra | refactor.backwards_compatible_api_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218823235) |
| 01e9496470e0b68408a44601 | codex | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46989197478) |
| 02d28a558ff82f86350faea2 | opencode | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46231289783) |
| 044a63151acd1de5930b5123 | claude | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46771665547) |
| 0528db74537ddc6164f63952 | mini | ultra | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46220870128) |
| 0681a993690cd64e9a743fcc | opencode | lightning | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210194976) |
| 06c2e382b459ff65c026164e | pi | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46604177003) |
| 071dfbaf5af6c3a8cc9a050b | opencode | ultra | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46232324354) |
| 07ae422845436aa93e68bcd7 | opencode | ultra | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46308573131) |
| 095bab0a97c4c7d673c46109 | cline | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46239164090) |
| 096d3599453fc2dbee135ee4 | opencode | super | feature.minimal_report_format_001 | 1 | graded | provider_route_alias_checkpoint_unverified | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46361060540) |
| 09c11380e0ff7b78b07dd7fc | opencode | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218226544) |
| 09e3f923690628434b07ab41 | mini | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46232710200) |
| 09f03e8babb53faa8119b9c3 | goose | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46373352952) |
| 0b642aa43b5d401893ac524d | opencode | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46364134319) |
| 0c315e632033eaca307232d2 | mini | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46365512827) |
| 0c83e61836ad4d9ceb530a79 | opencode | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46364810122) |
| 0e9fadc0301cb99f58fa7428 | codex | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46535807867) |
| 0f234e980e87c13698451fa4 | cline | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46576748620) |
| 0f7aea0730dad852da6773df | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46255014393) |
| 0f9cef3c4d96dd8420751d51 | mini | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46366958332) |
| 104edfe91bec5394ed0700b6 | opencode | lightning | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46221934466) |
| 108e82edd8b6ff9789478580 | opencode | bolt | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46360808831) |
| 111a4269f35c7a4f679ac2f6 | mini | lightning | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46223240627) |
| 130b848ac4e116a641589e8d | cline | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46369714494) |
| 13377398ceffd993fdff5f19 | goose | ultra | review.unsigned_observer_token_001 | 1 | graded | — | unclean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46242961076) |
| 139a1f69837b13072aa4a2da | qwen | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46838738727) |
| 143d1f6c2c369297251ab73b | goose | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46254830359) |
| 147c4b72e62f699c3775aca6 | goose | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46408550275) |
| 14ee97d4a9158fbd3befcb05 | opencode | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46231562551) |
| 15c633df9f03eb6039a25ad9 | mini | lightning | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46224051566) |
| 16a47fa5a92ae1bff6bf7948 | cline | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46305378545) |
| 179dc71940ad0a9ed7bc52e9 | continue | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46427239525) |
| 17c8b4d127f470d95fce48ef | goose | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46374378978) |
| 1872c07d2e5e0837b94c72e6 | continue | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | unclean | request_budget_exhausted | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46783147723) |
| 19c2d436b732b9d8fb618119 | cline | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46371672901) |
| 1ad484c55f7b3e91adf50598 | claude | lightning | review.unsigned_observer_token_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46750720111) |
| 1b228f2d137437d2aba0a49d | claude | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46749971448) |
| 1e615d3ad47c4b5e7e8fd1e9 | opencode | bolt | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46350287994) |
| 1ed5acd78f1d9b9576a71014 | codex | ultra | root_cause.relay_request_correlation_001 | 1 | provider_blocked | provider_response_exact | unclean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46520869540) |
| 200d95ffef6cd80c8b546696 | copilot | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46415406853) |
| 216a43743b946b37d9581f5b | copilot | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46627029915) |
| 24e3ce1daf4aec80fe260107 | cline | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46370198145) |
| 24fd23f4eda5ea40bbc5f8d1 | continue | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46425490194) |
| 2586b6bd0b697db97f6f177f | continue | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | unclean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46782926632) |
| 2873be51709084505dfb2a11 | mini | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46309249322) |
| 2a0b9454c30765b302672ab0 | opencode | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46363271878) |
| 2b5b6fea5f7298a1e8d1cfb0 | codex | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46537893851) |
| 2cce975ab0baa4f766e08d93 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46231442224) |
| 2d7eccb2d996f307caedd758 | mini | lightning | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46223062955) |
| 2daf93a536108eba00ce4228 | opencode | lightning | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210362254) |
| 2e49eca9d537789c83f74b50 | cline | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46576190286) |
| 3008e4b40f9ea3f06390f522 | cline | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46370880404) |
| 303573d6a336b8f81c3f618a | qwen | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46437388070) |
| 307c82e753599058e43dc029 | mini | lightning | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210715246) |
| 31f19713014c189296da2b0c | opencode | lightning | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46221258847) |
| 3206ad1f0d061560c7294fef | mini | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46574706136) |
| 32274e5a0194cfa4f1a589f7 | opencode | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46554230116) |
| 325b04a8b462235455ba6728 | mini | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46223687896) |
| 32ca6b2f97541a34a0c00c20 | claude | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46421561822) |
| 34a96d398644101c1c307321 | cline | ultra | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46311811928) |
| 34c94284ee3f83c6a1052cc3 | copilot | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46628365466) |
| 358bbcd86f046eece8af8b80 | continue | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46782386930) |
| 36cba66089cf9e49f7fae5f5 | pi | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46413477202) |
| 3714ce0567fa7b4a11f8aefc | cline | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46253820401) |
| 39073ea82786bc8390e39215 | pi | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46604435725) |
| 39621a5ec5985e6e7e51c937 | cline | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46372529758) |
| 39d54de8edf30bdf567dbd75 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46213703510) |
| 3a671bbc7520c411d7f28b5e | copilot | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46416215548) |
| 3da44ee9dd1a43f51a7bb1a7 | cline | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46575969091) |
| 3f28342b2a9491c145503eb1 | copilot | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46417130582) |
| 40a7653f5644a664ff9626e3 | opencode | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46363824439) |
| 411be5caa118be61cc308a4e | cline | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46238473766) |
| 41798e8d8503fd5505922a93 | pi | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46413857173) |
| 418721d46edb6a87e9c534c9 | copilot | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46749524543) |
| 41af56771e7cdefa0d2501a3 | mini | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46256353379) |
| 41deb23e808ea6bbf6c8b04e | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46361629274) |
| 420acda943f7a965a0124fe8 | goose | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46602388620) |
| 42a406f0fdfa39d745e3cb59 | goose | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46306859633) |
| 450fcae5a79fd0455706bae2 | goose | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46602768965) |
| 45752fbcad5ce0c0c50ca819 | aider | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46538807624) |
| 45d693df6c480e8148c3d6a8 | codex | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46843588047) |
| 4686cac9e914f3abed24c3fa | opencode | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46553064937) |
| 46a3ffef40566a638c43545f | mini | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46255594620) |
| 46e658e639a9053d5d5b69ea | claude | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46423620912) |
| 48aecac108aa4fe8b11962f0 | codex | ultra | root_cause.relay_request_correlation_001 | 1 | provider_blocked | provider_response_exact | unclean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46440839917) |
| 494c39c31ef7bbf7adea98d6 | claude | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46770728832) |
| 49b00f2d67bcceeda0dd6450 | pi | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46603608646) |
| 49c7530a3350d8178685ee92 | mini | ultra | refactor.backwards_compatible_api_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46233510879) |
| 4b038138e73bb4199b8f747d | mini | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46233303343) |
| 4d10ced04421eff3bb6cbfc4 | cline | ultra | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46239330135) |
| 4e03a1870d61c78e46242def | copilot | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46414654950) |
| 4e0f67e4da4c6bddd16f69fa | cline | ultra | recovery.stale_handover_001 | 1 | graded | — | unclean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46238662019) |
| 4eb1d7b8573df2627c0c385f | qwen | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46439204906) |
| 4f903b7b30b1fbcb0d61f896 | aider | ultra | refactor.backwards_compatible_api_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46540641491) |
| 4f96d9a19463d085dcdfc199 | mini | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46368121858) |
| 500c897e7c438a40dbad1cbe | opencode | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218695735) |
| 526c34a6e7f9dfd8ef855ca0 | opencode | ultra | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46231716639) |
| 52884ea9284de8d3dc8d9a42 | continue | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46782701816) |
| 541a0e6189a49fc8068fdb1a | claude | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46418297573) |
| 54c650d0ff84eab9608b9a50 | mini | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46233766571) |
| 55c5c6a731d05762a3bc6b24 | codex | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46536683202) |
| 5649d9768431606aa294b524 | continue | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | unclean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46837742704) |
| 57604906ec541cdc4b0a1971 | opencode | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46255248945) |
| 5b95bd883b0ee897de2d16c3 | mini | lightning | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46223374248) |
| 5c8d32794c5e40b851b4e10c | cline | ultra | refactor.backwards_compatible_api_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46239021519) |
| 5d386de8d1c86cb72731b777 | pi | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46410845658) |
| 5df501a22662ba3fca4a2ef9 | qwen | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46841985313) |
| 5e9064e5ae9d978a5a25c297 | codex | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46843030648) |
| 5f0888b9fc6c6105de28367a | opencode | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46553800536) |
| 6022963a88081f47f7ae53cc | continue | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46427517056) |
| 62d069de175c175cd6329927 | mini | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46366060096) |
| 64c82ef845ad42772631abbf | pi | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46603932604) |
| 66363637d69cd9365ff37f87 | mini | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46369289799) |
| 66c83e9453df608e436d6cac | mini | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46219608477) |
| 676807020d97d02980217010 | cline | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46238848371) |
| 67f03f0b68da8469bcce4cef | cline | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46593126576) |
| 685cf4f3cba1b6c9315cdf3b | cline | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46575488506) |
| 6884d91c5bc04d7a9367c2e2 | mini | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46556684537) |
| 6c8bbfaf21302b6d05af10fd | qwen | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46433277892) |
| 6d28fd07aae91073dc7283d7 | mini | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46555728181) |
| 6f756f1eda78e3964d361a2e | opencode | lightning | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46221726960) |
| 71204d355f3a3db36de7c95c | opencode | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46553393998) |
| 71591133ee3259fa53373c64 | claude | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46423129948) |
| 732a034a4abfd2087e1249cb | continue | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | unclean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46837183708) |
| 732d785664b9f8c84bd592e1 | codex | lightning | recovery.stale_handover_001 | 1 | ungradeable | provider_response_exact | unclean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46844043400) |
| 73405d4298ba0d1568510ae7 | goose | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46409766574) |
| 74adc5d21f48fb5934532ae3 | goose | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46373703660) |
| 74e4e472fb8160141d07d6c4 | mini | lightning | refactor.backwards_compatible_api_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46223835508) |
| 76eeb9fb3423bb246b4e3529 | goose | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 3/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46594999458) |
| 7736b1052701122862bed4ae | mini | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46368805800) |
| 784181b247b045c90e460ee7 | opencode | ultra | refactor.backwards_compatible_api_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46232045405) |
| 786c281ab147b53a07fc9c08 | pi | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46603312453) |
| 78e5839dc4346307c5743df7 | cline | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46371215408) |
| 7a1e867cdf9e106efde77bad | mini | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46556082253) |
| 7a7a6eb61f641506ad515103 | opencode | lightning | refactor.backwards_compatible_api_001 | 1 | ungradeable | — | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46222296802) |
| 7b0bd5f2f0dc035c77945949 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46208751657) |
| 7bd0a7a16c8fc427c68bad61 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209636163) |
| 7c13e0fe3b5d868f81150ae8 | mini | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46575115722) |
| 7cd7ff1bf10bab26252e7ade | copilot | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46415074137) |
| 7cd933dd9428ef56c6a4108a | cline | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46253333147) |
| 80d7007e68ff08042b4958db | opencode | super | feature.minimal_report_format_001 | 1 | model_identity_unverified | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46350452992) |
| 838a42a143a9efc0f5c4afab | aider | ultra | review.unsigned_observer_token_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46539703939) |
| 83de6cde82bb0e42c0174d83 | qwen | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46841479597) |
| 83fbf221d4625df5ee244674 | pi | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46410336204) |
| 85010d456bfd2f9e9d06d804 | pi | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46412758583) |
| 8635e05b65261fd17dd905b2 | opencode | minimax | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46361227482) |
| 8947fcb19bea9228bf6acd17 | pi | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46411278853) |
| 8a8589196c4ce31c396e7cac | copilot | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46415739499) |
| 8b960a8132c232af5c6d32e6 | opencode | lightning | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46222738867) |
| 8c9dc47629bfada86c51ff65 | continue | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46429474137) |
| 8cdb228c82f23f3040844542 | goose | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46409299056) |
| 8d9365351f9dfaf72126948d | mini | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46556367459) |
| 8e583299cc2aeacb73ef07a2 | claude | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46420460611) |
| 8ed7354dd4c933af9fd99c42 | goose | ultra | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46307251322) |
| 8f4d20658e188ae8d36b911b | continue | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | unclean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46838234990) |
| 90302992dd1725561871eb45 | opencode | lightning | feature.minimal_report_format_001 | 1 | ungradeable | — | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46221436571) |
| 9091fc246f76c7d934afb0c2 | opencode | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209433393) |
| 90f96f0069776783939e12f9 | continue | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46428843836) |
| 93be37d3c83257ba87ffbf0d | claude | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46419205692) |
| 93f0a4348a1061dc6f46bf95 | mini | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46232888096) |
| 94b6be5fd4453ee62148687d | codex | lightning | performance.incremental_regression_001 | 1 | dispatch_intent | — | — | — | — | — |
| 958fa871194585d09a5d2f82 | cline | ultra | feature.minimal_report_format_001 | 1 | graded | — | unclean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46238289364) |
| 96f0517a55b6a51c0dc85d6f | codex | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/47019842483) |
| 970d5ff9b18921a820156c8b | qwen | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46434687195) |
| 97c854c9bacd163325e45439 | pi | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46626107542) |
| 97d64fc55927a8521e8477d4 | mini | lightning | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46223521349) |
| 982ccdbb310c0c15e908207a | continue | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46431997865) |
| 996df4dbbb7374df35b8af67 | goose | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46239500870) |
| 9a373fddbc7dc73388a0e306 | aider | ultra | security.auth_boundary_repair_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46548270688) |
| 9cb53ef30a3e529c0bf6e73c | opencode | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46232174108) |
| 9e78a8d07593f94c36a23669 | cline | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46577005321) |
| 9eed020cae9c4ab1af4088b2 | goose | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46594123812) |
| 9f5e2c4c5867e878af184db5 | cline | ultra | root_cause.relay_request_correlation_001 | 1 | provider_blocked | — | unclean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46234462162) |
| a1464b8c80ad805b03a8348d | goose | ultra | recovery.stale_handover_001 | 1 | provider_blocked | — | unclean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46243172686) |
| a2ae82b47bc29ccf83c18bd0 | opencode | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46231881962) |
| a3d79e1e03c419b3ec6910dd | opencode | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46222046197) |
| a478045b69a87160212b81d8 | mini | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | — | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46219968202) |
| a506690489901d69b71731da | goose | ultra | recovery.stale_handover_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46374062483) |
| a653d56eb542d2432a9b9b22 | claude | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46771888197) |
| a6e3804fa5ec7b06e3c922f0 | copilot | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46416621403) |
| a7559ced7dde1cd1a1e5a46e | mini | lightning | refactor.backwards_compatible_api_001 | 1 | provider_blocked | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46556999231) |
| a88d1552133d4b2ade3348bb | mini | ultra | refactor.backwards_compatible_api_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46220189446) |
| a9f72c8a77eed810ba80b624 | codex | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46532560351) |
| aa7992a7e0dfe38a20ff7876 | qwen | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46841091427) |
| ac1bec68e33353563ab4a177 | mini | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209990140) |
| acc250a0bdbd541f5c6d861f | codex | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46536311723) |
| ad6fe489f39f5ee804d06040 | opencode | ultra | feature.minimal_report_format_001 | 1 | setup_blocked | — | — | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46197607929) |
| adf4370ed0c3205d093bdec0 | mini | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46219418140) |
| ae615e251c3b234588f87d81 | claude | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46422478348) |
| afed2cfd3fd322f27c3bcbff | qwen | lightning | feature.minimal_report_format_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46839274133) |
| b021bf5efdfb23f6f6b970c9 | copilot | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 1/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46627324967) |
| b090c47d07e60ea0f0618d76 | mini | ultra | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46233956750) |
| b196417e0a00913a3fba460b | goose | ultra | feature.minimal_report_format_001 | 1 | graded | — | unclean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46242762802) |
| b2e418d186d7d0385988bf91 | opencode | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46364401646) |
| b4618b0f7d03413a2d1826c5 | qwen | ultra | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46438235547) |
| b7dc8a77c698dba9c31e8be9 | opencode | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46554945845) |
| b855412dbed21e055610c745 | goose | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46593797448) |
| b86ebe64069c315cbfac4281 | goose | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46594351340) |
| b9c5af913389b9ce65d76b12 | codex | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46529175206) |
| ba047ad0287175ba477cab28 | opencode | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46554561357) |
| bac2ba07a995475f35ec5c6e | copilot | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46627719327) |
| bb33a2dc50ba323d21175c01 | aider | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46539911231) |
| bc2ebc717d1795d8b6a11e28 | opencode | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46362309698) |
| be8ee99b9a1a53c46c7f3e69 | mini | ultra | recovery.stale_handover_001 | 1 | ungradeable | — | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46219746675) |
| beddfd7a61084f60d5d7360e | opencode | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46361474864) |
| c23f7023e2e62137244ee9f9 | copilot | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46628004920) |
| c43aa8d2409d8f0a6f5dd7fa | continue | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46426081984) |
| c4b0e75600afb79b4ac5c98f | qwen | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46840182427) |
| c55e5d747f9ad5c90a423fa0 | claude | ultra | recovery.stale_handover_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46420960174) |
| c75007ab96d6366040afcfb4 | mini | ultra | recovery.stale_handover_001 | 1 | ungradeable | — | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46233071596) |
| c9332ad05e0ef757e620d516 | pi | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46412208847) |
| caf6c8fb103e93c6f9e3db07 | claude | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46770991138) |
| cc0d4c94a6c8d810b3eaddd8 | goose | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46593513960) |
| cc2b8d5785ec681cdfb268a9 | goose | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46254115913) |
| ccea403b4c1e62683bd2036f | mini | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46366527447) |
| ce8c9406982fd812bab38f15 | qwen | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46440103249) |
| cf9e914f0a3175372f21ad0d | qwen | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46436718198) |
| d0b8edc029861d5f5338a49a | goose | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46594674434) |
| d1af8a44474b0f3f732dc717 | pi | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46604779141) |
| d1d2bc875f3fced35e4e8839 | cline | lightning | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46592636014) |
| d362e61d05682393cfe865e7 | cline | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46372082136) |
| d39c84c47cb4b292180eddc4 | codex | ultra | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46534208497) |
| d5ceb1fdad1684a6770434a8 | cline | ultra | recovery.stale_handover_001 | 1 | graded | — | unclean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46305820951) |
| d7704fb39d29b37585c5fd7b | goose | ultra | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46372976809) |
| d856bb82ad4e4bb434d1a5ef | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46198532213) |
| d93cff39e1e855b7142fce69 | aider | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46540205864) |
| db7cfb6684f4762e4d46c479 | copilot | lightning | security.auth_boundary_repair_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46629410456) |
| dbfaa487614a75e66ba8eb34 | opencode | lightning | recovery.stale_handover_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46553638548) |
| ddddffc0ea62d1c7f336675e | opencode | ultra | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46219072859) |
| de0b32f69334729d1cd3501e | qwen | lightning | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46840604885) |
| de7ce99a64f0f5056b048973 | mini | ultra | recovery.stale_handover_001 | 1 | graded | — | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46310051680) |
| df114ebeabbadfeb2a8a905a | cline | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46370576343) |
| e058debc1649fa927c76c292 | continue | ultra | security.auth_boundary_repair_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46431380019) |
| e20f630a71557172d17185c9 | opencode | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46308240163) |
| e3f9a5eb7d6576df55d5095f | copilot | lightning | refactor.backwards_compatible_api_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46628715589) |
| e410944b4251a15267d71c4a | claude | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46750403649) |
| e4c2113297a7d2e4741f5554 | copilot | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46417651616) |
| e4f05fe5c7373484d4fa27c8 | codex | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46842544313) |
| e657aae8c0e99175c8f27ac5 | opencode | lightning | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46222546024) |
| e9bc256a813ae49f4e34ceb1 | opencode | ultra | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46365232390) |
| ec0b5f73ec2b6981f4cc7fd9 | continue | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | unclean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46778948754) |
| eeab2ead572d7720665f75e7 | mini | lightning | performance.incremental_regression_001 | 1 | graded | — | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46224242983) |
| ef0453ac7a7a0f531bf53bd9 | cline | lightning | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46575719206) |
| ef2ab01707ebc8619313777f | codex | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46533817763) |
| ef4573074b817c2faebbade3 | opencode | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218973386) |
| efdd1164d1051f70db65ca1c | mini | lightning | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210489619) |
| f12642f83d52b09a7bffad77 | mini | lightning | root_cause.relay_request_correlation_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46555385718) |
| f210dcab0e73a6dd723df321 | mini | ultra | diagnostics.ci_failure_investigation_001 | 1 | graded | provider_response_exact | clean | — | 6/6 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46367697500) |
| f2baa6880a446655226d2fa3 | pi | lightning | performance.incremental_regression_001 | 1 | graded | provider_response_exact | clean | — | 2/2 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46626464177) |
| f4598fdfd4969c6dea49839f | pi | ultra | recovery.stale_handover_001 | 1 | ungradeable | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46411647403) |
| f6321f7d590f0b089f0faf2c | mini | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46219232971) |
| f6b3a95237a87abb4a5eba57 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218354131) |
| f709cd26fd01c150e6806db7 | mini | ultra | root_cause.relay_request_correlation_001 | 1 | graded | — | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209775703) |
| f7675f169be4f860468545b4 | claude | lightning | recovery.stale_handover_001 | 1 | graded | provider_response_exact | clean | — | 4/4 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46770460938) |
| f7697d9487f79a5b17036376 | aider | ultra | performance.incremental_regression_001 | 1 | provider_blocked | provider_response_exact | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46548996987) |
| fa1970040963f3b0e6b5ec20 | opencode | ultra | recovery.stale_handover_001 | 1 | ungradeable | — | clean | — | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218610539) |
| fb594d8ab4e30a9407899a38 | mini | ultra | security.auth_boundary_repair_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46220436354) |
| fcfdbd7fc3bedb700c52b1da | aider | ultra | feature.minimal_report_format_001 | 1 | graded | provider_response_exact | clean | — | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46539398518) |
| fd05de68e8c14525c8092222 | opencode | ultra | review.unsigned_observer_token_001 | 1 | graded | — | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46218486409) |
| ff5cf41ad34a9748b8acd04c | qwen | ultra | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46436225940) |
| ff8860a7778b53a018751f7b | qwen | lightning | review.unsigned_observer_token_001 | 1 | graded | provider_response_exact | clean | — | 3/3 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46839871551) |
