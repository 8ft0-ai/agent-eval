"""Narrow operational dispositions; never scientific grades or replacement authority."""
from hashlib import sha256
import json
import re

from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts.matrix110 import v11_nochange as nochange
from scripts.matrix110 import v11_patch_rejection as patch_rejection
from scripts.matrix110 import v11_collection as collection
from scripts.matrix110 import v11_workspace as workspace

# Issue #5 comment 7366784026: independently retrieved original timeout receipt.
KNOWN_TIMEOUT = "94b6be5fd4453ee62148687d"
KNOWN_RECEIPT_SHA256 = "6f556dc48df5ce20843c6faffb1c58fe8b994ff470ece5ca446aba75dcd766ce"
KNOWN_TELEMETRY_SHA256 = "bcd4a27122b1c4a65f5fbbd241ef4d334d6efea78e5fe1ce97c7462f74cccd40"
MAX_PER_CHUNK = 1


def reject(ident, reason):
    raise RuntimeError("HOLD: v11 operational quarantine " + reason + ": " + ident)


def digest(raw):
    return sha256(raw).hexdigest()


def read_receipt(m, ident):
    path = m.ROOT / "results/attempts" / (ident + ".json")
    if not path.is_file() or path.is_symlink():
        reject(ident, "missing or unsafe receipt")
    raw = path.read_bytes()
    if ident == KNOWN_TIMEOUT and digest(raw) != KNOWN_RECEIPT_SHA256:
        reject(ident, "independently adjudicated receipt changed")
    record = json.loads(raw)
    if not isinstance(record, dict):
        reject(ident, "invalid receipt")
    return record


def verify_timeout(m, ident, config, record):
    """Only a single final pre-response timeout after verified successes.

    Unknown transport errors, absent/invalid telemetry, mixed failures, grades,
    patches, uncertain model identity and incomplete provenance remain HOLD.
    The controller has already validated and durably published candidate evidence.
    """
    requests = record.get("requests")
    model = v10.STANDING_MODELS[config["model"]]
    run = record.get("run_id")
    baseline = record.get("dispatch_baseline")
    exit_code = record.get("agent_exit")
    if (record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in config.items())
            or config.get("configuration") != reg.CONFIGURATION
            or config.get("runner_revision") != reg.RUNNER
            or record.get("repository") != "8ft0-ai/agent-eval"
            or record.get("protocol") != m.PROTOCOL
            or record.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or record.get("status") != "ungradeable"
            or record.get("reason") != "no_public_grade"
            or record.get("failure_categories") != ["upstream_transport"]
            or record.get("workflow_conclusion") != "failure"
            or record.get("clean_exit") is not False
            or type(exit_code) is not int or not -128 <= exit_code <= 255 or exit_code == 0
            or record.get("termination_reason") is not None
            or type(run) is not int or type(baseline) is not int or not 0 <= baseline < run
            or record.get("requested_model") != model
            or record.get("reported_models") != [model]
            or record.get("model_identity_policy") != m.IDENTITY_POLICY
            or record.get("model_identity_qualification") != "provider_response_exact"
            or m.identity_qualification(reg.TAG, config["model"], record) != "provider_response_exact"
            or m.provider_hold_reason(record) != "upstream_transport_failure"
            or type(requests) is not int or not 2 <= requests <= 128
            or record.get("provider_statuses") != [200] * (requests - 1) + [None]
            or any(record.get(k) is not None for k in (
                "grade", "grade_sha256", "patch_sha256", "non_source_change_count",
                "non_source_paths", "non_source_paths_omitted", "score_percent",
                "visible_passed", "visible_total", "test_outcomes", "score"))):
        reject(ident, "receipt is not an isolated ungraded timeout")
    m.execution_metadata(record)
    patch = m.ROOT / "results/patches" / (ident + ".patch")
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    expected = record.get("telemetry_sha256")
    if (patch.exists() or patch.is_symlink()
            or not telemetry.is_file() or telemetry.is_symlink()
            or record.get("telemetry_schema_version") != "agent_eval_v2"
            or type(record.get("telemetry_event_count")) is not int
            or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected)
            or record.get("candidate_telemetry_sha256") != expected):
        reject(ident, "missing or inconsistent evidence")
    raw = telemetry.read_bytes()
    if digest(raw) != expected or (ident == KNOWN_TIMEOUT and expected != KNOWN_TELEMETRY_SHA256):
        reject(ident, "telemetry digest mismatch")
    events = m.validate_telemetry(raw, {
        "hash": expected, "events": record["telemetry_event_count"],
        "llm_attempts": requests, "run_id": str(run), "source_revision": reg.RUNNER,
        "provider": "NVIDIA", "requested_model": model,
    })
    llm = [e["data"] for e in events if e["event_type"] == "llm"]
    agent = [e["data"] for e in events if e["event_type"] == "agent"]
    validation = [e["data"] for e in events if e["event_type"] == "validation"]
    if (any(e["event_type"] in {"grader", "code_change"} for e in events)
            or [e.get("phase") for e in agent] != ["setup", "execution", "termination"]
            or [e.get("outcome") for e in agent] != ["ok", "failed", "failed"]
            or agent[1].get("exit_code") != exit_code
            or agent[2].get("termination") is not None
            or validation != [{"phase": "public_checks", "outcome": "failed"}]
            or [e["status"] for e in llm] != record["provider_statuses"]):
        reject(ident, "lifecycle or evidence mismatch")
    for i, event in enumerate(llm, 1):
        if (event["logical_request"] != i or event["retry_ordinal"] != 0
                or event["backoff_ms"] is not None
                or (i < requests and (event["error"] is not None
                                      or event["served_model"] != model))):
            reject(ident, "mixed, retried or unverified requests")
    last = llm[-1]
    timeout_ms = 90000 if config["model"] in {"lightning", "ultra"} else 35000
    if (last["error"] != "timeout" or last["status"] is not None
            or any(last.get(k) is not None for k in (
                "served_model", "prompt_tokens", "completion_tokens", "total_tokens",
                "cached_tokens", "reasoning_tokens", "finish_reason", "tool_calls"))
            or not timeout_ms - 1000 <= last["latency_ms"] <= 900000):
        reject(ident, "final timeout evidence mismatch")
    return record


def disposition(m, ident, config, index, quarantines, chunk_size):
    """Advance a dispatch cursor only; quarantine does not resolve the science."""
    record = read_receipt(m, ident)
    if ident in v10.COLLECTION_FAILURES:
        if index >= nochange.FIRST_FUTURE_INDEX:
            nochange.verify_publication(m, ident, config, record)
        return v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG), "scientific_terminal"
    # Original collection-failure evidence must never enter an alternative
    # no-change or quarantine classification. Previously adjudicated pins
    # retain precedence; every new incident must establish a static witness.
    if (record.get("reason") == "test_integrity_failure"
            or (isinstance(record.get("grade"), dict)
                and record["grade"].get("reason") == "test_integrity_failure")):
        terminal, witness = collection.verify(m, ident, config, record)
        return terminal, "scientific_collection_failure"
    if ident == workspace.KNOWN or record.get("reason") == workspace.REASON or workspace.FIELD in record:
        return workspace.verify(m, ident, config, record), "scientific_workspace_rejection"
    if (ident == patch_rejection.KNOWN or record.get("reason") in patch_rejection.REASONS
            or (isinstance(record.get("grade"), dict)
                and record["grade"].get("reason") in patch_rejection.REASONS)):
        return patch_rejection.verify(m, ident, config, record), "scientific_patch_rejection"
    if (ident in {nochange.KNOWN, nochange.KNOWN_NONZERO, nochange.KNOWN_ALIAS}
            or (ident != KNOWN_TIMEOUT and nochange.FIELD in record)):
        return nochange.verify(m, ident, config, record), "scientific_no_change"
    if index >= nochange.FIRST_FUTURE_INDEX:
        nochange.verify_publication(m, ident, config, record)
    if ident == KNOWN_TIMEOUT or (record.get("status") != "graded"
                                 and m.provider_hold_reason(record) == "upstream_transport_failure"):
        record = verify_timeout(m, ident, config, record)
        chunk = index // chunk_size
        bucket = quarantines.setdefault(chunk, [])
        if len(bucket) >= MAX_PER_CHUNK:
            reject(ident, "second operational failure in frozen chunk")
        bucket.append(ident)
        return record, "operational_quarantine"
    return v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG), "scientific_terminal"
