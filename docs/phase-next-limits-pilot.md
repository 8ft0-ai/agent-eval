# Prospective engineering pilot: limits first, verification second

Status: **offline qualification only**, under [#114](https://github.com/8ft0-ai/agent-eval/issues/114#issuecomment-7897591605). No authority to dispatch a benchmark. A live pilot needs a separately authorised exact sealed release, a verified existing free route, and A$0 additional spend with no paid fallback. Historical receipts and scores are not controls and do not change.

## Offline gate

Run from a clean public checkout, without secrets:

~~~sh
python3 -m scripts.phase_next.qualify_join
python3 -m unittest discover -s tests -p 'test_prospective*.py'
python3 -m unittest discover -s tests -p 'test_phase2b_prospective_closeout.py'
~~~

The first command joins the existing soft cutoff and drain to grading using a Unix socket pair, a disposable process group, a deterministic clock and detached **synthetic** reviewer records. It demonstrates one physical admission, refusal of new work at soft cutoff, a complete in-flight response, partial stream despite usage, forced hard-cutoff transport cleanup, rejection of late usage, exact terminal binding, a genuine grade of zero distinct from no-score, pending-grade blocking, a forged grade rejected even with its checksum recomputed, and the existing callback controls. Two invocations should return identical JSON. This is not the hosted workflow, a real provider conformance check, a credential qualification or an independent scientific GO. A future sealed launcher still needs an end-to-end offline test of its actual transport/process teardown and trusted reviewer adapter before any live authorisation.

## Stage A: one limits change

Propose four frozen, non-security engineering tasks (e.g. schema migration, interval scheduling, resumable import, snapshot consistency), with two plausible pressure cases and two ordinary controls. Two independent repetitions per task and arm: 4 × 2 × 2 = 16 attempts. One pinned harness and verified model checkpoint/route. Control and treatment both use the same prospective runner, grading, drain, tools, instructions, pacing and retries. Change only one effective limit first (per-response output is the leading candidate after the Harness Lab result; inspect the actual applied cap offline). Do not bundle wall/drain with output; test them separately if justified. Match tasks within repetition, balance arm order with a frozen seed, run fresh serial sessions, preserve all dispositions, and do not replace a run after a route deviation or failed admission.

## Stage B: verification encouragement

Only if Stage A establishes an adequate envelope, propose a separate 16-attempt matched screen at that fixed envelope. Both arms receive the same tools and access. The treatment adds a short instruction to run the existing verifier and correct once after rejection where appropriate. Use fresh comparable held-out tasks; do not expose the grader's evidence to candidates. Capture content-free invocation, result and subsequent correction; graders are blind to arm. Tool use alone is not a win.

## Seal and decision

Freeze source/tree, workflow and runner, environment/dependencies/adapter digests, requested model and served-identity evidence, pinned provider route, task/input digests, isolated grader/rubric and independent reviewer binding, prompt/tool digests and treatment delta, applied output/context/body/step/request/time guards, drain and hard deadlines, retry/pacing/concurrency, ordered unique cells/repetitions/seed, receipt schema and retention, no replacements, decision rules, maximum dispatches and A$0 authority. Abort on unresolved identity, isolation, accounting, cost or grade binding. This plan grants none of those permissions.

Primary: paired full independently verified **and** clean completion on the planned denominator; report completed, partial, zero, no-score, never-started and deviations separately. Report discordant pairs and task-level repeats, confirmed stop codes and overlaps, actual reported usage versus reservations, wall/active/backoff, physical sends, verifier use and correction. Stage A advances only with fewer confirmed binding events and at least two net paired full-and-clean gains across at least two tasks, without regression in ordinary controls, containment or grade/usage integrity. No binding observed or source/route/grade confounds dominating results means inconclusive, not a win. Stop on protection regression. Stage B advances only on verified quality, not tool use alone. Eight pairs are a directional screen, not a powered comparison, a retroactive grade change or a basis for general model routing.
