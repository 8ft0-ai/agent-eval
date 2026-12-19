"""Run the entire local candidate collection path against synthetic HTTPS.

The mock replaces the only upstream HTTPS constructor in the trusted relay.
Actual pinned CLI, fixed-route relay, bwrap, source-only collection and raw
telemetry validation run unchanged. No real provider calls or scored attempts.
"""
import argparse
import json
from pathlib import Path
import tempfile
from unittest import mock

from scripts.phase2 import integration, release
from scripts.phase2b import local_candidate, local_ledger, plan

KEY = "offline-phase2b-synthetic-key"
MARKER = "phase2b-synthetic-collection-ok"
COMMAND = (
    'test -z "${NVIDIA_API_KEY:-}" && test -z "${PILOT_API_KEY:-}" && '
    'test ! -e /home/jan && test ! -e /data && '
    "printf '# offline synthetic qualification\\n' > phase2b_probe.py && "
    "echo " + MARKER
)


class Response:
    status = 200
    def __init__(self, payload):
        self.raw = json.dumps(payload).encode()

    def getheader(self, name, default=None):
        return "application/json" if name.lower() == "content-type" else default

    def read(self, _limit):
        return self.raw


def qualification(agent, profile, cli_root):
    cell = next(c for c in plan.plan()["cells"] if (c["agent"], c["model"]) == (agent, profile))
    requested = integration.ROUTES[profile]
    responses = []

    class FakeHTTPS:
        def __init__(self, host, **kwargs):
            assert host == "integrate.api.nvidia.com"
            assert kwargs["timeout"] > 0

        def request(self, method, endpoint, body, headers):
            assert method == "POST" and endpoint == "/v1/chat/completions"
            assert headers["Authorization"] == "Bearer " + KEY
            request = json.loads(body)
            assert request["model"] == requested
            assert request.get("max_tokens") == release.CAPACITIES[requested][1]
            assert len(responses) < 8
            tools = {t["function"]["name"]: t["function"] for t in request.get("tools", [])}
            results = [m.get("content", "") for m in request["messages"] if m.get("role") == "tool"]
            if not results:
                match = [name for name in tools if name == "Bash" or name.endswith("exec_command")]
                assert len(match) == 1, sorted(tools)
                tool = match[0]
                args = {"command": COMMAND} if tool == "Bash" else {"cmd": COMMAND}
                message = {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "call_synthetic_collection", "type": "function",
                    "function": {"name": tool, "arguments": json.dumps(args)}
                }]}
                finish = "tool_calls"
            else:
                assert any(MARKER in str(x) for x in results)
                message = {"role": "assistant", "content": "Synthetic collection complete."}
                finish = "stop"
            responses.append(finish)
            self.response = Response({
                "id": "chatcmpl-test-" + str(len(responses)), "object": "chat.completion",
                "model": requested,
                "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}
            })

        def getresponse(self):
            return self.response

        def close(self):
            pass

    config = {"runner_revision": "ac"*20, "arms": {
        local_candidate.arm_key(agent, profile): {
            "requested_model": requested, "served_model": requested}}}
    # Distinct synthetic identity and temporary ledger; never enter live release.
    ident = local_ledger.identity("12"*32, cell)
    with tempfile.TemporaryDirectory(prefix="ae2b-offline-") as tmp:
        base = Path(tmp)
        with mock.patch("http.client.HTTPSConnection", FakeHTTPS):
            result = local_candidate._candidate(ident, base, config, cli_root, KEY)
        run = json.loads((base / "run.json").read_bytes())
        summary = {"agent": agent, "model": profile, "status": result["status"],
                   "synthetic": True, "provider_inference": False,
                   "upstream_mock_requests": len(responses), "hold": result["hold"],
                   "patch": "result.patch" in result["artefacts"],
                   "telemetry": "telemetry.jsonl" in result["artefacts"],
                   "error": run.get("runner_error")}
        print(json.dumps(summary, sort_keys=True), flush=True)
        assert result["status"] == "candidate_ready_for_independent_grading", summary
        assert responses == ["tool_calls", "stop"]
        assert b"phase2b_probe.py" in (base / "result.patch").read_bytes()
        assert run["telemetry_metrics"]["reported_total_tokens"] == 220
        assert KEY.encode() not in (base / "result.patch").read_bytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli-root", required=True, type=Path)
    parser.add_argument("--agent", choices=("codex", "claude"), required=True)
    parser.add_argument("--profile", choices=("super", "ultra"), required=True)
    args = parser.parse_args()
    qualification(args.agent, args.profile, args.cli_root.resolve())


if __name__ == "__main__":
    main()
