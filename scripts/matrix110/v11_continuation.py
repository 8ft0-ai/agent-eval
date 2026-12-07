"""Bounded, non-recursive v11 scored continuation.

Qualification establishes route reachability, not sustained capacity.
Only verified operational timeout failures may be quarantined; no replay or replacement.
"""
from hashlib import sha256
import json
import os
import subprocess
import time

from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts.matrix110 import v11_quarantine as quarantine
from scripts import qualify_v11_routes as qualify

REPOSITORY = "8ft0-ai/agent-eval"
QUALIFICATION_RUN = "46815397614"
QUALIFICATION_SHA256 = "65604cfc36b3b8e09c2802dd81e50fd9032d483d42c41dbd77bdae9b2d0c9a1b"
QUALIFICATION_PATH = "scripts/matrix110/v11_qualification_evidence.json"
CHUNK_SIZE = 16
WINDOW_SIZE = 64
START_LIMIT_SECONDS = 270 * 60


def hold(reason):
    raise RuntimeError("HOLD: reviewed v11 continuation " + reason)


def verify_qualification(m):
    """Check the immutable copy of the successful, independently read-back artifact."""
    path = m.ROOT / QUALIFICATION_PATH
    if not path.is_file() or path.is_symlink():
        hold("qualification evidence missing")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != QUALIFICATION_SHA256:
        hold("qualification bundle digest mismatch")
    files = json.loads(raw)
    if set(files) != {p + ext for p in m.MODELS for ext in (".json", ".jsonl")}:
        hold("qualification evidence file census mismatch")
    for profile in m.MODELS:
        result = json.loads(files[profile + ".json"])
        ledger = files[profile + ".jsonl"].encode()
        events = [json.loads(line) for line in ledger.splitlines()]
        requested = v10.STANDING_MODELS[profile]
        if (result.get("profile") != profile
                or result.get("runner_revision") != reg.RUNNER
                or result.get("run_id") != QUALIFICATION_RUN
                or result.get("requested_model") != requested
                or result.get("status") != "qualified"
                or result.get("ledger_validation") != "valid"
                or result.get("completion_validation") != "valid"
                or result.get("unapproved_model_metadata_redacted") is not False
                or result.get("telemetry_sha256") != sha256(ledger).hexdigest()
                or not 1 <= len(events) <= 3
                or result.get("statuses") != [e["status"] for e in events]):
            hold("qualification receipt invalid")
        identity = qualify.verify_route(profile, events, QUALIFICATION_RUN,
                                        events[-1]["served_model"])
        if result.get("identity_qualification") != identity:
            hold("qualification route identity mismatch")
        for event in events[:-1]:
            ordinal = event["retry_ordinal"]
            if (ordinal not in (0, 1) or type(event["backoff_ms"]) is not int
                    or not (30000, 60000)[ordinal] <= event["backoff_ms"] <= 120000):
                hold("qualification retry pacing mismatch")


def git(m, *args):
    result = subprocess.run(["git", *args], cwd=m.ROOT, capture_output=True,
                            text=True, timeout=30)
    if result.returncode:
        hold("repository evidence inspection failed")
    return result.stdout


def verify_running(m, ident, config, record):
    """Accept only an original intent/running pair at the durable queue tail."""
    relative = "results/attempts/" + ident + ".json"
    path = m.ROOT / relative
    baseline, run = record.get("dispatch_baseline"), record.get("run_id")
    intent = {"attempt_id": ident, **config, "status": "dispatch_intent",
              "dispatch_baseline": baseline}
    running = {**intent, "status": "running", "run_id": run}
    if (record != running or type(baseline) is not int or type(run) is not int
            or not 0 <= baseline < run or path.is_symlink()
            or any(p.exists() or p.is_symlink() for p in (
                m.ROOT / "results/patches" / (ident + ".patch"),
                m.ROOT / "results/telemetry" / (ident + ".jsonl")))):
        hold("invalid or partially published running receipt")
    if git(m, "rev-parse", "--is-shallow-repository").strip() != "false":
        hold("full running publication history required")
    history = git(m, "log", "--first-parent", "--full-history", "--format=%H",
                  "HEAD", "--", relative).splitlines()
    if len(history) != 2:
        hold("running publication history changed")
    first = git(m, "show", history[1] + ":" + relative)
    second = git(m, "show", history[0] + ":" + relative)
    if json.loads(first) != intent or json.loads(second) != running or path.read_text() != second:
        hold("running publication receipt changed")
    return record


def plan(m, *, max_cells=CHUNK_SIZE):
    if type(max_cells) is not int or max_cells not in (CHUNK_SIZE, WINDOW_SIZE):
        hold("unsupported execution window")
    verify_qualification(m)
    pending = reg.frozen_queue()
    evidence_paths = ("results/attempts", "results/patches", "results/telemetry")
    permitted = {f"results/{folder}/{ident}{suffix}" for ident, _ in pending
                 for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                        ("telemetry", ".jsonl"))}
    # Every difference against the original accepted baseline must be a new
    # evidence file for one of the registered v11 cells; no historical edit.
    for line in git(m, "diff", "--name-status", "--no-renames", reg.RUNNER,
                    "HEAD", "--", *evidence_paths).splitlines():
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] != "A" or fields[1] not in permitted:
            hold("historical or unregistered evidence changed")
    if git(m, "status", "--porcelain", "--untracked-files=all", "--", *evidence_paths):
        hold("working evidence is not committed")
    cursor = 0
    recovery = None
    quarantines = {}
    no_changes = []
    patch_rejections = []
    used_runs = set()
    seen = set()
    configurations = {m.V7_COMPLETED_CONFIGURATION, m.V9_REMAINING_CONFIGURATION,
                      m.V10_REMAINING_CONFIGURATION, reg.CONFIGURATION}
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
    for index, (ident, config) in enumerate(pending):
        path = m.ROOT / "results/attempts" / (ident + ".json")
        if path.exists() or path.is_symlink():
            if index != cursor:
                hold("noncontiguous v11 receipt prefix")
            record = json.loads(path.read_text())
            if record.get("status") == "running":
                recovery = verify_running(m, ident, config, record)
                # Already counted in the census; not yet a scientific terminal.
                used_runs.remove(recovery["run_id"])
                continue
            # Unresolved intents and ambiguous failures still stop here.
            _, kind = quarantine.disposition(m, ident, config, index, quarantines, CHUNK_SIZE)
            if kind == "scientific_no_change":
                no_changes.append(ident)
            if kind == "scientific_patch_rejection":
                patch_rejections.append(ident)
            cursor += 1
        elif any(p.exists() or p.is_symlink() for p in (
                m.ROOT / "results/patches" / (ident + ".patch"),
                m.ROOT / "results/telemetry" / (ident + ".jsonl"))):
            hold("orphan v11 evidence")
    if len(seen) != reg.ATTEMPTED + cursor + (recovery is not None):
        hold("first-pass census mismatch")
    # The original 16-cell invocation retains its aligned chunk boundary.
    # A 64-cell window may start in a partially completed chunk; it never
    # changes the globally aligned quarantine accounting or queue order.
    end = min(((cursor // CHUNK_SIZE) + 1) * CHUNK_SIZE if max_cells == CHUNK_SIZE
              else cursor + WINDOW_SIZE, len(pending))
    return {"cursor": cursor, "selected": pending[cursor:end], "used_runs": used_runs,
            "recovery": recovery,
            "quarantines": quarantines, "no_changes": no_changes,
            "patch_rejections": patch_rejections,
            "scientific_count": cursor - sum(len(ids) for ids in quarantines.values())}


def execute(m, args, parser):
    if (not args.v11_reviewed_batch or m.REF != reg.TAG
            or args.configuration != reg.CONFIGURATION or args.repeats != 1
            or type(args.max_cells) is not int or args.max_cells not in (CHUNK_SIZE, WINDOW_SIZE)
            or args.auto_continue
            or args.exclude_v7_completed or args.exclude_prior_105_completed
            or args.v10_continuation_approved or args.v10_third_eight_approved
            or args.v10_fourth_eight_approved or args.v10_reviewed_batch
            or args.v10_standing_batch or args.v10_recovery_seven or args.v10_batch_chunk != 0
            or tuple(m.selected(args.agents, m.AGENTS, "agents")) != m.AGENTS
            or tuple(m.selected(args.models, m.MODELS, "models")) != m.MODELS
            or tuple(m.selected(args.tasks, m.TASKS, "tasks")) != m.TASKS):
        parser.error("HOLD: v11 requires explicit full ordered grid, 16- or 64-cell bound and no legacy/recursive flags")
    if not args.dry_run and (not args.publish
            or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
            or os.environ.get("V11_REVIEWED_AUTHORISED") != "true"):
        parser.error("HOLD: v11 requires explicit first-attempt main workflow authority")
    state = plan(m, max_cells=args.max_cells)
    print(f"Verified v11 dispatch prefix {state['cursor']}/{reg.PENDING}; "
          f"scientific terminals {state['scientific_count']}; "
          f"operational quarantines {state['quarantines']}; no-change {state['no_changes']}; "
          f"patch rejections {state['patch_rejections']}; next bounded cells {len(state['selected'])}; queue {reg.QUEUE_SHA256}", flush=True)
    if args.dry_run:
        for ident, config in state["selected"]:
            print(ident, config["agent"], config["model"], config["task"],
                  config["repetition"], flush=True)
        return
    return execute_window(m, state, reg, plan, quarantine.disposition)


def execute_window(m, state, cohort, plan_fn, disposition_fn):
    """Execute the already verified bounded selection; never expand or recurse."""
    label = "v11" if cohort is reg else "v12"
    repository = m.repo()
    if repository != REPOSITORY or m.revision(repository) != cohort.RUNNER:
        hold("repository or immutable runner mismatch")
    started = time.monotonic()
    expected_cursor = state["cursor"]
    for index, (ident, config) in enumerate(state["selected"], state["cursor"]):
        if time.monotonic() - started >= START_LIMIT_SECONDS:
            print("Bounded time limit reached; next invocation reconciles the durable prefix", flush=True)
            break
        path = m.ROOT / "results/attempts" / (ident + ".json")
        recovery = state.get("recovery")
        if recovery is not None and index == state["cursor"]:
            record = verify_running(m, ident, config, recovery)
            # Independently bind the existing run; never search for, substitute
            # or redispatch a candidate. The runner/grade collectors recheck
            # candidate and task provenance before publishing the terminal.
            run = m.read_gh("api", f"repos/{repository}/actions/runs/{record['run_id']}",
                            json_result=True)
            if (run.get("id") != record["run_id"] or run.get("run_attempt") != 1
                    or run.get("head_sha") != cohort.RUNNER or run.get("event") != "workflow_dispatch"
                    or run.get("path") != ".github/workflows/" + m.WORKFLOW
                    or run.get("head_repository", {}).get("full_name") != repository):
                hold("recovered candidate workflow provenance mismatch")
            print("Recovering existing candidate run", record["run_id"], flush=True)
        else:
            if path.exists() or path.is_symlink():
                hold("new cell receipt appeared before dispatch")
            record = {"attempt_id": ident, **config, "status": "planned"}
        m.evaluate(repository, ident, record, cohort.RUNNER, path, True)
        # Evaluate publishes the original receipt before classification.
        # The quarantine budget is shared with the reconciled durable prefix.
        terminal, kind = disposition_fn(
            m, ident, config, index, state["quarantines"], CHUNK_SIZE)
        if terminal["run_id"] in state["used_runs"]:
            hold("reused candidate run ID")
        state["used_runs"].add(terminal["run_id"])
        expected_cursor = index + 1
        print("Verified " + label, kind, ident, terminal["status"], flush=True)
        # Reconcile the entire committed prefix at every original 16-cell
        # boundary before entering another chunk. Do not expand the original
        # selection or reset the clock/quarantine budget at checkpoints.
        if expected_cursor % CHUNK_SIZE == 0 and expected_cursor < state["cursor"] + len(state["selected"]):
            checkpoint = plan_fn(m)
            remaining = state["selected"][expected_cursor - state["cursor"]:]
            expected_next = remaining[:CHUNK_SIZE]
            if (checkpoint["cursor"] != expected_cursor
                    or checkpoint["used_runs"] != state["used_runs"]
                    or checkpoint["quarantines"] != state["quarantines"]
                    or checkpoint["selected"][:len(expected_next)] != expected_next):
                hold("intermediate checkpoint reconciliation mismatch")
            print("Verified " + label + " checkpoint", expected_cursor, "scientific terminals",
                  checkpoint["scientific_count"], "quarantines", checkpoint["quarantines"], flush=True)
    final = plan_fn(m)
    if (final["cursor"] != expected_cursor or final["used_runs"] != state["used_runs"]
            or final["quarantines"] != state["quarantines"]):
        hold("final checkpoint reconciliation mismatch")
    print(f"Verified durable {label} dispatch prefix {final['cursor']}/{cohort.PENDING}; "
          f"scientific terminals {final['scientific_count']}; "
          f"operational quarantines {final['quarantines']}; no-change {final['no_changes']}; "
          f"patch rejections {final['patch_rejections']}; no recursive dispatch", flush=True)
