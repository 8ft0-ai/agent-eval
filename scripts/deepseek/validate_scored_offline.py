"""Exercise the stock harness and actual scored patch/grader path without inference."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace
from qualify_offline import sse, MODEL, KEY

ROOT = Path(__file__).resolve().parents[2]
TASK = "root_cause.relay_request_correlation_001"
CALL = "call_scored_offline"
MARKER = "DSH_SCORED_OFFLINE"
requests = []

class Connection:
    def __init__(self, host, timeout):
        assert host == "integrate.api.nvidia.com"

    def request(self, method, url, raw, headers):
        assert method == "POST" and url == "/v1/chat/completions"
        assert headers["Authorization"] == "Bearer " + KEY
        body = json.loads(raw)
        assert body["model"] == MODEL and body["stream"] is True
        assert 0 < body.get("max_tokens", body.get("max_completion_tokens", 0)) <= 4096
        requests.append(body)
        if len(requests) == 1:
            tool, = [t["function"]["name"] for t in body["tools"]
                     if t["type"] == "function" and t["function"]["name"].lower() == "bash"]
            call = {"index": 0, "id": CALL, "type": "function",
                    "function": {"name": tool, "arguments": json.dumps({
                        "description": "Apply deterministic synthetic source edit",
                        "command": "printf '\\n# DSH_SCORED_OFFLINE\\n' >> src/relay/registry.py && printf DSH_SCORED_OFFLINE",
                    })}}
            self.response = sse([{"role": "assistant"}, {"tool_calls": [call]}], "tool_calls", 1)
        elif len(requests) == 2:
            result, = [m for m in body["messages"] if m["role"] == "tool"]
            assert result["tool_call_id"] == CALL
            assert MARKER in json.dumps(result["content"])
            self.response = sse([{"role": "assistant"}, {"content": "Synthetic edit complete"}], "stop", 2)
        else:
            raise AssertionError("unexpected third request")

    def getresponse(self):
        return self.response

    def close(self):
        pass

def main():
    assert "PILOT_API_KEY" not in os.environ
    os.environ.update(SCREEN_AGENT="deepseek", SCREEN_PHASE="score",
                      PILOT_MODEL_PROFILE="lightning", SCREEN_TASK=TASK,
                      PILOT_PROVIDER="NVIDIA", PILOT_API_KEY=KEY)
    screen = runpy.run_path(str(ROOT / "scripts/hosted-screen.py"))
    scope = screen["main"].__globals__
    scope["http"] = SimpleNamespace(client=SimpleNamespace(HTTPSConnection=Connection))
    screen["main"]()  # deterministic comment is not a real task solution
    temp = Path(os.environ["RUNNER_TEMP"])
    evidence = temp / "evidence"
    receipt = json.loads((evidence / "run.json").read_text())
    assert receipt["agent"] == "deepseek" and receipt["task"] == TASK
    assert receipt["agent_exit"] == 0 and receipt["clean_exit"] and receipt["candidate"]
    assert receipt["upstream_requests"] == len(requests) == 2
    assert receipt["reported_models"] == [MODEL] and receipt["provider_statuses"] == [200, 200]
    patch = (evidence / "result.patch").read_bytes()
    assert b"+# DSH_SCORED_OFFLINE" in patch
    assert patch.count(b"diff --git ") == 1
    sys.path.insert(0, str(ROOT))
    from scripts.matrix110 import standalone as m
    telemetry = (evidence / "telemetry.jsonl").read_bytes()
    events = m.validate_telemetry(telemetry, {
        "run_id": receipt["run_id"], "source_revision": receipt["source_revision"],
        "provider": "NVIDIA", "requested_model": MODEL, "llm_attempts": 2,
        "hash": receipt["telemetry_sha256"], "events": receipt["telemetry_event_count"]})
    assert m.aggregate_telemetry(events)["reported_total_tokens"] == 28
    grade = temp / "offline-grade.json"
    subprocess.run([sys.executable, str(ROOT / "scripts/grading/public_grade.py"),
                    "--task", TASK, "--patch", str(evidence / "result.patch"),
                    "--output", str(grade)], check=True)
    g = json.loads(grade.read_text())
    assert m.verified_public_grade(g, TASK, hashlib.sha256(patch).hexdigest()) == "graded"
    print("PASS: stock scored adapter, native edit, exact patch, telemetry, frozen independent grade; hosted inference=0")

if __name__ == "__main__":
    main()
