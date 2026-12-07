"""Qualification-backed, missing-only v12 MiniMax continuation.

The v11 cohort stays latched at its original HOLD. All accepted evidence is
immutable. Reuse the existing execution loop and disposition verifiers, with
the separately pinned v12 revision and its 90s inactivity contract.
"""
from hashlib import sha256
import json
import os

from scripts.matrix110 import v12_registration as reg
from scripts.matrix110 import v11_continuation as shared
from scripts.matrix110 import v11_registration as v11
from scripts.matrix110 import v11_quarantine as quarantine
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts import qualify_v11_routes as qualify

QUALIFICATION_RUN = "47750508760"
QUALIFICATION_SHA256 = "acd767cc7292ae1d538bbc003bfe39e4158c7dee31a5a493f07bed1b2f3cee09"
QUALIFICATION_PATH = "scripts/matrix110/v12_qualification_evidence.json"
CHUNK_SIZE = shared.CHUNK_SIZE
WINDOW_SIZE = shared.WINDOW_SIZE
EVIDENCE_PATHS = ("results/attempts", "results/patches", "results/telemetry")


def hold(reason):
    raise RuntimeError("HOLD: reviewed v12 continuation " + reason)


def verify_qualification(m):
    path = m.ROOT / QUALIFICATION_PATH
    if not path.is_file() or path.is_symlink():
        hold("qualification evidence missing")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != QUALIFICATION_SHA256:
        hold("qualification bundle digest mismatch")
    files = json.loads(raw)
    labels = [f"minimax-{i:02}" for i in range(1, 13)]
    if set(files) != {label + ext for label in labels for ext in (".json", ".jsonl")}:
        hold("qualification file census mismatch")
    for label in labels:
        result = json.loads(files[label + ".json"])
        ledger = files[label + ".jsonl"].encode()
        events = [json.loads(line) for line in ledger.splitlines()]
        if (result.get("profile") != "minimax"
                or result.get("runner_revision") != reg.RUNNER
                or result.get("run_id") != QUALIFICATION_RUN
                or result.get("requested_model") != v10.STANDING_MODELS["minimax"]
                or result.get("status") != "qualified"
                or result.get("ledger_validation") != "valid"
                or result.get("completion_validation") != "valid"
                or result.get("unapproved_model_metadata_redacted") is not False
                or result.get("identity_qualification") != "provider_response_exact"
                or result.get("telemetry_sha256") != sha256(ledger).hexdigest()
                or not 1 <= len(events) <= 3
                or result.get("statuses") != [e["status"] for e in events]):
            hold("qualification receipt invalid")
        if qualify.verify_route("minimax", events, QUALIFICATION_RUN,
                                events[-1]["served_model"], reg.RUNNER) != "provider_response_exact":
            hold("qualification identity mismatch")
        for event in events[:-1]:
            ordinal = event["retry_ordinal"]
            if (ordinal not in (0, 1) or type(event["backoff_ms"]) is not int
                    or not (30000, 60000)[ordinal] <= event["backoff_ms"] <= 120000):
                hold("qualification retry pacing mismatch")


def registered_queue(m):
    previous = v11.frozen_queue()
    if (len(previous) != reg.PREFIX + reg.PENDING
            or previous[reg.PREFIX-2][0] != reg.PREVIOUS
            or previous[reg.PREFIX-1][0] != reg.HELD
            or v11.ATTEMPTED + reg.PREFIX != reg.ATTEMPTED):
        hold("frozen transition boundary mismatch")
    keys = [m.combination_key(config) for _, config in previous[reg.PREFIX:]]
    raw = (json.dumps(keys, separators=(",", ":")) + "\n").encode()
    if (len(keys) != reg.PENDING or len(set(keys)) != reg.PENDING
            or any(key[0] != "minimax" for key in keys)
            or sha256(raw).hexdigest() != reg.KEYS_SHA256):
        hold("remaining combination census mismatch")
    return [next(m.queue([agent], [model], [task], repetition,
                         reg.RUNNER, reg.CONFIGURATION))
            for model, agent, task, repetition in keys]


def disposition(m, ident, config, index, quarantines, chunk_size):
    return quarantine.disposition(m, ident, config, index, quarantines, chunk_size, cohort=reg)


def plan(m, *, max_cells=CHUNK_SIZE):
    if type(max_cells) is not int or max_cells not in (CHUNK_SIZE, WINDOW_SIZE):
        hold("unsupported execution window")
    verify_qualification(m)
    shared.git(m, "merge-base", "--is-ancestor", reg.RUNNER, "HEAD")
    pending = registered_queue(m)
    permitted = {f"results/{folder}/{ident}{suffix}" for ident, _ in pending
                 for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                        ("telemetry", ".jsonl"))}
    differences = shared.git(m, "diff", "--name-status", "--no-renames",
                             reg.BASELINE, "HEAD", "--", *EVIDENCE_PATHS)
    for line in differences.splitlines():
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] != "A" or fields[1] not in permitted:
            hold("historical or unregistered evidence changed")
    if shared.git(m, "status", "--porcelain", "--untracked-files=all", "--", *EVIDENCE_PATHS):
        hold("working evidence is not committed")
    if not differences:
        # At the actual transition, independently reproduce the full old
        # prefix verification and the exact old circuit breaker HOLD.
        reg.preflight()
    # After transition, the immutable baseline comparison above preserves
    # that entire verified prefix, while allowing only new v12 evidence.
    configurations = {m.V7_COMPLETED_CONFIGURATION, m.V9_REMAINING_CONFIGURATION,
                      m.V10_REMAINING_CONFIGURATION, v11.CONFIGURATION, reg.CONFIGURATION}
    expected = dict(pending)
    future_keys = {m.combination_key(config) for _, config in pending}
    prior_keys = set()
    seen = set()
    used_runs = set()
    for path in (m.ROOT / "results/attempts").glob("*.json"):
        record = json.loads(path.read_text())
        if record.get("configuration") not in configurations:
            continue
        if path.is_symlink() or record.get("attempt_id") != path.stem:
            hold("attempt identity mismatch")
        run_id = record.get("run_id")
        if type(run_id) is not int or run_id <= 0 or run_id in used_runs:
            hold("missing or reused candidate run ID")
        used_runs.add(run_id)
        key = m.combination_key(record)
        if key in seen:
            hold("duplicate first-pass combination")
        seen.add(key)
        if record.get("configuration") == reg.CONFIGURATION:
            config = expected.get(path.stem)
            if config is None or any(record.get(k) != v for k, v in config.items()):
                hold("unregistered v12 attempt identity")
        else:
            if key in future_keys:
                hold("previously attempted v12 combination")
            prior_keys.add(key)
    grid = {m.combination_key(config) for _, config in
            m.queue(m.AGENTS, m.MODELS, m.TASKS, 1, reg.RUNNER, reg.CONFIGURATION)}
    if len(prior_keys) != reg.ATTEMPTED or prior_keys | future_keys != grid:
        hold("historical combination census mismatch")
    cursor = 0
    recovery = None
    quarantines = {}
    no_changes = []
    patch_rejections = []
    for index, (ident, config) in enumerate(pending):
        path = m.ROOT / "results/attempts" / (ident + ".json")
        if path.exists() or path.is_symlink():
            if index != cursor:
                hold("noncontiguous v12 receipt prefix")
            record = json.loads(path.read_text())
            if record.get("status") == "running":
                recovery = shared.verify_running(m, ident, config, record)
                used_runs.remove(recovery["run_id"])
                continue
            _, kind = disposition(m, ident, config, index, quarantines, CHUNK_SIZE)
            if kind == "scientific_no_change":
                no_changes.append(ident)
            if kind == "scientific_patch_rejection":
                patch_rejections.append(ident)
            cursor += 1
        elif any(p.exists() or p.is_symlink() for p in (
                m.ROOT / "results/patches" / (ident + ".patch"),
                m.ROOT / "results/telemetry" / (ident + ".jsonl"))):
            hold("orphan v12 evidence")
    if len(seen) != reg.ATTEMPTED + cursor + (recovery is not None):
        hold("first-pass census mismatch")
    end = min(((cursor // CHUNK_SIZE) + 1) * CHUNK_SIZE if max_cells == CHUNK_SIZE
              else cursor + WINDOW_SIZE, len(pending))
    return {"cursor": cursor, "selected": pending[cursor:end], "used_runs": used_runs,
            "recovery": recovery, "quarantines": quarantines, "no_changes": no_changes,
            "patch_rejections": patch_rejections,
            "scientific_count": cursor - sum(len(ids) for ids in quarantines.values())}


def execute(m, args, parser):
    if (not args.v12_reviewed_batch or m.REF != reg.TAG
            or args.configuration != reg.CONFIGURATION or args.repeats != 1
            or type(args.max_cells) is not int or args.max_cells not in (CHUNK_SIZE, WINDOW_SIZE)
            or args.auto_continue or args.v11_reviewed_batch
            or args.exclude_v7_completed or args.exclude_prior_105_completed
            or args.v10_continuation_approved or args.v10_third_eight_approved
            or args.v10_fourth_eight_approved or args.v10_reviewed_batch
            or args.v10_standing_batch or args.v10_recovery_seven or args.v10_batch_chunk != 0
            or tuple(m.selected(args.agents, m.AGENTS, "agents")) != m.AGENTS
            or tuple(m.selected(args.models, m.MODELS, "models")) != ("minimax",)
            or tuple(m.selected(args.tasks, m.TASKS, "tasks")) != m.TASKS):
        parser.error("HOLD: v12 requires explicit ordered MiniMax grid, 16- or 64-cell bound and no legacy/recursive flags")
    if not args.dry_run and (not args.publish
            or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
            or os.environ.get("V12_REVIEWED_AUTHORISED") != "true"):
        parser.error("HOLD: v12 requires explicit first-attempt main workflow authority")
    state = plan(m, max_cells=args.max_cells)
    print(f"Verified v12 dispatch prefix {state['cursor']}/{reg.PENDING}; "
          f"scientific terminals {state['scientific_count']}; "
          f"operational quarantines {state['quarantines']}; "
          f"next bounded cells {len(state['selected'])}; keys {reg.KEYS_SHA256}", flush=True)
    if args.dry_run:
        for ident, config in state["selected"]:
            print(ident, config["agent"], config["model"], config["task"],
                  config["repetition"], flush=True)
        return
    return shared.execute_window(m, state, reg, plan, disposition)
