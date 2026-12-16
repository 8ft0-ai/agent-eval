#!/usr/bin/env python3
"""Fork-independent, strictly sequential GitHub Actions evaluation controller.

Run from a checkout, authenticated gh CLI and a git working tree.
Candidate runs have contents:read; controller never executes candidate patches.
"""
from __future__ import annotations
import argparse
from hashlib import sha256
from itertools import product
import json
import re
import csv
import os
from pathlib import Path
import subprocess
import tempfile
import time
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from attempt_telemetry import (parse as validate_telemetry, metrics as aggregate_telemetry,
                               hash_bytes as telemetry_digest, event as telemetry_event,
                               encode as telemetry_encode, stamp as telemetry_stamp,
                               patch_stats)

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ("opencode", "mini", "cline", "goose", "pi", "copilot", "claude", "continue", "qwen", "codex", "aider")
MODELS = ("ultra", "lightning", "bolt", "super", "minimax")
TASKS = (
    "root_cause.relay_request_correlation_001", "feature.minimal_report_format_001",
    "review.unsigned_observer_token_001", "recovery.stale_handover_001",
    "diagnostics.ci_failure_investigation_001", "refactor.backwards_compatible_api_001",
    "security.auth_boundary_repair_001", "performance.incremental_regression_001",
)
WORKFLOW = "standalone-eval.yml"
# Default stays v4 for historical replays; new runners opt in explicitly.
# Never dispatch an unverified branch, mutable ref or paid-provider route.
REF = os.environ.get("AGENT_EVAL_RUNNER_REF", "standalone-public-v4")
if REF not in {"standalone-public-v4", "standalone-public-v5", "standalone-public-v6", "standalone-public-v7", "standalone-public-v8", "standalone-public-v9", "standalone-public-v10", "standalone-public-v11", "standalone-public-v12", "standalone-deepseek-v1"}:
    raise ValueError("unsupported immutable benchmark runner ref")
PROTOCOL = "public_visible_v1"
TERMINAL = {"graded", "ungradeable", "execution_failed", "model_identity_unverified", "provider_blocked", "setup_blocked", "telemetry_invalid"}


def command(*args, cwd=None, json_result=False, timeout=60):
    proc = subprocess.run(args, cwd=cwd or ROOT, capture_output=True, text=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError("Command failed: " + str(args[:4]) + f" ({proc.returncode})")
    return json.loads(proc.stdout) if json_result else proc.stdout.strip()


def gh(*args, json_result=False):
    return command("gh", *args, json_result=json_result)


def repo():
    return gh("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner")


def revision(repository):
    return gh("api", f"repos/{repository}/commits/{REF}", "--jq", ".sha")


def selected(csv: str, allowed: tuple[str, ...], kind: str) -> list[str]:
    values = [x.strip() for x in csv.split(",")]
    if not values or any(x not in allowed for x in values) or len(set(values)) != len(values):
        raise ValueError("Invalid " + kind)
    return values


def queue(agents, models, tasks, repeats, sha, configuration="default"):
    for model, agent, task, repeat in product(models, agents, tasks, range(1, repeats + 1)):
        config = {"protocol": PROTOCOL, "runner_revision": sha, "configuration": configuration, "model": model,
                  "agent": agent, "task": task, "repetition": repeat}
        ident = sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:24]
        yield ident, config



# Freeze the original 77 first-pass combinations. Their historical outcomes
# remain immutable; v9 evaluates only the remaining 363 distinct grid slots.
V7_COMPLETED_MANIFEST = ROOT / "scripts/matrix110/v7_completed_77.json"
V7_COMPLETED_REVISION = "34553b200c0172cf5e35de844558d296967a635a"
V7_COMPLETED_CONFIGURATION = "full-440-v7-route-qualified-20261130"
V9_REMAINING_CONFIGURATION = "full-440-v9-remaining-20261201"
V9_COMPLETED_REVISION = "fcfe616f129650984fff1a6abaee3569476a039b"
V9_COMPLETED_BASELINE = "bfe8a83314ff261e372cf5ab54cd612bdaa4a56e"
V10_REMAINING_CONFIGURATION = "full-440-v10-remaining-20261201"
V10_RUNNER_REVISION = "2370b8e0646922ee34a0f2fb0a41fcf646c4c29e"
V10_FIRST_STAGE_CELLS = 8
V10_FIRST_EIGHT_ACCEPTED_BASELINE = "6c8a13a53624b93cb839d48596fb76d2bfbda35c"
V10_SECOND_EIGHT_ACCEPTED_BASELINE = "2a17886a6bfe4693e77bdc0edf4faa0f79ea7cd6"
V10_THIRD_EIGHT_ACCEPTED_BASELINE = "8dd51c609cd3f73cc7b3dabe15d1dcaea191a680"
# Original manifest bytes remain frozen even during credential-free dry-run.
# This separately reviewed release unlocks ONLY the identical manifest digest;
# actual inference still needs owner-initiated manual workflow_dispatch.
V10_REVIEWED_BATCH_FROZEN_SHA256 = "5c0dbc4d8fc08755047b31905901546c5a69ec696f7340b7e363235530358159"
V10_REVIEWED_BATCH_APPROVED_SHA256 = "5c0dbc4d8fc08755047b31905901546c5a69ec696f7340b7e363235530358159"
# Separate source-release candidate after reviewed controls-only PR #55.
# This enables only the frozen seven-cell recovery path; manual workflow
# authorise_recovery=false remains an independent default-off dispatch gate.
V10_RECOVERY_SEVEN_RELEASED = True
# Controls-only change. A separate independently reviewed owner release
# must flip this lock; merging these controls cannot dispatch candidate inference.
V10_FOURTH_EIGHT_RELEASED = False
# Separate third-eight source release, after merged controls-only PR #48.
# Owner-authorised continuation is bounded to original v10 cells 17-24.
# Actual candidate execution still requires a distinct manual workflow_dispatch;
# merge/push runs credential-free preflight only, never scored NVIDIA inference.
V10_THIRD_EIGHT_RELEASED = True
# Separate owner-authorised release is required AFTER this control PR is reviewed.
# A direct master workflow_dispatch cannot activate broader inference on its own.
# This reviewed release candidate may be merged only by separate owner decision.
# Until merge, main retains False; a merge never dispatches inference.
# After merge, only the explicitly frozen next eight are eligible via manual dispatch.
V10_CONTINUATION_RELEASED = True
# A continuation HOLD remains in force across independently started jobs.
# Recovery requires a separate reviewed decision; a terminal receipt is not
# permission to advance the deterministic queue.
V10_UNRESOLVED_HOLD_STATES = frozenset({
    "setup_blocked", "provider_blocked", "model_identity_unverified",
    "execution_failed", "telemetry_invalid",
})


def combination_key(record):
    return (record["model"], record["agent"], record["task"], record["repetition"])


def verified_v7_completed_keys():
    """Fail closed unless all 77 immutable v7 receipts match the frozen manifest."""
    manifest = json.loads(V7_COMPLETED_MANIFEST.read_text())
    if (manifest.get("schema_version") != "v7_completed_77_v1"
            or manifest.get("runner_revision") != V7_COMPLETED_REVISION
            or manifest.get("configuration") != V7_COMPLETED_CONFIGURATION
            or manifest.get("protocol") != PROTOCOL):
        raise RuntimeError("Frozen v7 completion manifest identity mismatch")
    items = manifest.get("completed")
    if not isinstance(items, list) or len(items) != 77:
        raise RuntimeError("Frozen v7 completion count mismatch")
    keys = set()
    statuses = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {
                "attempt_id", "model", "agent", "task", "repetition", "status"}:
            raise RuntimeError("Invalid v7 completion manifest entry")
        if (item["model"] not in MODELS or item["agent"] not in AGENTS
                or item["task"] not in TASKS or type(item["repetition"]) is not int
                or item["repetition"] != 1 or item["status"] not in TERMINAL):
            raise RuntimeError("Invalid v7 completed combination")
        key = combination_key(item)
        if key in keys:
            raise RuntimeError("Duplicate v7 completed combination")
        keys.add(key)
        ident, expected = next(queue(
            [item["agent"]], [item["model"]], [item["task"]], 1,
            V7_COMPLETED_REVISION, V7_COMPLETED_CONFIGURATION))
        if ident != item["attempt_id"]:
            raise RuntimeError("v7 manifest attempt ID mismatch")
        receipt = ROOT / "results/attempts" / (ident + ".json")
        if not receipt.is_file():
            raise RuntimeError("Frozen v7 receipt missing")
        current = json.loads(receipt.read_text())
        if (current.get("attempt_id") != ident
                or current.get("status") != item["status"]
                or any(current.get(k) != v for k, v in expected.items())):
            raise RuntimeError("Frozen v7 receipt changed")
        statuses[item["status"]] = statuses.get(item["status"], 0) + 1
    if statuses != {"graded": 73, "ungradeable": 3, "provider_blocked": 1}:
        raise RuntimeError("Frozen v7 outcomes changed")
    if {key[0] for key in keys} != set(MODELS):
        raise RuntimeError("Historical route census incomplete")
    return keys


def verified_prior_105_completed_keys():
    """Verify original 77 v7 and 28 v9 first-pass results without reclassifying."""
    keys = verified_v7_completed_keys()
    records = [json.loads(path.read_text()) for path in
               (ROOT / "results/attempts").glob("*.json")]
    cohort = [r for r in records
              if r.get("configuration") == V9_REMAINING_CONFIGURATION]
    if len(cohort) != 28:
        raise RuntimeError("Frozen v9 completion count mismatch")
    statuses = {}
    historical_ids = [
        item["attempt_id"] for item in
        json.loads(V7_COMPLETED_MANIFEST.read_text())["completed"]
    ]
    for record in cohort:
        if (record.get("model") not in MODELS
                or record.get("agent") not in AGENTS
                or record.get("task") not in TASKS
                or type(record.get("repetition")) is not int
                or record["repetition"] != 1
                or record.get("status") not in TERMINAL):
            raise RuntimeError("Invalid frozen v9 first-pass result")
        ident, expected = next(queue(
            [record["agent"]], [record["model"]], [record["task"]],
            1, V9_COMPLETED_REVISION, V9_REMAINING_CONFIGURATION))
        if (record.get("attempt_id") != ident
                or any(record.get(k) != v for k, v in expected.items())):
            raise RuntimeError("Frozen v9 receipt identity mismatch")
        key = combination_key(record)
        if key in keys:
            raise RuntimeError("Duplicate historical first-pass cell")
        keys.add(key)
        historical_ids.append(ident)
        status = record["status"]
        statuses[status] = statuses.get(status, 0) + 1
    if statuses != {"graded": 22, "ungradeable": 4, "provider_blocked": 2}:
        raise RuntimeError("Frozen v9 status census changed")
    if len(keys) != 105:
        raise RuntimeError("Original 105 first-pass combinations do not reconcile")
    # Verify all 105 committed historical receipts, source patches and telemetry
    # against the accepted baseline. New v10 receipts do not enter this comparison.
    if subprocess.run(["git", "merge-base", "--is-ancestor",
                       V9_COMPLETED_BASELINE, "HEAD"], cwd=ROOT,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                      timeout=20).returncode:
        raise RuntimeError("Original 105-result baseline not an ancestor")
    paths = []
    for ident in historical_ids:
        paths.extend((f"results/attempts/{ident}.json",
                      f"results/patches/{ident}.patch",
                      f"results/telemetry/{ident}.jsonl"))
    if subprocess.run(["git", "diff", "--quiet",
                       V9_COMPLETED_BASELINE, "HEAD", "--", *paths],
                      cwd=ROOT, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=20).returncode:
        raise RuntimeError("Original 105 committed evidence paths changed")
    return keys

def v10_first_stage_keys(excluded):
    """Freeze the *first* eight unattempted v10 grid slots, not any next eight."""
    first = []
    for _, config in queue(AGENTS, MODELS, TASKS, 1,
                           V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION):
        key = combination_key(config)
        if key not in excluded:
            first.append(key)
            if len(first) == V10_FIRST_STAGE_CELLS:
                break
    if len(first) != V10_FIRST_STAGE_CELLS or len(set(first)) != len(first):
        raise RuntimeError("Frozen v10 first-eight cohort cannot be established")
    return frozenset(first)



# Explicit second-stage cohort frozen independently of any newly persisted receipts.
# A later stage must have a separately reviewed source-level authorisation.
V10_NEXT_EIGHT_COHORT = (
    ("lightning", "cline", TASKS[6], 1),
    ("lightning", "cline", TASKS[7], 1),
    *(("lightning", "goose", task, 1) for task in TASKS[:6]),
)


def v10_next_eight_stage_keys(excluded, first=None):
    """Return exactly the next eight original v10 first-pass keys, never a shifting window."""
    first = v10_first_stage_keys(excluded) if first is None else first
    eligible = []
    for _, config in queue(AGENTS, MODELS, TASKS, 1,
                           V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION):
        key = combination_key(config)
        if key not in excluded:
            eligible.append(key)
            if len(eligible) == 2 * V10_FIRST_STAGE_CELLS:
                break
    if (len(eligible) != 2 * V10_FIRST_STAGE_CELLS
            or frozenset(eligible[:V10_FIRST_STAGE_CELLS]) != first
            or tuple(eligible[V10_FIRST_STAGE_CELLS:]) != V10_NEXT_EIGHT_COHORT):
        raise RuntimeError("Frozen v10 next-eight Lightning cohort cannot be established")
    return frozenset(eligible[V10_FIRST_STAGE_CELLS:])


V10_THIRD_EIGHT_COHORT = (
    ("lightning", "goose", TASKS[6], 1),
    ("lightning", "goose", TASKS[7], 1),
    *(("lightning", "pi", task, 1) for task in TASKS[:6]),
)


def v10_third_eight_stage_keys(excluded, first=None, second=None):
    """Freeze v10 positions 17-24 against the *original* 105-cell exclusion."""
    first = v10_first_stage_keys(excluded) if first is None else first
    second = v10_next_eight_stage_keys(excluded, first) if second is None else second
    eligible = []
    for _, config in queue(AGENTS, MODELS, TASKS, 1,
                           V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION):
        key = combination_key(config)
        if key not in excluded:
            eligible.append(key)
            if len(eligible) == 3 * V10_FIRST_STAGE_CELLS:
                break
    if (len(eligible) != 3 * V10_FIRST_STAGE_CELLS
            or frozenset(eligible[:8]) != first
            or frozenset(eligible[8:16]) != second
            or tuple(eligible[16:24]) != V10_THIRD_EIGHT_COHORT):
        raise RuntimeError("Frozen v10 third-eight Lightning cohort cannot be established")
    return frozenset(eligible[16:24])


V10_FOURTH_EIGHT_COHORT = (
    ("lightning", "pi", TASKS[6], 1),
    ("lightning", "pi", TASKS[7], 1),
    *(("lightning", "copilot", task, 1) for task in TASKS[:6]),
)


def v10_fourth_eight_stage_keys(excluded, first=None, second=None, third=None):
    """Freeze v10 positions 25-32 from the original, immutable 105 exclusions."""
    first = v10_first_stage_keys(excluded) if first is None else first
    second = v10_next_eight_stage_keys(excluded, first) if second is None else second
    third = v10_third_eight_stage_keys(excluded, first, second) if third is None else third
    eligible = []
    for _, config in queue(AGENTS, MODELS, TASKS, 1,
                           V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION):
        key = combination_key(config)
        if key not in excluded:
            eligible.append(key)
            if len(eligible) == 4 * V10_FIRST_STAGE_CELLS:
                break
    if (len(eligible) != 4 * V10_FIRST_STAGE_CELLS
            or frozenset(eligible[:8]) != first
            or frozenset(eligible[8:16]) != second
            or frozenset(eligible[16:24]) != third
            or tuple(eligible[24:32]) != V10_FOURTH_EIGHT_COHORT):
        raise RuntimeError("Frozen v10 fourth-eight Lightning cohort cannot be established")
    return frozenset(eligible[24:32])


def verified_v10_first_eight_acceptance(excluded, *, allow_third=False,
                                        allow_fourth=False,
                                        permitted_later_keys=frozenset()):
    """Fail closed on any changed initial v10 evidence before wider continuation."""
    first = v10_first_stage_keys(excluded)
    next_eight = v10_next_eight_stage_keys(excluded, first)
    third_eight = (v10_third_eight_stage_keys(excluded, first, next_eight)
                   if allow_third or allow_fourth else frozenset())
    fourth_eight = (v10_fourth_eight_stage_keys(
        excluded, first, next_eight, third_eight) if allow_fourth else frozenset())
    records = [json.loads(path.read_text()) for path in
               (ROOT / "results/attempts").glob("*.json")]
    cohort = [r for r in records
              if r.get("configuration") == V10_REMAINING_CONFIGURATION]
    if len(cohort) < V10_FIRST_STAGE_CELLS:
        raise RuntimeError("Accepted v10 first-eight receipts missing")
    observed = set()
    accepted_ids = []
    for record in cohort:
        if (record.get("model") not in MODELS
                or record.get("agent") not in AGENTS
                or record.get("task") not in TASKS
                or type(record.get("repetition")) is not int
                or record["repetition"] != 1):
            raise RuntimeError("Invalid v10 continuation receipt")
        ident, expected = next(queue(
            [record["agent"]], [record["model"]], [record["task"]], 1,
            V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION))
        key = combination_key(record)
        if (record.get("attempt_id") != ident
                or any(record.get(k) != v for k, v in expected.items())
                or key in excluded or key in observed):
            raise RuntimeError("v10 continuation receipt identity or uniqueness mismatch")
        observed.add(key)
        if key not in first:
            if (key not in next_eight and key not in third_eight
                    and key not in fourth_eight and key not in permitted_later_keys):
                stage = ("fourth-eight" if allow_fourth else
                         "third-eight" if allow_third else "next-eight")
                raise RuntimeError("HOLD: v10 receipt outside authorised " + stage + " cohort")
            # Scan every persisted post-first-eight receipt *before* any
            # candidate dispatch, including when this is a new workflow run.
            # Also reject graded interim receipts containing transport failures:
            # evaluate() saves its grade before the caller publishes HOLD.
            if (record.get("status") in V10_UNRESOLVED_HOLD_STATES
                    or provider_hold_reason(record) is not None):
                raise RuntimeError(
                    "HOLD: unresolved prior v10 continuation outcome; "
                    "separate recovery authorisation required"
                )
            continue
        grade = record.get("grade")
        patch_digest = record.get("patch_sha256")
        if (record.get("status") != "graded"
                or record.get("clean_exit") is not True
                or record.get("agent_exit") != 0
                or record.get("model_identity_qualification") != "provider_response_exact"
                or record.get("reported_models") != [record.get("requested_model")]
                or record.get("model") != "lightning"
                or record.get("failure_categories")
                or not isinstance(record.get("run_id"), int)
                or record["run_id"] <= 0
                or not isinstance(record.get("requests"), int)
                or record["requests"] < 1
                or record.get("provider_statuses") != [200] * record["requests"]
                or not isinstance(grade, dict)
                or grade.get("score_percent") != 100
                or type(grade.get("visible_total")) is not int
                or grade["visible_total"] < 1
                or grade.get("visible_passed") != grade["visible_total"]
                or not isinstance(record.get("grade_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["grade_sha256"])
                or not isinstance(record.get("telemetry_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["telemetry_sha256"])):
            raise RuntimeError("Accepted v10 first-eight outcome or provenance mismatch")
        verified_public_grade(grade, record["task"], patch_digest)
        patch_path = ROOT / "results/patches" / (ident + ".patch")
        telemetry_path = ROOT / "results/telemetry" / (ident + ".jsonl")
        if (not patch_path.is_file() or not telemetry_path.is_file()
                or sha256(patch_path.read_bytes()).hexdigest() != patch_digest
                or sha256(telemetry_path.read_bytes()).hexdigest() != record["telemetry_sha256"]):
            raise RuntimeError("Accepted v10 first-eight source or telemetry digest mismatch")
        accepted_ids.append(ident)
    if observed.intersection(first) != first or len(accepted_ids) != V10_FIRST_STAGE_CELLS:
        raise RuntimeError("Accepted v10 first-eight set incomplete")
    if subprocess.run(["git", "merge-base", "--is-ancestor",
                       V10_FIRST_EIGHT_ACCEPTED_BASELINE, "HEAD"], cwd=ROOT,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                      timeout=20).returncode:
        raise RuntimeError("Accepted v10 113-result baseline not an ancestor")
    paths = []
    for ident in accepted_ids:
        paths.extend((f"results/attempts/{ident}.json",
                      f"results/patches/{ident}.patch",
                      f"results/telemetry/{ident}.jsonl"))
    if subprocess.run(["git", "diff", "--quiet",
                       V10_FIRST_EIGHT_ACCEPTED_BASELINE, "HEAD", "--", *paths],
                      cwd=ROOT, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=20).returncode:
        raise RuntimeError("Accepted v10 first-eight evidence paths changed")
    return first


def verified_v10_second_eight_acceptance(excluded, first):
    """Validate all eight second-stage results against the accepted 121-cell baseline.

    The Goose refactor grade is 75% (3/4), a genuine scored shortfall,
    not an inference transport failure. Do not upgrade, rerun or discard it.
    """
    second = v10_next_eight_stage_keys(excluded, first)
    seen = set()
    accepted_ids = []
    request_count = passed = visible = 0
    for path in (ROOT / "results/attempts").glob("*.json"):
        record = json.loads(path.read_text())
        if record.get("configuration") != V10_REMAINING_CONFIGURATION:
            continue
        key = combination_key(record)
        if key not in second:
            continue
        ident, expected = next(queue(
            [record["agent"]], [record["model"]], [record["task"]], 1,
            V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION))
        grade = record.get("grade")
        patch_digest = record.get("patch_sha256")
        expected_score = (75 if key == ("lightning", "goose", TASKS[5], 1)
                          else 100)
        if (key in seen or key in excluded or key in first
                or record.get("attempt_id") != ident
                or any(record.get(k) != v for k, v in expected.items())
                or record.get("status") != "graded"
                or record.get("agent_exit") != 0
                or record.get("clean_exit") is not True
                or record.get("model_identity_qualification") != "provider_response_exact"
                or record.get("reported_models") != [record.get("requested_model")]
                or record.get("model") != "lightning"
                or record.get("failure_categories")
                or type(record.get("run_id")) is not int
                or record["run_id"] <= 0
                or type(record.get("requests")) is not int
                or record["requests"] < 1
                or record.get("provider_statuses") != [200] * record["requests"]
                or not isinstance(grade, dict)
                or grade.get("score_percent") != expected_score
                or type(grade.get("visible_total")) is not int
                or grade["visible_total"] < 1
                or type(grade.get("visible_passed")) is not int
                or not 0 <= grade["visible_passed"] <= grade["visible_total"]
                or not isinstance(patch_digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", patch_digest)
                or not isinstance(record.get("grade_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["grade_sha256"])
                or not isinstance(record.get("telemetry_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["telemetry_sha256"])):
            raise RuntimeError("Accepted v10 second-eight outcome or provenance mismatch")
        verified_public_grade(grade, record["task"], patch_digest)
        patch_path = ROOT / "results/patches" / (ident + ".patch")
        telemetry_path = ROOT / "results/telemetry" / (ident + ".jsonl")
        if (not patch_path.is_file() or not telemetry_path.is_file()
                or sha256(patch_path.read_bytes()).hexdigest() != patch_digest
                or sha256(telemetry_path.read_bytes()).hexdigest()
                   != record["telemetry_sha256"]):
            raise RuntimeError("Accepted v10 second-eight source or telemetry digest mismatch")
        seen.add(key)
        accepted_ids.append(ident)
        request_count += record["requests"]
        passed += grade["visible_passed"]
        visible += grade["visible_total"]
    if (seen != second or len(accepted_ids) != 8
            or request_count != 185 or (passed, visible) != (31, 32)):
        raise RuntimeError("Accepted v10 second-eight census does not reconcile")
    if subprocess.run(["git", "merge-base", "--is-ancestor",
                       V10_SECOND_EIGHT_ACCEPTED_BASELINE, "HEAD"], cwd=ROOT,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                      timeout=20).returncode:
        raise RuntimeError("Accepted v10 121-result baseline not an ancestor")
    paths = []
    for ident in accepted_ids:
        paths.extend((f"results/attempts/{ident}.json",
                      f"results/patches/{ident}.patch",
                      f"results/telemetry/{ident}.jsonl"))
    if subprocess.run(["git", "diff", "--quiet",
                       V10_SECOND_EIGHT_ACCEPTED_BASELINE, "HEAD", "--", *paths],
                      cwd=ROOT, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=20).returncode:
        raise RuntimeError("Accepted v10 second-eight evidence paths changed")
    return second


def verified_v10_third_eight_acceptance(excluded, first, second):
    """Fail closed unless all third-eight terminal evidence matches the 129 baseline."""
    third = v10_third_eight_stage_keys(excluded, first, second)
    seen = set()
    accepted_ids = []
    requests = passed = visible = 0
    for path in (ROOT / "results/attempts").glob("*.json"):
        record = json.loads(path.read_text())
        if record.get("configuration") != V10_REMAINING_CONFIGURATION:
            continue
        key = combination_key(record)
        if key not in third:
            continue
        ident, expected = next(queue(
            [record["agent"]], [record["model"]], [record["task"]], 1,
            V10_RUNNER_REVISION, V10_REMAINING_CONFIGURATION))
        grade = record.get("grade")
        patch_digest = record.get("patch_sha256")
        if (key in seen or key in excluded or key in first or key in second
                or record.get("attempt_id") != ident
                or any(record.get(k) != v for k, v in expected.items())
                or record.get("status") != "graded"
                or record.get("agent_exit") != 0
                or record.get("clean_exit") is not True
                or record.get("model_identity_qualification") != "provider_response_exact"
                or record.get("reported_models") != [record.get("requested_model")]
                or record.get("model") != "lightning"
                or record.get("failure_categories")
                or type(record.get("run_id")) is not int
                or record["run_id"] <= 0
                or type(record.get("requests")) is not int
                or record["requests"] < 1
                or record.get("provider_statuses") != [200] * record["requests"]
                or not isinstance(grade, dict)
                or grade.get("score_percent") != 100
                or type(grade.get("visible_total")) is not int
                or grade["visible_total"] < 1
                or grade.get("visible_passed") != grade["visible_total"]
                or not isinstance(patch_digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", patch_digest)
                or not isinstance(record.get("grade_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["grade_sha256"])
                or not isinstance(record.get("telemetry_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["telemetry_sha256"])):
            raise RuntimeError("Accepted v10 third-eight outcome or provenance mismatch")
        verified_public_grade(grade, record["task"], patch_digest)
        patch_path = ROOT / "results/patches" / (ident + ".patch")
        telemetry_path = ROOT / "results/telemetry" / (ident + ".jsonl")
        if (not patch_path.is_file() or not telemetry_path.is_file()
                or sha256(patch_path.read_bytes()).hexdigest() != patch_digest
                or sha256(telemetry_path.read_bytes()).hexdigest()
                   != record["telemetry_sha256"]):
            raise RuntimeError("Accepted v10 third-eight source or telemetry digest mismatch")
        seen.add(key)
        accepted_ids.append(ident)
        requests += record["requests"]
        passed += grade["visible_passed"]
        visible += grade["visible_total"]
    if (seen != third or len(accepted_ids) != 8 or requests != 161
            or (passed, visible) != (32, 32)):
        raise RuntimeError("Accepted v10 third-eight census does not reconcile")
    if subprocess.run(["git", "merge-base", "--is-ancestor",
                       V10_THIRD_EIGHT_ACCEPTED_BASELINE, "HEAD"], cwd=ROOT,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                      timeout=20).returncode:
        raise RuntimeError("Accepted v10 129-result baseline not an ancestor")
    paths = []
    for ident in accepted_ids:
        paths.extend((f"results/attempts/{ident}.json",
                      f"results/patches/{ident}.patch",
                      f"results/telemetry/{ident}.jsonl"))
    if subprocess.run(["git", "diff", "--quiet",
                       V10_THIRD_EIGHT_ACCEPTED_BASELINE, "HEAD", "--", *paths],
                      cwd=ROOT, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=20).returncode:
        raise RuntimeError("Accepted v10 third-eight evidence paths changed")
    return third


def runs(repository):
    return gh("run", "list", "-R", repository, "--workflow", WORKFLOW, "--limit", "100",
              "--json", "databaseId,event,headSha,status,conclusion", json_result=True)


def reconcile(repository, baseline, sha):
    eligible = [x["databaseId"] for x in runs(repository)
                if x["databaseId"] > baseline and x["event"] == "workflow_dispatch" and x["headSha"] == sha]
    if len(eligible) > 1:
        raise RuntimeError("Multiple matching dispatches; manual reconciliation required")
    return eligible[0] if eligible else None


def metrics_for_report(record):
    """Derive newer summaries from verified historical JSONL without changing receipts."""
    old = record.get("telemetry_metrics")
    if not isinstance(old, dict) or "known_input_tokens" in old:
        return old
    path = ROOT / "results/telemetry" / (record["attempt_id"] + ".jsonl")
    raw = path.read_bytes()
    events = validate_telemetry(raw, {
        "hash": record["telemetry_sha256"],
        "events": record["telemetry_event_count"],
        "llm_attempts": record["requests"],
        "run_id": str(record["run_id"]),
        "source_revision": record["runner_revision"],
        "provider": "NVIDIA",
        "requested_model": record["requested_model"],
    })
    # Only the derived report is updated; the original immutable receipt stays intact.
    return {**old, **aggregate_telemetry(events)}


def execution_metadata(receipt):
    """Accept only bounded, content-free agent-exit and termination evidence."""
    code = receipt.get("agent_exit")
    reason = receipt.get("termination_reason")
    if code is not None and (type(code) is not int or not -128 <= code <= 255):
        raise RuntimeError("Invalid runner exit code")
    allowed = {"agent_timeout": 124, "request_budget_exhausted": 125}
    # The explicit relay HOLD termination exists only in the accepted v11
    # source. Do not reinterpret historical exit codes or older receipts.
    if receipt.get("source_revision", receipt.get("runner_revision")) in {
            "20525640c5379226e89f4e39feb2ce91114692c6",
            "92a6ca69fb5bed578ee291894c3a722a49a63c13"}:
        allowed["provider_transient_exhausted"] = 126
    if (REF == "standalone-deepseek-v1" and receipt.get("agent") == "deepseek"
            and receipt.get("source_revision") == os.environ.get("DEEPSEEK_RUNNER_SHA")):
        allowed["provider_transient_exhausted"] = 126
    if reason is not None and (type(reason) is not str or reason not in allowed):
        raise RuntimeError("Invalid runner termination reason")
    if reason is not None and (code != allowed[reason] or receipt.get("clean_exit") is not False):
        raise RuntimeError("Inconsistent runner termination metadata")
    return {"agent_exit": code, "termination_reason": reason}


# Narrowly scoped observed API route alias; NOT independent checkpoint identity.
# Never strip prefixes, compare suffixes or modify raw requested/served identifiers.
SUPER_REQUESTED = "nvidia/nemotron-3.5-super-vl-120b-a12b"
SUPER_SERVED_ALIAS = "private/nvidia/nemotron-3.5-super-120b-a12b"
IDENTITY_POLICY = "provider_route_alias_v1"


def identity_qualification(ref, model, receipt):
    """Classify model route evidence without asserting unverified checkpoints."""
    requested = receipt.get("requested_model")
    served = receipt.get("reported_models")
    if not isinstance(requested, str) or not requested or not isinstance(served, list):
        return "model_identity_unverified"
    if any(type(item) is not str or not item or len(item) > 128 for item in served):
        return "model_identity_unverified"
    if served == [requested]:
        return "provider_response_exact"
    if (ref in {"standalone-public-v7", "standalone-public-v8", "standalone-public-v9", "standalone-public-v10", "standalone-public-v11", "standalone-deepseek-v1"}
            and receipt.get("model_identity_policy") == IDENTITY_POLICY
            and model == "super"
            and requested == SUPER_REQUESTED
            and served == [SUPER_SERVED_ALIAS]):
        return "provider_route_alias_checkpoint_unverified"
    return "model_identity_unverified"


# The frozen public grader intentionally omits a source-patch digest for
# rejected candidates: it has not certified that patch as gradeable. Its
# supported rejection codes are fixed by scripts/grading/grade_inside.py in
# the immutable runner. Reject unknown/malformed receipts rather than
# turning them into grades or silently dropping their evidence.
PUBLIC_GRADER_REJECTION_REASONS = frozenset({
    "invalid_patch_size_or_encoding", "invalid_utf8",
    "invalid_patch_header", "invalid_patch_paths",
    "non_source_patch", "unsafe_patch_operation",
    "mismatched_patch_file", "missing_source_tree", "symlink_in_fixture",
    "patch_does_not_apply", "patch_apply_failure",
    "test_report_missing", "test_integrity_failure", "grader_execution_error",
})


def verified_public_grade(grade, task, patch_sha256):
    """Validate both successful and intentionally ungradeable grader receipts."""
    if (not isinstance(grade, dict) or grade.get("protocol") != PROTOCOL
            or grade.get("task") != task):
        raise RuntimeError("Grading receipt provenance mismatch")
    status = grade.get("status")
    if status == "graded":
        if (not isinstance(patch_sha256, str)
                or not re.fullmatch(r"[0-9a-f]{64}", patch_sha256)
                or grade.get("source_patch_sha256") != patch_sha256):
            raise RuntimeError("Grading receipt provenance mismatch")
    elif status == "ungradeable":
        reason = grade.get("reason")
        if (not isinstance(reason, str)
                or reason not in PUBLIC_GRADER_REJECTION_REASONS
                or any(k in grade for k in (
                    "visible_passed", "visible_total", "score_percent", "test_outcomes"))
                or ("source_patch_sha256" in grade
                    and (not isinstance(patch_sha256, str)
                         or not re.fullmatch(r"[0-9a-f]{64}", patch_sha256)
                         or grade["source_patch_sha256"] != patch_sha256))):
            raise RuntimeError("Invalid ungradeable grading receipt")
    else:
        raise RuntimeError("Invalid grading status")
    return status


def render_reports():
    folder = ROOT / "results/attempts"
    records = []
    for path in sorted(folder.glob("*.json")):
        item = json.loads(path.read_text())
        if item.get("protocol") == PROTOCOL:
            item["telemetry_metrics"] = metrics_for_report(item)
            records.append(item)
    report = ROOT / "reports"
    report.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Standalone public-visible benchmark",
        "",
        "Protocol: " + PROTOCOL + " — visible-test pass percentage, **not** historical private /90.",
        "Unattempted and ungradeable cells have no numerical score.",
        "Across-revision totals are inventory ONLY, never a comparable leaderboard.",
        "",
        "## Separated frozen runner cohorts (do not pool results)",
        "",
        "| Runner revision | Configuration | Graded | Terminal | Attempts |",
        "|---|---|---:|---:|---:|",
    ]
    cohort_id = lambda r: (str(r.get("runner_revision") or "historical"),
                           str(r.get("configuration") or "legacy"))
    cohorts = sorted({cohort_id(r) for r in records})
    for sha, config in cohorts:
        group = [r for r in records if cohort_id(r) == (sha, config)]
        lines.append(f"| `{sha}` | `{config}` | "
                     f"{sum(r.get('status') == 'graded' for r in group)} | "
                     f"{sum(r.get('status') in TERMINAL for r in group)} | {len(group)} |")
    lines.extend([
        "",
        "## Agent × model: pooled inventory only (8 first-pass tasks)",
        "",
        "| Agent | " + " | ".join(MODELS) + " |",
        "|---|" + "|".join("---:" for _ in MODELS) + "|",
    ])
    for agent in AGENTS + (("deepseek",) if any(r.get("agent") == "deepseek" for r in records) else ()):
        values = []
        for model in MODELS:
            group = [r for r in records if r.get("agent") == agent and r.get("model") == model]
            values.append(f"{sum(r.get('status') == 'graded' for r in group)}/{sum(r.get('status') in TERMINAL for r in group)}/{len(group)}")
        lines.append("| " + agent + " | " + " | ".join(values) + " |")
    instrumented = [r for r in records if isinstance(r.get("telemetry_metrics"), dict)]
    lines.extend(["", "## LLM telemetry (instrumented attempts only)", "",
                  f"Instrumented: {len(instrumented)}; historical/unavailable: {len(records) - len(instrumented)}.",
                  "Strict token totals remain unavailable if *any* upstream attempt lacks usage.", 
                  "Known subtotals include only provider-reported usage; they are not full billed totals or estimates.", "",
                  "| ID | Provider attempts | Retries | Error rate | p50 ms | p95 ms | Strict input | Strict output | Known input | Known output | Successful response usage |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for r in instrumented:
        m = r["telemetry_metrics"]
        show = lambda v: "—" if v is None else str(v)
        lines.append("| " + " | ".join((r["attempt_id"], show(m["requests"]),
            show(m["retry_attempts"]), show(m["error_rate"]),
            show(m["p50_latency_ms"]), show(m["p95_latency_ms"]),
            show(m["reported_input_tokens"]), show(m["reported_output_tokens"]),
            show(m.get("known_input_tokens")), show(m.get("known_output_tokens")),
            show(m.get("successful_response_token_coverage")))) + " |")
    successful = [r for r in instrumented if r.get("status") == "graded"]
    for label, key in (("Input", "reported_input_tokens"), ("Output", "reported_output_tokens")):
        values = [r["telemetry_metrics"][key] for r in successful]
        value = (str(round(sum(values) / len(values), 2))
                 if values and all(v is not None for v in values) else "unavailable")
        lines.append(f"{label} tokens per successfully graded task (strict): {value} (n={len(successful)}).")
        known_key = "known_input_tokens" if label == "Input" else "known_output_tokens"
        subtotals = [r["telemetry_metrics"].get(known_key) for r in successful]
        known = [v for v in subtotals if v is not None]
        complete = sum(r["telemetry_metrics"][key] is not None for r in successful)
        lines.append(f"Known {label.lower()} token subtotal across graded tasks: "
                     f"{sum(known) if known else 'unavailable'} "
                     f"(coverage: {complete}/{len(successful)} complete attempt totals; "
                     f"not a full billing estimate).")
    lines.extend(["", "## Instrumentation and outcome coverage", "",
                  "| Agent | Attempts | Graded | Clean exits | LLM covered | Lifecycle covered | Tool execution covered |",
                  "|---|---:|---:|---:|---:|---:|---:|"])
    for agent in AGENTS + (("deepseek",) if any(r.get("agent") == "deepseek" for r in records) else ()):
        group = [r for r in records if r.get("agent") == agent]
        count = lambda predicate: sum(bool(predicate(r)) for r in group)
        covered = lambda category: count(lambda r: (r.get("telemetry_metrics") or {}).get("coverage", {}).get(category, 0) > 0)
        lines.append(f"| {agent} | {len(group)} | {count(lambda r: r.get('status') == 'graded')} | "
                     f"{count(lambda r: r.get('clean_exit') is True)} | {covered('llm')} | "
                     f"{covered('agent')} | {covered('tool')} |")
    lines.extend(["", "## Attempts", "",
                  "| ID | Agent | Model | Task | Repeat | Status | Identity evidence | Exit | Termination | Visible grade | Workflow |",
                  "|---|---|---|---|---:|---|---|---|---|---:|---|"])
    for r in records:
        grade = r.get("grade") or {}
        score = f"{grade['visible_passed']}/{grade['visible_total']}" if r.get("status") in {"graded", "model_identity_unverified"} and grade.get("visible_total") else "—"
        run = r.get("run_id")
        workflow = f"[run](https://github.com/{r.get('repository', '')}/actions/runs/{run})" if run and r.get('repository') else "—"
        exit_state = ("clean" if r.get("clean_exit") is True else
                      "unclean" if r.get("clean_exit") is False else "—")
        termination = r.get("termination_reason") or "—"
        lines.append("| " + " | ".join((
            r["attempt_id"], r["agent"], r["model"], r["task"],
            str(r["repetition"]), r["status"], r.get("model_identity_qualification") or "—",
            exit_state, termination, score, workflow)) + " |")
    (report / "matrix.md").write_text("\n".join(lines) + "\n")
    fields = ("attempt_id", "agent", "model", "task", "repetition", "status",
              "run_id", "runner_revision", "requested_model", "reported_models",
              "model_identity_qualification", "model_identity_policy",
              "requests", "clean_exit", "agent_exit", "termination_reason",
               "duration_seconds", "patch_sha256", "grade_sha256",
              "telemetry_sha256", "telemetry_schema_version", "telemetry_metrics")
    telemetry_columns = (
        "requests", "logical_requests", "retry_attempts", "error_rate",
        "p50_latency_ms", "p95_latency_ms", "reported_input_tokens",
        "reported_output_tokens", "reported_total_tokens",
        "known_input_tokens", "known_output_tokens", "known_total_tokens",
        "successful_input_tokens", "successful_output_tokens", "successful_total_tokens",
        "successful_responses", "successful_response_token_coverage",
        "token_reporting_coverage", "agent_wall_ms",
        "llm_duration_sum_ms", "tool_duration_sum_ms", "validation_duration_sum_ms",
        "grader_duration_ms", "observed_tool_calls", "failed_tool_calls",
        "p50_tool_latency_ms", "p95_tool_latency_ms", "changed_files",
        "lines_added", "lines_deleted", "patch_bytes", "agent_clean_completion",
        "visible_passed", "visible_total", "visible_failed", "visible_errors",
        "test_outcome_coverage", "time_to_first_llm_ms", "time_to_first_change_ms",
        "visible_passes_per_1000_reported_tokens", "tool_categories",
        "tool_instrumentation", "coverage")
    with (report / "telemetry.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("attempt_id", "agent", "model", "task", "status") + telemetry_columns)
        writer.writeheader()
        for r in records:
            metrics = r.get("telemetry_metrics") or {}
            row = {k: r.get(k) for k in ("attempt_id", "agent", "model", "task", "status")}
            row.update({k: json.dumps(metrics[k], sort_keys=True)
                        if isinstance(metrics.get(k), dict) else metrics.get(k)
                        for k in telemetry_columns})
            writer.writerow(row)
    with (report / "attempts.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in records:
            writer.writerow({k: json.dumps(r[k]) if isinstance(r.get(k), (list, dict)) else r.get(k, "") for k in fields})


def save(path, record, publish=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)
    render_reports()
    if publish:
        # Trusted controller data only; never evaluate downloaded source patches.
        args = ["git", "add", "--", str(path.relative_to(ROOT)), "reports/matrix.md", "reports/attempts.csv", "reports/telemetry.csv"]
        patch = ROOT / "results/patches" / (record["attempt_id"] + ".patch")
        if patch.is_file():
            args.append(str(patch.relative_to(ROOT)))
        telemetry = ROOT / "results/telemetry" / (record["attempt_id"] + ".jsonl")
        if telemetry.is_file():
            args.append(str(telemetry.relative_to(ROOT)))
        command(*args)
        changed = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
        if changed.returncode != 0:
            command("git", "commit", "-m", "results: record " + record["attempt_id"])
            # GitHub can briefly reject a follow-up result commit while main is
            # advancing. Reconcile, never force-push or silently discard a receipt.
            for retry in range(4):
                push = subprocess.run(["git", "push", "origin", "HEAD:main"],
                                      cwd=ROOT, capture_output=True, text=True, timeout=60)
                if push.returncode == 0:
                    break
                if retry == 3:
                    raise RuntimeError("Result publication failed after 4 bounded attempts")
                time.sleep(2 * (retry + 1))
                command("git", "fetch", "origin", "main")
                command("git", "rebase", "origin/main")


def download(repository, run_id, name):
    with tempfile.TemporaryDirectory(prefix="agent-eval-receipt-") as tmp:
        proc = subprocess.run(["gh", "run", "download", str(run_id), "-R", repository,
                               "-D", tmp, "-n", name], cwd=ROOT, capture_output=True, text=True, timeout=90)
        if proc.returncode:
            return None
        files = {}
        for file in Path(tmp).rglob("*"):
            if file.is_file():
                if file.stat().st_size > 512 * 1024:
                    raise RuntimeError("Oversized candidate receipt")
                files[file.name] = file.read_bytes()
        return files


class RecoverableControlRead(RuntimeError):
    """Exhausted bounded read/wait; an existing dispatch must be reconciled."""


def required_download(repository, run_id, name, required_file):
    for attempt in range(4):
        try:
            files = download(repository, run_id, name)
        except subprocess.TimeoutExpired:
            files = None
        if files and required_file in files:
            return files
        if attempt < 3:
            time.sleep(2 ** (attempt + 1))
    raise RecoverableControlRead("HOLD: required artifact unavailable; retain running receipt")


def read_gh(*args, json_result=False):
    """Bounded retry for read-only GitHub operations; never dispatch or push."""
    if args[:2] not in (("run", "view"), ("run", "list")) and not (
            len(args) == 2 and args[0] == "api"
            and re.fullmatch(r"repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/actions/runs/[0-9]+", args[1])):
        raise ValueError("unsupported read retry operation")
    for attempt in range(4):
        try:
            return gh(*args, json_result=json_result)
        except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError):
            if attempt == 3:
                raise RecoverableControlRead("GitHub read failed after 4 bounded attempts; preserve receipt") from None
            time.sleep(2 ** (attempt + 1))


def wait(repository, run_id):
    start = time.monotonic()
    while time.monotonic() - start < 31 * 60:
        # Retrying a read cannot create another candidate run.
        result = read_gh("run", "view", str(run_id), "-R", repository,
                         "--json", "headSha,status,conclusion,event", json_result=True)
        if result["status"] == "completed":
            return result
        time.sleep(12)
    raise RecoverableControlRead("Timeout waiting for workflow; retain dispatch intent")


def evaluate(repository, ident, record, sha, path, publish=False):
    if "run_id" not in record:
        if "dispatch_baseline" not in record:
            record["dispatch_baseline"] = max((r["databaseId"] for r in runs(repository)), default=0)
            record["status"] = "dispatch_intent"
            save(path, record, publish)
            gh("workflow", "run", WORKFLOW, "-R", repository, "--ref", REF,
               "-f", f"task={record['task']}",
               *([] if REF == "standalone-deepseek-v1" else ["-f", f"agent={record['agent']}"]),
               "-f", f"model={record['model']}")
        # Never dispatch a second time after recording intent.
        for _ in range(18):
            found = reconcile(repository, record["dispatch_baseline"], sha)
            if found:
                record["run_id"] = found
                record["status"] = "running"
                save(path, record, publish)
                break
            time.sleep(8)
        if "run_id" not in record:
            raise RuntimeError("Unresolved dispatch; no retry issued")
    run_id = record["run_id"]
    final = wait(repository, run_id)
    if final["headSha"] != sha or final["event"] != "workflow_dispatch":
        raise RuntimeError("Candidate workflow provenance mismatch")
    record["workflow_conclusion"] = final["conclusion"]
    record["repository"] = repository
    candidate = (required_download(repository, run_id, f"candidate-{run_id}-1", "run.json")
                 if REF in {"standalone-public-v11", "standalone-public-v12", "standalone-deepseek-v1"}
                 else download(repository, run_id, f"candidate-{run_id}-1"))
    if not candidate or "run.json" not in candidate:
        if REF in {"standalone-public-v11", "standalone-public-v12", "standalone-deepseek-v1"}:
            raise RuntimeError("HOLD: candidate artifact unavailable; retain running receipt")
        record["status"] = "execution_failed"
        record["reason"] = "candidate_receipt_missing"
        save(path, record, publish)
        return
    receipt = json.loads(candidate["run.json"])
    for field, value in (("agent", record["agent"]),
                         ("model_profile", record["model"]), ("source_revision", sha),
                         ("run_id", str(run_id)), ("provider", "NVIDIA"), ("mode", "score")):
        if receipt.get(field) != value:
            raise RuntimeError("Candidate receipt provenance mismatch: " + field)
    if REF == "standalone-deepseek-v1":
        expected_models = {
            "lightning": "nvidia/nemotron-3.5-lightning-30b-a3b",
            "ultra": "nvidia/nemotron-3-ultra-550b-a55b",
            "super": SUPER_REQUESTED,
        }
        if (receipt.get("version") != "0.2.2-rc.5"
                or receipt.get("requested_model") != expected_models[record["model"]]
                or receipt.get("request_limit") != 128
                or receipt.get("run_attempt") != "1"):
            raise RuntimeError("HOLD: DeepSeek candidate contract mismatch")
    if receipt.get("task") != record["task"]:
        # The original runner records the task only after provider preflight.
        # Its missing-credential receipt has no task or patch. Preserve the
        # setup block, but never treat it as a gradeable task attempt.
        if receipt.get("task") is None and receipt.get("harness_error") and "result.patch" not in candidate:
            record["status"] = "setup_blocked"
            record["reason"] = "runner_preflight_failed_before_task_attestation"
            record["harness_error"] = receipt["harness_error"]
            save(path, record, publish)
            return
        raise RuntimeError("Candidate receipt task mismatch")
    record.update({
        "version": receipt.get("version"),
        "requested_model": receipt.get("requested_model"),
        "reported_models": receipt.get("reported_models"),
        "model_identity_policy": receipt.get("model_identity_policy"),
        "requests": receipt.get("upstream_requests"),
        "provider_statuses": receipt.get("provider_statuses"),
        "clean_exit": receipt.get("clean_exit"),
        "duration_seconds": receipt.get("agent_duration_seconds"),
        "failure_categories": receipt.get("failure_categories"),
        **execution_metadata(receipt),
    })
    if REF in {"standalone-public-v11", "standalone-public-v12", "standalone-deepseek-v1"}:
        if receipt.get("relay_pacing_policy") != "scored_nvidia_paced_v2":
            raise RuntimeError("HOLD: v11 pacing attestation missing or mismatched")
        record["relay_pacing_policy"] = "scored_nvidia_paced_v2"
    # Preserve only bounded, content-free scope diagnostics. Older pinned runners
    # do not emit these fields; their historical classification remains unchanged.
    if receipt.get("patch_withheld") == "non_source_changes" and "non_source_paths" in receipt:
        count = receipt.get("non_source_change_count")
        paths = receipt.get("non_source_paths")
        omitted = receipt.get("non_source_paths_omitted")
        if (type(count) is not int or count < 1
                or not isinstance(paths, list) or len(paths) > 30
                or any(not isinstance(p, str) or len(p) > 160
                       or (p != "<redacted>" and (
                           not re.fullmatch(r"[A-Za-z0-9_./-]+", p)
                           or p.startswith("/") or ".." in p.split("/")
                           or any(token in p.lower() for token in (
                               "nvapi-", "sk-or-", "github_pat_", "secret", "apikey"))
                       )) for p in paths)
                or type(omitted) is not int or omitted < 0
                or count != len(paths) + omitted):
            raise RuntimeError("Invalid source-boundary diagnostic receipt")
        record.update(non_source_change_count=count,
                      non_source_paths=paths,
                      non_source_paths_omitted=omitted)
    # Candidate telemetry is untrusted until the allowlist, provenance, count and
    # immutable SHA-256 receipt are independently verified.
    if "telemetry.jsonl" not in candidate:
        record["status"] = "telemetry_invalid"
        record["reason"] = "telemetry_missing"
        save(path, record, publish)
        return
    try:
        expected = {
            "run_id": str(run_id), "source_revision": sha, "provider": "NVIDIA",
            "requested_model": receipt["requested_model"],
            "llm_attempts": receipt["upstream_requests"],
            "hash": receipt["telemetry_sha256"],
            "events": receipt["telemetry_event_count"],
        }
        if receipt.get("telemetry_schema_version") != "agent_eval_v2":
            raise ValueError("unexpected_telemetry_schema")
        source_events = validate_telemetry(candidate["telemetry.jsonl"], expected)
        if not any(x["event_type"] == "agent" and x["data"].get("phase") == "execution"
                   for x in source_events):
            raise ValueError("missing_execution_lifecycle")
        observed_llm = [x["data"] for x in source_events if x["event_type"] == "llm"]
        if ([e["status"] for e in observed_llm] != receipt.get("provider_statuses")
                or not {e["served_model"] for e in observed_llm if e["served_model"]}
                    .issubset(set(receipt.get("reported_models") or []))):
            raise ValueError("llm_status_or_model_receipt_mismatch")
        if receipt.get("tool_instrumentation") != "unavailable" and not any(
                x["event_type"] == "tool" for x in source_events):
            raise ValueError("tool_coverage_inconsistent")
        record["candidate_telemetry_sha256"] = expected["hash"]
        record["telemetry_schema_version"] = "agent_eval_v2"
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        record["status"] = "telemetry_invalid"
        record["reason"] = type(exc).__name__ + "_validation"
        save(path, record, publish)
        return
    # Retrieve the independent grade before writing any result evidence.
    # A v11 patch without its grade may indicate a transient artifact read.
    grade_artifact = (required_download(repository, run_id, f"public-grade-{run_id}-1", "grade.json")
                      if REF in {"standalone-public-v11", "standalone-public-v12", "standalone-deepseek-v1"} and "result.patch" in candidate
                      else download(repository, run_id, f"public-grade-{run_id}-1"))
    if "result.patch" in candidate:
        patch = candidate["result.patch"]
        if len(patch) > 256 * 1024:
            raise RuntimeError("Source patch exceeds runner cap")
        record["patch_sha256"] = sha256(patch).hexdigest()
        destination = ROOT / "results/patches" / (ident + ".patch")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(patch)
    if grade_artifact and "grade.json" in grade_artifact:
        grade = json.loads(grade_artifact["grade.json"])
        status = verified_public_grade(grade, record["task"], record.get("patch_sha256"))
        record["grade"] = grade
        record["grade_sha256"] = sha256(grade_artifact["grade.json"]).hexdigest()
        record["status"] = status
        if status == "ungradeable":
            record["reason"] = grade["reason"]
    else:
        # No source-only patch is ungradeable, not a zero or implicit agent success.
        record["status"] = "ungradeable"
        record["reason"] = receipt.get("patch_withheld") or "no_public_grade"
    # Extend the signed candidate stream using trusted controller measurements,
    # never by copying source lines, grading logs or exception bodies.
    final_events = list(source_events)
    if "result.patch" in candidate:
        final_events.append(telemetry_event("code_change", "source_patch",
                            telemetry_stamp(), 0, patch_stats(candidate["result.patch"])))
    if record.get("grade"):
        grade = record["grade"]
        final_events.append(telemetry_event("grader", "public_grader",
                            grade.get("grader_started_at") or telemetry_stamp(),
                            grade.get("grader_elapsed_ms") if type(grade.get("grader_elapsed_ms")) is int else 0, {
                                "protocol": PROTOCOL,
                                "status": grade["status"],
                                "visible_passed": grade.get("visible_passed"),
                                "visible_total": grade.get("visible_total"),
                                "receipt_sha256": record["grade_sha256"],
                                "revision": sha,
                            }))
        # Stable index only: never persist test names, paths or failure excerpts
        # into the public telemetry stream.
        outcomes = grade.get("test_outcomes")
        if isinstance(outcomes, dict) and len(outcomes) <= 20 and all(
                value in {"passed", "failed", "error"} for value in outcomes.values()):
            for index, name in enumerate(sorted(outcomes), 1):
                final_events.append(telemetry_event("grader", "public_grader",
                            grade.get("grader_started_at") or telemetry_stamp(), 0, {
                                "protocol": PROTOCOL, "status": grade["status"],
                                "test_index": index, "test_outcome": outcomes[name]}))
    try:
        combined = telemetry_encode(final_events)
        validated = validate_telemetry(combined, {"hash": telemetry_digest(combined),
                      "events": len(final_events), "llm_attempts": receipt["upstream_requests"],
                      "run_id": str(run_id), "source_revision": sha, "provider": "NVIDIA",
                      "requested_model": receipt["requested_model"]})
        destination = ROOT / "results/telemetry" / (ident + ".jsonl")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists() and destination.read_bytes() != combined:
            raise ValueError("immutable_telemetry_conflict")
        # Atomic on disk; on resume the immutable bytes must match exactly.
        temp_telemetry = destination.with_suffix(".jsonl.tmp")
        temp_telemetry.write_bytes(combined)
        os.replace(temp_telemetry, destination)
        record["telemetry_metrics"] = aggregate_telemetry(validated)
        record["telemetry_sha256"] = telemetry_digest(combined)
        record["telemetry_event_count"] = len(final_events)
    except (ValueError, KeyError, TypeError) as exc:
        record["status"] = "telemetry_invalid"
        record["reason"] = type(exc).__name__ + "_finalisation"
        save(path, record, publish)
        return
    qualification = identity_qualification(REF, record["model"], receipt)
    # Historical v4/v5/v6 execution stays strict regardless of new policy.
    # A v7 alias is solely a provider route qualification, not a checkpoint claim.
    record["model_identity_qualification"] = qualification
    if qualification == "model_identity_unverified":
        record["status"] = "model_identity_unverified"
    if REF in {"standalone-public-v11", "standalone-public-v12"}:
        from scripts.matrix110 import v11_nochange, v11_workspace
        from scripts.matrix110 import v11_registration, v12_registration
        cohort = v12_registration if REF == v12_registration.TAG else v11_registration
        if (record.get("configuration") != cohort.CONFIGURATION
                or sha != cohort.RUNNER):
            raise RuntimeError("HOLD: capture cohort mismatch")
        v11_nochange.capture(record, receipt, candidate, grade_artifact, cohort=cohort)
        v11_workspace.capture(record, receipt, candidate, grade_artifact, cohort=cohort)
    save(path, record, publish)


def provider_hold_reason(record):
    """Distinguish a failed bridge transport from unrecovered provider 429s."""
    categories = record.get("failure_categories") or []
    statuses = record.get("provider_statuses") or []
    # A later grade may be valid evidence, but cannot override an upstream
    # transport failure from the same attempt. Keep the original grade receipt.
    if "upstream_transport" in categories:
        return ("upstream_transport_after_provider_retries"
                if any(s in (429, 503) for s in statuses)
                else "upstream_transport_failure")
    if (record.get("runner_revision") in {"20525640c5379226e89f4e39feb2ce91114692c6",
                                          "92a6ca69fb5bed578ee291894c3a722a49a63c13"}
            and record.get("termination_reason") == "provider_transient_exhausted"):
        return "upstream_transient_exhausted"
    if record.get("status") == "graded":
        return None
    if sum(s in (429, 503) for s in statuses) >= 3:
        return "upstream_429_or_503_circuit_breaker"
    return None


def phase2_offline_cell(cell, **kwargs):
    """Trusted local synthetic integration; never invokes a workflow dispatch."""
    sys.path.insert(0, str(ROOT))
    from scripts.phase2 import integration
    return integration.offline_cell(sys.modules[__name__], cell, **kwargs)


def phase2_candidate_cell(config, cell, ledger, counts, grader, **activation):
    """Separate future owner-activated candidate workflow; never called by #5."""
    sys.path.insert(0, str(ROOT))
    from scripts.phase2 import controller
    return controller.run_cell(sys.modules[__name__], config, cell, ledger, counts, grader, **activation)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--agents", default="opencode")
    p.add_argument("--models", default="ultra")
    p.add_argument("--tasks", default=TASKS[0])
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--max-cells", type=int, default=8)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--publish", action="store_true", help="Git commit/push each receipt to current main")
    p.add_argument("--configuration", default="default", help="Version of agent/model/environment configuration")
    p.add_argument("--auto-continue", action="store_true", help="Dispatch the next bounded master run automatically")
    p.add_argument("--exclude-v7-completed", action="store_true",
                   help="For pinned v9 continuation only, exclude exactly 77 verified v7 first-pass cells")
    p.add_argument("--exclude-prior-105-completed", action="store_true",
                   help="For pinned v10 first-pass continuation, exclude all verified v7 and v9 cells")
    p.add_argument("--v10-continuation-approved", action="store_true",
                   help="Explicit separately reviewed next-eight v10 Lightning release only")
    p.add_argument("--v10-third-eight-approved", action="store_true",
                   help="Explicit separately reviewed third-eight v10 Lightning release only")
    p.add_argument("--v10-fourth-eight-approved", action="store_true",
                   help="Explicit separately reviewed fourth-eight v10 Lightning release only")
    p.add_argument("--v10-reviewed-batch", action="store_true",
                   help="Frozen digest-pinned reviewed v10 batch, serial chunks of at most 16")
    p.add_argument("--v10-batch-chunk", type=int, default=0,
                   help="Zero-based explicit chunk index within the frozen reviewed batch")
    p.add_argument("--v10-recovery-seven", action="store_true",
                   help="Separately reviewed seven unattempted cells after exact ninth source rejection")
    p.add_argument("--v10-standing-batch", action="store_true",
                   help="Owner-authorised standing manifest of 298 remaining first passes")
    p.add_argument("--v11-reviewed-batch", action="store_true",
                   help="Explicit bounded v11 serial continuation after verified route qualification")
    p.add_argument("--v12-reviewed-batch", action="store_true",
                   help="Explicit bounded v12 MiniMax continuation after verified capacity qualification")
    args = p.parse_args()
    # Phase 2 is a separate, explicitly unfrozen offline catalogue. Never
    # allow it to fall through to the historical dispatch or reporting path.
    if args.configuration.startswith("phase2"):
        sys.path.insert(0, str(ROOT))
        from scripts.phase2 import integration
        if (args.configuration != integration.CONFIG or not args.dry_run
                or args.publish or args.auto_continue or not 1 <= args.max_cells <= 12):
            p.error("HOLD: Phase 2 supports only the unfrozen offline plan")
        for cell in integration.plan()[:args.max_cells]:
            print(cell["ordinal"], cell["agent"], cell["model"], cell["task"], cell["repetition"])
        return
    if REF == "standalone-deepseek-v1":
        p.error("Use dedicated fixed DeepSeek cohort entrypoint")
    if args.configuration not in ("default",) and not (
        1 <= len(args.configuration) <= 64
        and all(c.isalnum() or c in "-_." for c in args.configuration)
    ):
        p.error("configuration must be a short stable identifier")
    if args.auto_continue and (not args.publish or args.dry_run):
        p.error("--auto-continue requires live --publish")
    if not 1 <= args.repeats <= 10 or not (
            1 <= args.max_cells <= 32 or ((args.v11_reviewed_batch or args.v12_reviewed_batch) and args.max_cells == 64)):
        p.error("repeats 1–10, max-cells 1–32 (64 only via reviewed v11 gate)")
    agents = selected(args.agents, AGENTS, "agents")
    models = selected(args.models, MODELS, "models")
    tasks = selected(args.tasks, TASKS, "tasks")
    # A v12 ref, configuration or explicit flag cannot fall through to any
    # historical controller, even when selectors or authority are inconsistent.
    if (REF == "standalone-public-v12" or args.v12_reviewed_batch
            or args.configuration == "full-440-v12-minimax-remaining-20261207"):
        sys.path.insert(0, str(ROOT))
        from scripts.matrix110 import v12_continuation
        return v12_continuation.execute(sys.modules[__name__], args, p)
    # A v11 ref, configuration or explicit flag can only enter the v11 gate.
    if (REF == "standalone-public-v11" or args.v11_reviewed_batch
            or args.configuration == "full-440-v11-remaining-20261202"):
        sys.path.insert(0, str(ROOT))
        from scripts.matrix110 import v11_continuation
        return v11_continuation.execute(sys.modules[__name__], args, p)
    # New manifest-based continuation cannot be reached through any of the
    # historical hard-coded eight-cell stage options.
    if args.v10_standing_batch and not args.v10_reviewed_batch:
        p.error("HOLD: standing continuation requires reviewed manifest mode")
    if args.v10_recovery_seven and not args.v10_reviewed_batch:
        p.error("HOLD: seven-cell recovery requires reviewed manifest mode")
    if args.v10_reviewed_batch:
        sys.path.insert(0, str(ROOT))
        from scripts.matrix110 import v10_reviewed_batch
        return v10_reviewed_batch.execute(sys.modules[__name__], args, p)
    if args.v10_batch_chunk != 0:
        p.error("HOLD: nonzero batch chunk requires reviewed manifest authority")
    excluded = set()
    if args.exclude_v7_completed:
        # Restrict this opt-in to the complete first-pass v9 grid; never
        # accept a partial selector or a mutable/historical runner.
        if (REF != "standalone-public-v9"
                or args.configuration != V9_REMAINING_CONFIGURATION
                or args.repeats != 1
                or set(agents) != set(AGENTS)
                or set(models) != set(MODELS)
                or set(tasks) != set(TASKS)):
            p.error("v7 exclusion requires the complete pinned v9 first-pass grid")
        excluded = verified_v7_completed_keys()
        print(f"Frozen v7 exclusions verified: {len(excluded)}; eligible v9 first-pass cells: "
              f"{len(AGENTS) * len(MODELS) * len(TASKS) - len(excluded)}", flush=True)
    first_stage = None
    if args.configuration == V10_REMAINING_CONFIGURATION or REF == "standalone-public-v10":
        # Enforce the initial v10 stage at the shared controller, irrespective
        # of direct workflow_dispatch or the optional gate entrypoint.
        if (not args.exclude_prior_105_completed
                or args.exclude_v7_completed
                or REF != "standalone-public-v10"
                or args.configuration != V10_REMAINING_CONFIGURATION
                or args.repeats != 1
                or set(agents) != set(AGENTS)
                or set(models) != set(MODELS)
                or set(tasks) != set(TASKS)):
            p.error("v10 first-stage requires complete pinned first-pass grid and 105 exclusions")
        if args.max_cells != V10_FIRST_STAGE_CELLS:
            p.error("v10 permits only serial eight-cell controller invocations")
        if not args.v10_continuation_approved:
            if args.max_cells != V10_FIRST_STAGE_CELLS or args.auto_continue:
                p.error("v10 first-stage requires exactly eight cells and auto_continue=false")
        elif args.auto_continue:
            p.error("HOLD: v10 next-eight release forbids recursive continuation")
        if args.v10_continuation_approved and not args.dry_run and not V10_CONTINUATION_RELEASED:
            p.error("HOLD: v10 next-eight requires separate owner merge decision")
        if args.v10_third_eight_approved and not args.v10_continuation_approved:
            p.error("HOLD: v10 third-eight requires approved v10 continuation")
        if args.v10_third_eight_approved and not args.dry_run and not V10_THIRD_EIGHT_RELEASED:
            p.error("HOLD: v10 third-eight requires separate owner merge decision")
        if args.v10_fourth_eight_approved and not args.v10_third_eight_approved:
            p.error("HOLD: fourth-eight requires prior third-eight authority")
        if args.v10_fourth_eight_approved and not args.dry_run and not V10_FOURTH_EIGHT_RELEASED:
            p.error("HOLD: v10 fourth-eight requires separate owner release change")
        excluded = verified_prior_105_completed_keys()
        if args.v10_continuation_approved:
            if args.v10_fourth_eight_approved:
                accepted = verified_v10_first_eight_acceptance(excluded, allow_fourth=True)
            elif args.v10_third_eight_approved:
                accepted = verified_v10_first_eight_acceptance(excluded, allow_third=True)
            else:
                accepted = verified_v10_first_eight_acceptance(excluded)
            next_eight = v10_next_eight_stage_keys(excluded, accepted)
            if args.v10_third_eight_approved:
                second_accepted = verified_v10_second_eight_acceptance(excluded, accepted)
                third_eight = v10_third_eight_stage_keys(excluded, accepted, second_accepted)
                if args.v10_fourth_eight_approved:
                    third_accepted = verified_v10_third_eight_acceptance(
                        excluded, accepted, second_accepted)
                    fourth_eight = v10_fourth_eight_stage_keys(
                        excluded, accepted, second_accepted, third_accepted)
                    first_stage = frozenset(accepted | second_accepted | third_accepted | fourth_eight)
                    print("Accepted v10 first 24 verified: 24; 129 historical+v10 first passes; "
                          "311 initially remaining", flush=True)
                    print("Frozen v10 fourth-eight Lightning cohort: 2 Pi, 6 Copilot; "
                          "single batch; no recursion", flush=True)
                else:
                    first_stage = frozenset(accepted | second_accepted | third_eight)
                    print("Accepted v10 first 16 verified: 16; 121 historical+v10 first passes; "
                          "319 initially remaining", flush=True)
                    print("Frozen v10 third-eight Lightning cohort: 2 Goose, 6 Pi; "
                          "single batch; no recursion", flush=True)
            else:
                # Old second-stage entrypoint cannot advance beyond original cell 16.
                first_stage = frozenset(accepted | next_eight)
                print(f"Accepted v10 first-eight verified: {len(accepted)}; "
                      "113 historical+v10 first passes; 327 initially remaining", flush=True)
                print("Frozen v10 next-eight Lightning cohort: 2 Cline, 6 Goose; "
                      "single batch; no recursion", flush=True)
        else:
            first_stage = v10_first_stage_keys(excluded)
            print(f"Frozen v7/v9 exclusions verified: {len(excluded)}; eligible v10 first-pass cells: "
                  f"{len(AGENTS) * len(MODELS) * len(TASKS) - len(excluded)}; "
                  f"first-stage ceiling: {len(first_stage)}", flush=True)
    elif (args.exclude_prior_105_completed or args.v10_continuation_approved
          or args.v10_third_eight_approved or args.v10_fourth_eight_approved):
        p.error("v10 exclusions and continuation require the pinned v10 first-pass grid")
    repository = "dry-run/local" if args.dry_run else repo()
    # Use the immutable v10 runner SHA even in dry-run, so the preview skips
    # the real accepted eight and displays genuine next-eight attempt IDs.
    sha = (V10_RUNNER_REVISION if args.dry_run and REF == "standalone-public-v10"
           else "0" * 40 if args.dry_run else revision(repository))
    done = 0
    blocked = False
    for ident, config in queue(agents, models, tasks, args.repeats, sha, args.configuration):
        key = combination_key(config)
        if key in excluded:
            continue
        if args.v10_continuation_approved and key in accepted:
            continue
        if args.v10_third_eight_approved and key in second_accepted:
            continue
        if args.v10_fourth_eight_approved and key in third_accepted:
            continue
        if first_stage is not None and key not in first_stage:
            if args.v10_continuation_approved:
                print("v10 reviewed stage exhausted; further release requires separate approval", flush=True)
            else:
                print("v10 first-eight stage exhausted; broader continuation requires separate approval", flush=True)
            break
        path = ROOT / "results/attempts" / f"{ident}.json"
        if path.exists():
            record = json.loads(path.read_text())
            if record.get("attempt_id") != ident or any(record.get(k) != v for k, v in config.items()):
                raise RuntimeError("Existing attempt identity conflict")
        else:
            record = {"attempt_id": ident, **config, "status": "planned"}
        if record["status"] in TERMINAL:
            continue
        if done >= args.max_cells:
            break
        if args.dry_run:
            print(ident, config["agent"], config["model"], config["task"], config["repetition"])
            done += 1
            continue
        evaluate(repository, ident, record, sha, path, args.publish)
        print(f"{ident}: {record['status']}", flush=True)
        done += 1
        hold_reason = provider_hold_reason(record)
        if hold_reason is not None:
            record["status"] = "provider_blocked"
            record["reason"] = hold_reason
            save(path, record, args.publish)
        if record["status"] in {"setup_blocked", "provider_blocked", "model_identity_unverified", "execution_failed", "telemetry_invalid"}:
            blocked = True
            print("HOLD: route or environment requires review", flush=True)
            break
    print(f"Processed {done} selected new attempts", flush=True)
    if blocked:
        # Keep every terminal receipt and report published, but do not present
        # a provider/infrastructure HOLD as a successful GitHub Actions job.
        raise SystemExit("HOLD: controller stopped after publishing terminal evidence")
    if args.auto_continue and done > 0:
        remaining = 0
        for ident, config in queue(agents, models, tasks, args.repeats, sha, args.configuration):
            if combination_key(config) in excluded:
                continue
            path = ROOT / "results/attempts" / (ident + ".json")
            if not path.exists() or json.loads(path.read_text()).get("status") not in TERMINAL:
                remaining += 1
        if remaining:
            # Schedule another bounded job instead of exceeding Actions job limits.
            gh("workflow", "run", "matrix-controller.yml", "-R", repository, "--ref", "main",
               "-f", "agents=" + ",".join(agents), "-f", "models=" + ",".join(models),
               "-f", "tasks=" + ",".join(tasks), "-f", "repeats=" + str(args.repeats),
               "-f", "max_cells=" + str(args.max_cells),
               "-f", "configuration=" + args.configuration,
               "-f", "auto_continue=true")
            print(f"Queued next bounded master run ({remaining} cells outstanding)", flush=True)


if __name__ == "__main__":
    main()
