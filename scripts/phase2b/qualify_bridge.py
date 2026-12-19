"""Exercise pinned Codex/Claude adapters in the existing sandbox, no inference.

The only backend is a synthetic Unix socket. Do not pass a provider key.
Run on Nexus against locally installed, version/hash-verified CLI directories.
"""
import argparse
import importlib
import json
from pathlib import Path
import shutil
import socketserver
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler

from scripts.phase2 import integration

ROOT = Path(__file__).resolve().parents[2]
MARKER = "phase2b-synthetic-no-provider"
COMMAND = (
    'test -z "${PILOT_API_KEY:-}" && '
    'test ! -e /home/jan && test ! -e /data && '
    'cp input.txt output.txt && cat output.txt'
)


class MockBackend(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        try:
            assert self.path == "/v1/chat/completions"
            size = int(self.headers["Content-Length"])
            assert 0 < size <= 2_000_000
            request = json.loads(self.rfile.read(size))
            assert request["model"] == self.server.model
            tools = {t["function"]["name"]: t["function"] for t in request.get("tools", [])}
            results = [m.get("content", "") for m in request["messages"] if m.get("role") == "tool"]
            self.server.requests += 1
            if not results:
                match = [name for name in tools if name == "Bash" or name.endswith("exec_command")]
                assert len(match) == 1, sorted(tools)
                tool = match[0]
                args = {"command": COMMAND} if tool == "Bash" else {"cmd": COMMAND}
                message = {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "call_synthetic_1", "type": "function",
                    "function": {"name": tool, "arguments": json.dumps(args)}
                }]}
                finish = "tool_calls"
            else:
                assert any(MARKER in str(x) for x in results)
                self.server.tool_observed = True
                message = {"role": "assistant", "content": "Synthetic fixture complete."}
                finish = "stop"
            payload = json.dumps({
                "id": "chatcmpl-synthetic-" + str(self.server.requests),
                "object": "chat.completion", "model": self.server.model,
                "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except Exception as exc:
            self.server.errors.append(str(exc))
            self.send_error(400, "synthetic request failed")


class UnixBackend(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def qualify(agent, profile, cli):
    sys.path.insert(0, str(ROOT / "scripts"))
    screen = importlib.import_module("hosted-screen")
    model = integration.ROUTES[profile]
    cli = cli.resolve()
    assert (cli / "nvidia_build_bridge.py").is_file()
    assert (cli / "bin/socat").is_file()
    with tempfile.TemporaryDirectory(prefix="phase2b-bridge-") as tmp:
        base = Path(tmp)
        work, settings = base / "task", base / "settings"
        work.mkdir()
        settings.mkdir()
        (work / "input.txt").write_text(MARKER + "\n")
        shutil.copyfile(ROOT / "scripts/screen-launch.sh", settings / "launch.sh")
        shutil.copyfile(ROOT / "scripts/screen-protocol-bridge.py", settings / "start-bridge.py")
        env, command = screen.configure(
            agent, model, settings, "Copy input.txt to output.txt using a tool and finish.",
            work, phase2=True)
        env["BENCHMARK_SCORED_RELAY_PACED"] = "1"
        with UnixBackend(str(base / "upstream"), MockBackend) as server:
            server.model = model
            server.requests = 0
            server.errors = []
            server.tool_observed = False
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                args = screen.sandbox(work, cli, settings, "--ro-bind", str(base / "upstream"), "/upstream")
                code, output, termination = screen.run_with_budget(
                    args + ["/bin/sh", "/settings/launch.sh", *command], env,
                    threading.Event(), 45)
            finally:
                server.shutdown()
                thread.join()
            result = {
                "agent": agent, "profile": profile, "requested_model": model,
                "provider_inference": False, "exit": code, "termination": termination,
                "requests": server.requests, "tool_observed": server.tool_observed,
                "output_matches": (work / "output.txt").is_file() and
                                  (work / "output.txt").read_text() == MARKER + "\n",
                "backend_errors": server.errors,
            }
            if code != 0 or not result["output_matches"] or not server.tool_observed or server.errors:
                # Retain synthetic diagnostics only; no real keys or held-out source.
                result["diagnostic"] = output[-4000:].decode(errors="replace")
                print(json.dumps(result, sort_keys=True), flush=True)
                raise RuntimeError("synthetic adapter qualification failed")
            return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True, choices=("codex", "claude"))
    parser.add_argument("--profile", required=True, choices=("super", "ultra"))
    parser.add_argument("--cli", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(qualify(args.agent, args.profile, args.cli), sort_keys=True))


if __name__ == "__main__":
    main()
