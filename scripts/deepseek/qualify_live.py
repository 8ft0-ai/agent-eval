"""Bounded stock-harness engineering fixture qualification, not a scored cohort."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
ROUTES = {
    "lightning": "nvidia/nemotron-3.5-lightning-30b-a3b",
    "ultra": "nvidia/nemotron-3-ultra-550b-a55b",
    "super": "nvidia/nemotron-3.5-super-vl-120b-a12b",
}
SUPER_ALIAS = "private/nvidia/nemotron-3.5-super-120b-a12b"
MAX_REQUESTS = 8
MAX_OUTPUT = 4096
AGENT_SECONDS = 240


def authorised():
    return all(os.environ.get(k) == v for k, v in {
        "GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
        "DEEPSEEK_LIVE_AUTHORISED": "true",
    }.items())


def allowed_models(profile):
    return {ROUTES[profile], SUPER_ALIAS} if profile == "super" else {ROUTES[profile]}


def check_request(body, model):
    if (not isinstance(body, dict) or body.get("model") != model
            or body.get("stream") is not True
            or {"models", "provider", "route"} & body.keys()):
        raise ValueError("request route or protocol")
    bounds = [body[k] for k in ("max_tokens", "max_completion_tokens") if k in body]
    if not bounds or any(type(n) is not int or not 0 < n <= MAX_OUTPUT for n in bounds):
        raise ValueError("request output limit")


def proof_matches(root):
    proof = root / "test-evidence" / "result"
    expected = b"SCREEN_TEST_PASS " + hashlib.sha256(
        (root / "task" / "input.txt").read_bytes()).hexdigest().encode()
    return (proof.is_file() and not proof.is_symlink()
            and proof.stat().st_nlink == 1 and proof.stat().st_size == len(expected)
            and proof.read_bytes() == expected)


def probe(profile, key, temp, destination):
    os.environ["PILOT_MODEL_PROFILE"] = profile
    os.environ["SCREEN_PHASE"] = "score"  # use existing scored route pacing/timeouts
    screen = runpy.run_path(str(ROOT / "scripts/hosted-screen.py"))
    scope = screen["run_agent"].__globals__
    native = runpy.run_path(str(ROOT / "scripts/deepseek/qualify_offline.py"))["configure_native"]
    expected = ROUTES[profile]
    if scope["ROUTES"]["NVIDIA"] != (
            "integrate.api.nvidia.com", "/v1/chat/completions", expected):
        raise RuntimeError("route mismatch")
    scope["PROMPT"] = scope["PROMPT"].replace("run probe-check", "run /settings/probe-check")
    scope["REQUEST_LIMIT"] = MAX_REQUESTS
    scope["MAX_TRANSIENT_RETRIES"] = 0
    scope["configure"] = lambda *args: native(*args, max_tokens=MAX_OUTPUT, idle_ms=100000)
    original_run = scope["run_with_budget"]
    scope["run_with_budget"] = lambda args, env, budget, timeout, **kw: original_run(
        args, env, budget, AGENT_SECONDS, **kw)
    original_agent = scope["run_agent"]
    pre_replay = False

    def checked_agent(root, *args):
        nonlocal pre_replay
        result = original_agent(root, *args)
        pre_replay = proof_matches(root)
        return result

    scope["run_agent"] = checked_agent
    transport = http.client.HTTPSConnection

    class BoundedConnection(transport):
        def __init__(self, host, timeout):
            if host != "integrate.api.nvidia.com":
                raise OSError("host denied")
            super().__init__(host, timeout=timeout)

        def request(self, method, url, body=None, headers=None, **kwargs):
            try:
                if method != "POST" or url != "/v1/chat/completions":
                    raise ValueError("endpoint")
                check_request(json.loads(body), expected)
            except (ValueError, TypeError) as exc:
                raise OSError("request rejected") from exc
            return super().request(method, url, body=body, headers=headers or {}, **kwargs)

        def getresponse(self):
            response = super().getresponse()
            if response.status == 200 and "text/event-stream" not in response.getheader("Content-Type", ""):
                response.close()
                raise OSError("nonstreaming response")
            return response

    # Local name binding only, as in the accepted offline probe.
    scope["http"] = SimpleNamespace(client=SimpleNamespace(HTTPSConnection=BoundedConnection))
    evidence = temp / "evidence"
    evidence.mkdir(exist_ok=True)
    raw_path = evidence / "telemetry.jsonl"
    raw_path.unlink(missing_ok=True)
    record = {}
    passed = False
    failure = None
    try:
        with tempfile.TemporaryDirectory(dir=temp, prefix="dsh-live-") as d:
            passed = screen["run_fixture"](Path(d), temp / "cli", "deepseek",
                                           "NVIDIA", key, evidence, record)
    except (OSError, ValueError, RuntimeError, AssertionError) as exc:
        failure = type(exc).__name__
    from llm_telemetry import validate, canonical, digest, aggregate
    events = []
    ledger_valid = False
    unknown_identity = False
    try:
        raw = raw_path.read_bytes()
        events = validate(raw, {
            "upstream_requests": record["upstream_requests"],
            "telemetry_sha256": digest(raw), "run_id": os.environ["GITHUB_RUN_ID"],
            "source_revision": os.environ["GITHUB_SHA"], "provider": "NVIDIA",
            "requested_model": expected})
        ledger_valid = True
    except (OSError, KeyError, ValueError, TypeError):
        failure = failure or "invalid_ledger"
    for event in events:
        if event["served_model"] is not None and event["served_model"] not in allowed_models(profile):
            unknown_identity = True
            event["served_model"] = None
    observed = {e["served_model"] for e in events}
    reported = set(record.get("reported_models", []))
    unknown_identity = unknown_identity or not reported <= allowed_models(profile)
    stream_ok = bool(events) and all(
        e["status"] == 200 and e["error"] is None and e["retry_ordinal"] == 0
        and e["sequence"] == e["logical_request"] and e["served_model"] in allowed_models(profile)
        for e in events)
    usage_complete = bool(events) and all(
        all(type(e[k]) is int for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
        and e["completion_tokens"] <= MAX_OUTPUT
        and e["total_tokens"] == e["prompt_tokens"] + e["completion_tokens"] for e in events)
    passed = bool(passed and pre_replay and ledger_valid and not unknown_identity
                  and stream_ok and usage_complete and 2 <= len(events) <= MAX_REQUESTS
                  and len(observed) == 1 and reported == observed and events[-1]["finish_reason"] == "stop"
                  and any(e["finish_reason"] == "tool_calls" for e in events[:-1]))
    destination.mkdir(parents=True, exist_ok=True)
    ledger = b"".join(canonical(e) for e in events)
    (destination / "telemetry.jsonl").write_bytes(ledger)
    receipt = {
        "profile": profile, "requested_model": expected, "served_models": sorted(
            m for m in observed if m is not None),
        "identity": "provider_route_alias_checkpoint_unverified" if SUPER_ALIAS in observed
                    else "provider_response_exact" if observed == {expected} else "unqualified",
        "passed": passed, "scored": False, "pre_replay_proof": pre_replay,
        "independent_test_exit": record.get("independent_test_exit"),
        "agent_exit": record.get("agent_exit"), "agent_duration_seconds": record.get("agent_duration_seconds"),
        "ledger_valid": ledger_valid, "unknown_identity": unknown_identity,
        "usage_complete": usage_complete, "failure": failure,
        "telemetry_sha256": digest(ledger), "metrics": aggregate(events),
        "request_limit": MAX_REQUESTS, "max_output_tokens": MAX_OUTPUT,
        "retries": 0, "paid_fallback": False, "cost_status": "unverified",
    }
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt), flush=True)
    return passed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=ROUTES, required=True)
    args = parser.parse_args()
    if not authorised():
        raise SystemExit("HOLD: manual first-attempt qualification authorisation required")
    key = os.environ.pop("PILOT_API_KEY", "")
    if not key:
        raise SystemExit("HOLD: selected NVIDIA credential not configured")
    temp = Path(os.environ["RUNNER_TEMP"])
    return 0 if probe(args.profile, key, temp,
                      temp / "deepseek-live-evidence" / args.profile) else 1


if __name__ == "__main__":
    raise SystemExit(main())
