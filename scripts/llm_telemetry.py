"""Bounded, content-free LLM telemetry contract, version 1."""
import hashlib
import json
import math
from pathlib import Path
from statistics import median

SCHEMA = "llm_request_v1"
MAX_BYTES = 128 * 1024
MAX_EVENTS = 128
FIELDS = {"schema_version", "run_id", "source_revision", "provider", "requested_model",
          "served_model", "logical_request", "sequence", "retry_ordinal",
          "started_at", "latency_ms", "status", "error", "backoff_ms",
          "prompt_tokens", "completion_tokens", "total_tokens",
          "cached_tokens", "reasoning_tokens", "finish_reason", "tool_calls"}
COUNTS = ("prompt_tokens", "completion_tokens", "total_tokens",
          "cached_tokens", "reasoning_tokens")
ERRORS = {None, "transport", "timeout", "http", "stream_incomplete", "budget"}
FINISH = {None, "stop", "length", "tool_calls", "content_filter", "function_call"}

def safe_count(value):
    return value if type(value) is int and 0 <= value < 10**9 else None

def usage_fields(payload):
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    prompt = usage.get("prompt_tokens_details")
    completion = usage.get("completion_tokens_details")
    return {
        "prompt_tokens": safe_count(usage.get("prompt_tokens")),
        "completion_tokens": safe_count(usage.get("completion_tokens")),
        "total_tokens": safe_count(usage.get("total_tokens")),
        "cached_tokens": safe_count(prompt.get("cached_tokens")) if isinstance(prompt, dict) else None,
        "reasoning_tokens": safe_count(completion.get("reasoning_tokens")) if isinstance(completion, dict) else None,
    }

def completion_fields(payload):
    if not isinstance(payload, dict):
        return {"served_model": None, "finish_reason": None, "tool_calls": None,
                **{k: None for k in COUNTS}}
    model = payload.get("model")
    if not isinstance(model, str) or len(model) > 160 or not all(
            c.isalnum() or c in "._:/-" for c in model):
        model = None
    finish, calls = None, None
    choices = payload.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        choice = choices[0]
        raw_finish = choice.get("finish_reason")
        if isinstance(raw_finish, str) and raw_finish in FINISH:
            finish = raw_finish
        message = choice.get("message")
        if isinstance(message, dict) and isinstance(message.get("tool_calls"), list):
            calls = min(len(message["tool_calls"]), 100000)
    return {"served_model": model, "finish_reason": finish, "tool_calls": calls,
            **usage_fields(payload)}

def canonical(event):
    return (json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def validate(data, expected):
    if len(data) > MAX_BYTES:
        raise ValueError("telemetry_oversize")
    lines = data.splitlines(keepends=True)
    if len(lines) != expected["upstream_requests"] or len(lines) > MAX_EVENTS:
        raise ValueError("telemetry_count")
    events = []
    for number, line in enumerate(lines, 1):
        if len(line) > 2048 or not line.endswith(b"\n"):
            raise ValueError("telemetry_line")
        event = json.loads(line)
        if not isinstance(event, dict) or set(event) != FIELDS:
            raise ValueError("telemetry_fields")
        if canonical(event) != line:
            raise ValueError("telemetry_canonical")
        if (event["schema_version"] != SCHEMA or event["sequence"] != number
                or type(event["logical_request"]) is not int
                or event["logical_request"] < 1
                or type(event["retry_ordinal"]) is not int
                or not 0 <= event["retry_ordinal"] <= 2
                or not (event["error"] is None or isinstance(event["error"], str) and event["error"] in ERRORS)
                or not (event["finish_reason"] is None or isinstance(event["finish_reason"], str) and event["finish_reason"] in FINISH)):
            raise ValueError("telemetry_sequence_or_enum")
        for key in ("run_id", "source_revision", "provider", "requested_model"):
            if event[key] != expected[key]:
                raise ValueError("telemetry_identity_" + key)
        if event["status"] is not None and (type(event["status"]) is not int
                                            or not 100 <= event["status"] <= 599):
            raise ValueError("telemetry_status")
        if type(event["latency_ms"]) is not int or not 0 <= event["latency_ms"] <= 3600000:
            raise ValueError("telemetry_latency")
        if event["backoff_ms"] is not None and (
                type(event["backoff_ms"]) is not int or not 0 <= event["backoff_ms"] <= 120000):
            raise ValueError("telemetry_backoff")
        if any(v is not None and safe_count(v) is None for k, v in event.items() if k in COUNTS):
            raise ValueError("telemetry_tokens")
        if event["tool_calls"] is not None and safe_count(event["tool_calls"]) is None:
            raise ValueError("telemetry_tool_calls")
        if not isinstance(event["started_at"], str) or len(event["started_at"]) > 40 or not event["started_at"].endswith("Z"):
            raise ValueError("telemetry_timestamp")
        for key in ("requested_model", "served_model"):
            v = event[key]
            if v is not None and (not isinstance(v, str) or len(v) > 160 or not all(c.isalnum() or c in "._:/-" for c in v)):
                raise ValueError("telemetry_model")
        events.append(event)
    if digest(data) != expected["telemetry_sha256"]:
        raise ValueError("telemetry_sha256")
    return events

def aggregate(events):
    latencies = sorted(e["latency_ms"] for e in events)
    def percentile(p):
        if not latencies:
            return None
        at = (len(latencies) - 1) * p
        low, high = math.floor(at), math.ceil(at)
        return round(latencies[low] + (latencies[high] - latencies[low]) * (at - low), 1)
    def total(key):
        values = [e[key] for e in events]
        return sum(v for v in values if v is not None) if all(v is not None for v in values) else None
    failures = sum(e["error"] is not None or e["status"] is None or e["status"] >= 400 for e in events)
    successful = [e for e in events if e["status"] == 200 and e["error"] is None]
    def known(key, selected):
        values = [e[key] for e in selected if e[key] is not None]
        return sum(values) if values else None
    complete_successes = sum(
        e["prompt_tokens"] is not None and e["completion_tokens"] is not None
        for e in successful)
    return {"requests": len(events),
            "successful_responses": len(successful),
            "successful_response_token_coverage": (
                round(complete_successes / len(successful), 4) if successful else None),
            # Partial observations are useful without claiming full billed usage.
            "known_input_tokens": known("prompt_tokens", events),
            "known_output_tokens": known("completion_tokens", events),
            "known_total_tokens": known("total_tokens", events),
            "successful_input_tokens": known("prompt_tokens", successful),
            "successful_output_tokens": known("completion_tokens", successful),
            "successful_total_tokens": known("total_tokens", successful),
            "logical_requests": len({e["logical_request"] for e in events}),
            "retry_attempts": sum(e["retry_ordinal"] > 0 for e in events),
            "error_rate": round(failures / len(events), 4) if events else None,
            "p50_latency_ms": percentile(.5), "p95_latency_ms": percentile(.95),
            "reported_input_tokens": total("prompt_tokens"),
            "reported_output_tokens": total("completion_tokens"),
            "reported_total_tokens": total("total_tokens"),
            "observed_cost_usd": None, "estimated_cost_usd": None}
