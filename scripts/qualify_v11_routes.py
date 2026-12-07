"""One bounded non-scored reachability check per fixed v11 NVIDIA route.

Uses the frozen scored relay transport, not an agent or benchmark task.
No output text, credentials, prompt contents or response bodies are retained.
"""
import argparse
from hashlib import sha256
import http.client
import json
import os
import re
from pathlib import Path
import runpy
import socket
import subprocess
import tempfile
import threading
import time

from scripts.matrix110 import standalone as m
from scripts.matrix110.v10_reviewed_batch import STANDING_MODELS
from scripts.matrix110.v11_registration import RUNNER, TAG

class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=600)
        self.path = str(path)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)

# The frozen relay reads at most this many response bytes. Reject a body
# at the limit as potentially truncated; never retain the body itself.
MAX_COMPLETION_BYTES = 2 * 1024 * 1024


def allowed_models(profile):
    models = {STANDING_MODELS[profile]}
    if profile == "super":
        models.add(m.SUPER_SERVED_ALIAS)
    return models


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("non-finite JSON constant")


def completion_model(profile, status, raw):
    """Return only a known model ID for a valid bounded completion envelope.

    Text and reasoning are inspected in memory for structural validity only.
    Neither exact prompt compliance nor a capability score is required.
    """
    if status != 200 or not 0 < len(raw) < MAX_COMPLETION_BYTES:
        return None
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                             parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        return None
    if not isinstance(payload, dict) or payload.get("error") is not None:
        return None
    model = payload.get("model")
    if not isinstance(model, str) or model not in allowed_models(profile):
        return None
    choices = payload.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        return None
    choice = choices[0]
    if not isinstance(choice, dict) or choice.get("finish_reason") not in ("stop", "length"):
        return None
    message = choice.get("message")
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return None
    content = message.get("content")
    reasoning = message.get("reasoning_content")
    if (content is not None and not isinstance(content, str)
            or reasoning is not None and not isinstance(reasoning, str)
            or message.get("tool_calls") or message.get("function_call")
            or not any(isinstance(value, str) and value.strip()
                       for value in (content, reasoning))):
        return None
    return model


def _validated_ledger(profile, events, run_id, runner_revision=RUNNER):
    from scripts.llm_telemetry import canonical, validate
    if not isinstance(events, list) or not 1 <= len(events) <= 3:
        raise RuntimeError("HOLD: route attempt bound or missing evidence")
    try:
        raw = b"".join(canonical(event) for event in events)
        validated = validate(raw, {"upstream_requests": len(events),
            "telemetry_sha256": sha256(raw).hexdigest(), "run_id": run_id,
            "source_revision": runner_revision, "provider": "NVIDIA",
            "requested_model": STANDING_MODELS[profile]})
        # The generic validator only checks a suffix/length on timestamps.
        # Require the relay's exact UTC timestamp format before retaining it.
        if any(not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z",
                                e["started_at"]) for e in validated):
            raise ValueError("invalid timestamp")
    except (ValueError, TypeError, KeyError, RecursionError):
        raise RuntimeError("HOLD: invalid qualification ledger") from None
    return validated


def sanitised_ledger(profile, events, run_id, runner_revision=RUNNER):
    """Retain only schema-validated fields and fixed allowlisted model IDs.

    Invalid ledgers produce empty evidence, not raw data or exception details.
    A rejected model is replaced with null, never hashed or echoed separately.
    """
    try:
        validated = _validated_ledger(profile, events, run_id, runner_revision)
    except RuntimeError:
        return [], False
    safe = []
    redacted = False
    for event in validated:
        # All other fields are fixed provenance, bounded numbers, validated
        # timestamps or closed enums. The served identifier is provider text.
        item = dict(event)
        model = item["served_model"]
        if model is not None and model not in allowed_models(profile):
            item["served_model"] = None
            redacted = True
        safe.append(item)
    return safe, redacted


def verify_route(profile, events, run_id, validated_model, runner_revision=RUNNER):
    events = _validated_ledger(profile, events, run_id, runner_revision)
    requested = STANDING_MODELS[profile]
    if (any(e["logical_request"] != 1 or e["retry_ordinal"] != i
            for i, e in enumerate(events))
            or any(e["status"] not in (429, 503) or e["error"] != "http"
                   or e["served_model"] is not None for e in events[:-1])
            or events[-1]["status"] != 200 or events[-1]["error"] is not None):
        raise RuntimeError("HOLD: unrecovered or invalid route response")
    served = [events[-1]["served_model"]]
    if validated_model not in allowed_models(profile) or validated_model != served[0]:
        raise RuntimeError("HOLD: invalid or mismatched completion envelope")
    qualification = m.identity_qualification(TAG, profile, {
        "requested_model": requested, "reported_models": served,
        "model_identity_policy": "provider_route_alias_v1"})
    if qualification not in {"provider_response_exact",
                             "provider_route_alias_checkpoint_unverified"}:
        raise RuntimeError("HOLD: unqualified model route")
    return qualification

def qualification_authorised():
    return (os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("GITHUB_REF") == "refs/heads/main"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("V11_QUALIFICATION_AUTHORISED") == "true")

def probe(runner, profile, key, run_id, prompt="Reply with OK.", *, runner_revision=RUNNER):
    os.environ["PILOT_MODEL_PROFILE"] = profile
    os.environ["SCREEN_PHASE"] = "score"
    os.environ["GITHUB_SHA"] = runner_revision
    os.environ["GITHUB_RUN_ID"] = run_id
    scope = runpy.run_path(str(runner / "scripts/hosted-screen.py"))
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "relay"
        with scope["ProviderRelay"](path, "NVIDIA", key) as relay:
            relay.request_limit = 3
            if not relay.scored_paced or relay.request_spacing != 5.0:
                raise RuntimeError("HOLD: qualification transport pacing mismatch")
            if runner_revision != RUNNER and (profile != "minimax"
                    or not relay.minimax_scored_timeout
                    or scope["upstream_socket_timeout"](relay.ultra_paced,
                        relay.lightning_scored_timeout, relay.minimax_scored_timeout) != 90):
                raise RuntimeError("HOLD: v12 MiniMax timeout policy mismatch")
            thread = threading.Thread(target=relay.serve_forever, daemon=True)
            thread.start()
            connection = UnixHTTPConnection(path)
            validated_model = None
            try:
                body = json.dumps({"model": STANDING_MODELS[profile],
                                   "messages": [{"role": "user", "content": prompt}],
                                   "max_tokens": 128, "stream": False})
                connection.request("POST", "/v1/chat/completions", body,
                                   {"Content-Type": "application/json"})
                response = connection.getresponse()
                raw = response.read(MAX_COMPLETION_BYTES + 1)
                validated_model = completion_model(profile, response.status, raw)
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()
                relay.stop_requested.set()
                relay.shutdown()
                thread.join()
            return list(relay.telemetry_events), validated_model

def run(runner, output, *, minimax_capacity=False, v12_revision=None):
    if not qualification_authorised():
        raise RuntimeError("HOLD: explicit first-attempt main qualification required")
    runner_revision = RUNNER
    if v12_revision is not None:
        if (not minimax_capacity or not re.fullmatch(r"[0-9a-f]{40}", v12_revision)
                or v12_revision == RUNNER
                or subprocess.check_output(
                    ["git", "rev-parse", "refs/tags/standalone-public-v12"], cwd=runner,
                    text=True, timeout=20).strip() != v12_revision):
            raise RuntimeError("HOLD: invalid v12 MiniMax qualification revision")
        runner_revision = v12_revision
    if (subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=runner,
                                 text=True, timeout=20).strip() != runner_revision
            or subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=runner,
                              capture_output=True, timeout=20).returncode):
        raise RuntimeError("HOLD: frozen runner checkout mismatch")
    key = os.environ.pop("PILOT_API_KEY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if not key or not re.fullmatch(r"[0-9]{1,20}", run_id):
        raise RuntimeError("HOLD: missing qualification credential or run identity")
    output.mkdir(parents=True, exist_ok=False)
    # Reuse the established twelve-request diagnostic size, but use the
    # frozen scored relay, not a different direct HTTP transport. The result
    # is a bounded synthetic sample, never a scored candidate or restart gate.
    if minimax_capacity:
        short = "Reply with OK."
        medium = short + " " + ("Synthetic bounded capacity calibration text. "
                                "No repository or user data is included. ") * 180
        checks = [("minimax", f"minimax-{i:02}", short if i <= 6 else medium)
                  for i in range(1, 13)]
    else:
        checks = [(profile, profile, None) for profile in m.MODELS]
    for index, (profile, label, prompt) in enumerate(checks):
        if v12_revision is not None:
            events, validated_model = probe(runner, profile, key, run_id, prompt=prompt,
                                            runner_revision=runner_revision)
        else:
            events, validated_model = (probe(runner, profile, key, run_id, prompt=prompt)
                                       if minimax_capacity else probe(runner, profile, key, run_id))
        # Validate identity and completion on the original in-memory evidence;
        # sanitise independently before writing anything, even on failure.
        safe, redacted = sanitised_ledger(profile, events, run_id, runner_revision)
        from scripts.llm_telemetry import canonical
        raw = b"".join(canonical(event) for event in safe)
        result = {"profile": profile, "runner_revision": runner_revision, "run_id": run_id,
                  "requested_model": STANDING_MODELS[profile],
                  "statuses": [e["status"] for e in safe],
                  "telemetry_sha256": sha256(raw).hexdigest(), "status": "HOLD",
                  "ledger_validation": "valid" if safe else "invalid",
                  "unapproved_model_metadata_redacted": redacted,
                  "completion_validation": "valid" if validated_model in allowed_models(profile)
                                           else "invalid"}
        try:
            result["identity_qualification"] = verify_route(profile, events, run_id, validated_model, runner_revision)
            result["status"] = "qualified"
        except RuntimeError:
            result["rejection"] = ("invalid_ledger" if not safe else
                                   "unapproved_model_metadata" if redacted else
                                   "route_or_completion_unqualified")
            raise
        finally:
            (output / (label + ".jsonl")).write_bytes(raw)
            (output / (label + ".json")).write_text(json.dumps(result, sort_keys=True) + "\n")
            print(label, result["status"], result["statuses"], flush=True)
        # Conservative spacing across the independently instantiated routes.
        if index + 1 < len(checks):
            time.sleep(5)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runner", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--minimax-capacity", action="store_true",
                        help="Twelve serial non-scored MiniMax probes; stop on first unqualified route.")
    parser.add_argument("--v12-revision", help="Exact frozen v12 SHA; MiniMax capacity only.")
    args = parser.parse_args()
    run(args.runner.resolve(), args.output.resolve(), minimax_capacity=args.minimax_capacity,
        v12_revision=args.v12_revision)
