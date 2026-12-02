"""One bounded non-scored reachability check per fixed v11 NVIDIA route.

Uses the frozen scored relay transport, not an agent or benchmark task.
No output text, credentials, prompt contents or response bodies are retained.
"""
import argparse
from hashlib import sha256
import http.client
import json
import os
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

def verify_route(profile, events, run_id):
    from scripts.llm_telemetry import canonical, validate
    raw = b"".join(canonical(event) for event in events)
    requested = STANDING_MODELS[profile]
    if not 1 <= len(events) <= 3:
        raise RuntimeError("HOLD: route attempt bound or missing evidence")
    validate(raw, {"upstream_requests": len(events), "telemetry_sha256": sha256(raw).hexdigest(),
                   "run_id": run_id, "source_revision": RUNNER,
                   "provider": "NVIDIA", "requested_model": requested})
    if (any(e["logical_request"] != 1 or e["retry_ordinal"] != i
            for i, e in enumerate(events))
            or any(e["status"] not in (429, 503) or e["error"] != "http"
                   or e["served_model"] is not None for e in events[:-1])
            or events[-1]["status"] != 200 or events[-1]["error"] is not None):
        raise RuntimeError("HOLD: unrecovered or invalid route response")
    served = [events[-1]["served_model"]]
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

def probe(runner, profile, key, run_id):
    os.environ["PILOT_MODEL_PROFILE"] = profile
    os.environ["SCREEN_PHASE"] = "score"
    os.environ["GITHUB_SHA"] = RUNNER
    os.environ["GITHUB_RUN_ID"] = run_id
    scope = runpy.run_path(str(runner / "scripts/hosted-screen.py"))
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "relay"
        with scope["ProviderRelay"](path, "NVIDIA", key) as relay:
            relay.request_limit = 3
            if not relay.scored_paced or relay.request_spacing != 5.0:
                raise RuntimeError("HOLD: qualification transport pacing mismatch")
            thread = threading.Thread(target=relay.serve_forever, daemon=True)
            thread.start()
            connection = UnixHTTPConnection(path)
            try:
                body = json.dumps({"model": STANDING_MODELS[profile],
                                   "messages": [{"role": "user", "content": "Reply with OK."}],
                                   "max_tokens": 128, "stream": False})
                connection.request("POST", "/v1/chat/completions", body,
                                   {"Content-Type": "application/json"})
                response = connection.getresponse()
                response.read(2 * 1024 * 1024)
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()
                relay.stop_requested.set()
                relay.shutdown()
                thread.join()
            return list(relay.telemetry_events)

def run(runner, output):
    if not qualification_authorised():
        raise RuntimeError("HOLD: explicit first-attempt main qualification required")
    if (subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=runner,
                                 text=True, timeout=20).strip() != RUNNER
            or subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=runner,
                              capture_output=True, timeout=20).returncode):
        raise RuntimeError("HOLD: frozen runner checkout mismatch")
    key = os.environ.pop("PILOT_API_KEY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if not key or not run_id.isdecimal():
        raise RuntimeError("HOLD: missing qualification credential or run identity")
    output.mkdir(parents=True, exist_ok=False)
    for profile in m.MODELS:
        events = probe(runner, profile, key, run_id)
        # Bounded allowlisted relay events only, never response bodies.
        from scripts.llm_telemetry import canonical
        raw = b"".join(canonical(event) for event in events)
        (output / (profile + ".jsonl")).write_bytes(raw)
        result = {"profile": profile, "runner_revision": RUNNER, "run_id": run_id,
                  "requested_model": STANDING_MODELS[profile],
                  "statuses": [e["status"] for e in events],
                  "telemetry_sha256": sha256(raw).hexdigest(), "status": "HOLD"}
        try:
            result["identity_qualification"] = verify_route(profile, events, run_id)
            result["status"] = "qualified"
        finally:
            (output / (profile + ".json")).write_text(json.dumps(result, sort_keys=True) + "\n")
            print(profile, result["status"], result["statuses"], flush=True)
        # Conservative spacing across the independently instantiated routes.
        if profile != m.MODELS[-1]:
            time.sleep(5)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runner", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.runner.resolve(), args.output.resolve())
