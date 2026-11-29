"""Versioned content-free benchmark event stream.

The runner attests LLM and lifecycle events; trusted controller appends derived
code-change and independent-grader events. Never copy agent text into events.
"""
import json
from datetime import datetime, timezone
from hashlib import sha256
from llm_telemetry import FIELDS, canonical as llm_canonical, validate as validate_llm, aggregate as aggregate_llm

SCHEMA = "agent_eval_v2"
LIMIT = 160 * 1024
MAX_EVENTS = 160
KINDS = {"llm", "agent", "tool", "validation", "code_change", "grader"}
SOURCES = {"provider_relay", "runner_clock", "adapter_hook", "source_patch", "public_grader"}
ENVELOPE = {"schema_version", "event_type", "sequence", "source", "started_at", "duration_ms", "data"}
ALLOWED = {
    "llm": FIELDS - {"schema_version", "sequence"},
    "agent": {"phase", "outcome", "exit_code", "termination", "wall_ms", "interventions"},
    "tool": {"category", "outcome", "retry_ordinal", "input_bytes", "output_bytes"},
    "validation": {"phase", "outcome", "duration_ms"},
    "code_change": {"files", "additions", "deletions", "patch_bytes", "source_boundary"},
    "grader": {"protocol", "status", "visible_passed", "visible_total", "revision", "receipt_sha256", "test_index", "test_outcome"},
}
PHASES = {"setup", "execution", "completion", "termination", "patch", "public_checks", "grading"}
OUTCOMES = {"ok", "failed", "unavailable", "timeout", "budget"}
CATEGORIES = {"read_file", "search", "edit_file", "shell", "test", "git", "other"}
COUNT_FIELDS = {"wall_ms", "interventions", "retry_ordinal", "input_bytes", "output_bytes",
                "duration_ms", "files", "additions", "deletions", "patch_bytes", "visible_passed",
                "visible_total", "test_index"}

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def event(kind, source, started_at, duration_ms, data):
    if kind not in KINDS or source not in SOURCES:
        raise ValueError("invalid event kind/source")
    return {"schema_version": SCHEMA, "event_type": kind, "sequence": 0,
            "source": source, "started_at": started_at,
            "duration_ms": duration_ms, "data": data}

def encode(events):
    if len(events) > MAX_EVENTS:
        raise ValueError("telemetry too many events")
    raw = b""
    for i, item in enumerate(events, 1):
        item = {**item, "sequence": i}
        line = llm_canonical(item)
        if len(line) > 2048:
            raise ValueError("telemetry event exceeds limit")
        raw += line
    if len(raw) > LIMIT:
        raise ValueError("telemetry stream exceeds limit")
    return raw

def hash_bytes(raw):
    return sha256(raw).hexdigest()

def parse(raw, expected=None):
    if len(raw) > LIMIT:
        raise ValueError("telemetry stream too large")
    lines = raw.splitlines(keepends=True)
    if len(lines) > MAX_EVENTS:
        raise ValueError("too many events")
    result = []
    llm_events = []
    for i, line in enumerate(lines, 1):
        if len(line) > 2048 or not line.endswith(b"\n"):
            raise ValueError("invalid event line")
        x = json.loads(line)
        if (not isinstance(x, dict) or set(x) != ENVELOPE
                or x["schema_version"] != SCHEMA or type(x["sequence"]) is not int
                or x["sequence"] != i or x["event_type"] not in KINDS
                or x["source"] not in SOURCES or llm_canonical(x) != line):
            raise ValueError("invalid event envelope")
        if (not isinstance(x["started_at"], str) or len(x["started_at"]) > 40
                or not x["started_at"].endswith("Z")
                or type(x["duration_ms"]) is not int or not 0 <= x["duration_ms"] <= 3600000):
            raise ValueError("invalid event clock")
        data = x["data"]
        kind = x["event_type"]
        if not isinstance(data, dict) or not set(data).issubset(ALLOWED[kind]):
            raise ValueError("unexpected data fields")
        if kind == "llm":
            if set(data) != ALLOWED["llm"] or x["source"] != "provider_relay":
                raise ValueError("llm event missing fields/source")
            llm_events.append({"schema_version": "llm_request_v1",
                               "sequence": len(llm_events) + 1, **data})
        elif kind == "agent":
            if (x["source"] != "runner_clock" or data.get("phase") not in PHASES
                    or data.get("outcome") not in OUTCOMES):
                raise ValueError("bad agent phase")
        elif kind == "tool":
            if (x["source"] != "adapter_hook" or data.get("category") not in CATEGORIES
                    or data.get("outcome") not in OUTCOMES):
                raise ValueError("untrusted tool event")
        elif kind == "validation":
            if (x["source"] != "runner_clock" or data.get("phase") not in PHASES
                    or data.get("outcome") not in OUTCOMES):
                raise ValueError("bad validation event")
        elif kind == "code_change":
            if x["source"] != "source_patch" or data.get("source_boundary") not in {"accepted", "rejected", "unavailable"}:
                raise ValueError("bad source patch event")
        elif kind == "grader":
            if (x["source"] != "public_grader" or data.get("protocol") != "public_visible_v1"
                    or data.get("status") not in {"graded", "ungradeable"}):
                raise ValueError("bad grader event")
            if ("test_index" in data) != ("test_outcome" in data):
                raise ValueError("incomplete visible test identity")
            if "test_index" in data and data.get("test_outcome") not in {"passed", "failed", "error"}:
                raise ValueError("untrusted visible test outcome")
        for name, value in data.items():
            if name in COUNT_FIELDS and value is not None and (
                    type(value) is not int or not 0 <= value < 10**9):
                raise ValueError("invalid count")
            if name in {"termination", "revision", "receipt_sha256", "protocol"} and value is not None and (
                    not isinstance(value, str) or len(value) > 80 or
                    not all(c.isalnum() or c in "._:-" for c in value)):
                raise ValueError("untrusted scalar")
        result.append(x)
    # A retry shares its logical request ID, while each new logical request
    # begins at retry zero. Reject gaps and reordered upstream attempts.
    previous_logical, previous_retry = 0, -1
    for llm in llm_events:
        logical, retry = llm["logical_request"], llm["retry_ordinal"]
        if logical == previous_logical:
            if retry != previous_retry + 1:
                raise ValueError("nonconsecutive retry ordinal")
        elif logical == previous_logical + 1:
            if retry != 0:
                raise ValueError("new logical request must start at retry zero")
        else:
            raise ValueError("logical request discontinuity")
        previous_logical, previous_retry = logical, retry
    if expected:
        if expected.get("hash") and hash_bytes(raw) != expected["hash"]:
            raise ValueError("telemetry integrity mismatch")
        if expected.get("events") is not None and len(result) != expected["events"]:
            raise ValueError("telemetry event count mismatch")
        if expected.get("llm_attempts") is not None and len(llm_events) != expected["llm_attempts"]:
            raise ValueError("telemetry upstream count mismatch")
        if llm_events:
            old = b"".join(llm_canonical(x) for x in llm_events)
            validate_llm(old, {
                "upstream_requests": len(llm_events),
                "telemetry_sha256": hash_bytes(old),
                "run_id": expected["run_id"],
                "source_revision": expected["source_revision"],
                "provider": expected["provider"],
                "requested_model": expected["requested_model"],
            })
    return result

def llm_to_event(original):
    payload = {k: v for k, v in original.items() if k not in {"schema_version", "sequence"}}
    return event("llm", "provider_relay", original["started_at"],
                 original["latency_ms"], payload)

def patch_stats(raw):
    """Counts diff headers only; no source content or paths retained."""
    lines = raw.splitlines()
    files = sum(line.startswith(b"diff --git a/") for line in lines)
    adds = sum(line.startswith(b"+") and not line.startswith(b"+++") for line in lines)
    deletes = sum(line.startswith(b"-") and not line.startswith(b"---") for line in lines)
    return {"files": files, "additions": adds, "deletions": deletes,
            "patch_bytes": len(raw), "source_boundary": "accepted"}

def metrics(events):
    llm = [{**x["data"], "sequence": n + 1, "schema_version": "llm_request_v1"}
           for n, x in enumerate(x for x in events if x["event_type"] == "llm")]
    m = aggregate_llm(llm)
    tools = [x for x in events if x["event_type"] == "tool"]
    m["tool_instrumentation"] = "adapter_hook" if tools else "unavailable"
    m["observed_tool_calls"] = len(tools) if tools else None
    m["failed_tool_calls"] = sum(t["data"]["outcome"] != "ok" for t in tools) if tools else None
    m["p50_tool_latency_ms"] = None
    m["p95_tool_latency_ms"] = None
    if tools:
        delays = sorted(x["duration_ms"] for x in tools)
        def pct(p):
            n = (len(delays)-1)*p
            lo, hi = int(n), min(len(delays)-1, int(n)+1)
            return round(delays[lo] + (delays[hi]-delays[lo]) * (n-lo), 1)
        m["p50_tool_latency_ms"], m["p95_tool_latency_ms"] = pct(.5), pct(.95)
    m["llm_duration_sum_ms"] = sum(x["duration_ms"] for x in events if x["event_type"] == "llm")
    m["tool_duration_sum_ms"] = sum(x["duration_ms"] for x in tools) if tools else None
    m["validation_duration_sum_ms"] = sum(x["duration_ms"] for x in events if x["event_type"] == "validation")
    m["token_reporting_coverage"] = (sum(x["data"]["prompt_tokens"] is not None and x["data"]["completion_tokens"] is not None
                                           for x in events if x["event_type"] == "llm") / len(llm)) if llm else None
    m["coverage"] = {k: sum(x["event_type"] == k for x in events) for k in KINDS}
    patch = next((x["data"] for x in events if x["event_type"] == "code_change"), None)
    m["changed_files"] = patch["files"] if patch else None
    m["lines_added"] = patch["additions"] if patch else None
    m["lines_deleted"] = patch["deletions"] if patch else None
    m["patch_bytes"] = patch["patch_bytes"] if patch else None
    grader = next((x for x in events if x["event_type"] == "grader"), None)
    m["grader_duration_ms"] = grader["duration_ms"] if grader else None
    m["visible_passed"] = grader["data"].get("visible_passed") if grader else None
    m["visible_total"] = grader["data"].get("visible_total") if grader else None
    test_events = [x for x in events if x["event_type"] == "grader"
                   and "test_index" in x["data"]]
    m["test_outcome_coverage"] = (len(test_events) / m["visible_total"]
                                  if m["visible_total"] else None)
    m["visible_failed"] = sum(x["data"]["test_outcome"] == "failed" for x in test_events) if test_events else None
    m["visible_errors"] = sum(x["data"]["test_outcome"] == "error" for x in test_events) if test_events else None
    agent_events = [x for x in events if x["event_type"] == "agent"]
    execution = next((x for x in agent_events if x["data"].get("phase") == "execution"), None)
    m["agent_wall_ms"] = execution["duration_ms"] if execution else None
    m["agent_clean_completion"] = execution["data"].get("outcome") == "ok" if execution else None
    m["time_to_first_llm_ms"] = None
    if execution and llm:
        try:
            began = datetime.fromisoformat(execution["started_at"].replace("Z", "+00:00"))
            first = datetime.fromisoformat(next(x["started_at"] for x in events
                      if x["event_type"] == "llm").replace("Z", "+00:00"))
            elapsed = int((first - began).total_seconds() * 1000)
            if 0 <= elapsed <= 3600000:
                m["time_to_first_llm_ms"] = elapsed
        except (ValueError, StopIteration):
            pass
    m["time_to_first_change_ms"] = None  # patch receipt proves result, not edit timestamp
    m["tool_categories"] = ({category: sum(t["data"]["category"] == category for t in tools)
                             for category in CATEGORIES if any(t["data"]["category"] == category for t in tools)}
                            if tools else None)
    m["tool_calls_per_graded_task"] = (len(tools) if grader and grader["data"]["status"] == "graded" and tools
                                       else None)
    m["input_tokens_per_graded_task"] = (m["reported_input_tokens"] if grader and
                                        grader["data"]["status"] == "graded" else None)
    m["output_tokens_per_graded_task"] = (m["reported_output_tokens"] if grader and
                                         grader["data"]["status"] == "graded" else None)
    m["visible_passes_per_1000_reported_tokens"] = (
        round(1000 * m["visible_passed"] / m["reported_total_tokens"], 3)
        if m["visible_passed"] is not None and
        m["reported_total_tokens"] is not None and
        m["reported_total_tokens"] > 0 else None)
    # Compare this ratio only within identical public protocol/task cohorts.
    # Deliberately do not subtract overlapping phases from wall-clock time.
    return m
