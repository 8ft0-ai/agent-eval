"""Synthetic stock DSH tool roundtrip through the existing Agent Eval relay and sandbox.

No network provider, credentials, scoring, or changes to the frozen runner. The
only upstream implementation in this process is a deterministic SSE fixture.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
ROUTE = "benchmark-nvidia"
MARKER = "DEEPSEEK_SYNTHETIC_COMPLETE"
CALL_ID = "call_fixture_bash"
KEY = "synthetic-only"
REQUESTS = []
FIXTURE_ROOT = None
MODE = "legacy"
LONG_DELTAS = [{"content": "synthetic reasoning " * 64} for _ in range(128)]


def configure(agent, model, settings, prompt, task):
    assert agent == "deepseek" and model == MODEL and task is None
    return configure_native(agent, model, settings, prompt, task, max_tokens=512, idle_ms=10000)


def configure_native(agent, model, settings, prompt, task, *, max_tokens, idle_ms,
                     context_window=32768):
    assert agent == "deepseek"
    overlay = [
        {"id": "llm-deepseek", "disabled": True},
        {"id": "session-title-llm", "disabled": True},
        {"id": "agent-default-model", "config": {"provider": ROUTE, "model": model}},
        {"id": "llm-pi-ai", "config": {"providers": {ROUTE: {
            "apiKeyEnv": "OPENAI_API_KEY", "api": "openai-completions",
            "baseURL": "http://127.0.0.1:8017/v1",
            "retryPolicy": {"mode": "normal", "maxRetries": 0},
            "streamIdleTimeoutMs": idle_ms,
            "models": [{"id": model, "contextWindow": context_window, "maxTokens": max_tokens,
                        "input": ["text"], "reasoningEfforts": False}],
        }}}},
        {"id": "session-persistence-jsonl", "config": {
            "root": "/tmp/dsh-sessions", "compression": "none"}},
    ]
    (settings / "deepseek.json").write_text(json.dumps(overlay))
    env = {"PATH": "/cli/bin:/usr/bin:/bin", "HOME": "/tmp/home", "DSH_HOME": "/tmp/home/dsh",
           "LANG": "C.UTF-8", "CI": "true", "OPENAI_API_KEY": "local-relay",
           "BENCHMARK_AGENT": agent, "BENCHMARK_MODEL": model,
           "DSH_TELEMETRY_DISABLED": "1", "NARB_DISABLE_NATIVE_CACHE": "1"}
    return env, ["dsh", "--profile", "headless", "--patch", "/settings/deepseek.json",
                 "--json", "--approval-policy", "never",
                 * (["--add-dir", "/test-evidence"] if task is None else []), prompt]


class FakeResponse(io.BytesIO):
    status = 200

    def getheader(self, name, default=None):
        return "text/event-stream" if name.lower() == "content-type" else default


def sse(deltas, finish, seq, completion_tokens=3):
    chunks = []
    for delta in deltas + [{}]:
        chunks.append({"id": f"chatcmpl-fixture-{seq}", "object": "chat.completion.chunk",
                       "created": 1, "model": MODEL, "choices": [
                           {"index": 0, "delta": delta,
                            "finish_reason": finish if delta == {} else None}]})
    chunks.append({"id": f"chatcmpl-fixture-{seq}", "object": "chat.completion.chunk",
                   "created": 1, "model": MODEL, "choices": [],
                   "usage": {"prompt_tokens": 11, "completion_tokens": completion_tokens,
                              "total_tokens": 11 + completion_tokens}})
    return FakeResponse(b"".join(b"data: " + json.dumps(c).encode() + b"\n\n" for c in chunks)
                        + b"data: [DONE]\n\n")


def verify_tool_result(content, expected):
    """Pinned DSH renderResult omits success status; any extra marker fails."""
    if isinstance(content, list):
        assert len(content) == 1 and isinstance(content[0], dict)
        assert content[0].get("type") == "text"
        content = content[0].get("text")
    assert isinstance(content, str)
    # The fixture emits exactly one line via print; no stderr or status markers.
    assert content in (expected, expected + "\n"), "unexpected native tool result"


class FixtureConnection:
    """Intentionally no socket implementation or fallback."""

    def __init__(self, host, timeout):
        assert host == "integrate.api.nvidia.com"

    def request(self, method, path, raw, headers):
        assert method == "POST" and path == "/v1/chat/completions"
        assert headers["Authorization"] == "Bearer " + KEY
        body = json.loads(raw)
        assert body["model"] == MODEL and body["stream"] is True
        bound = body.get("max_tokens", body.get("max_completion_tokens", 0))
        assert 0 < bound <= (512 if MODE == "legacy" else 32768)
        REQUESTS.append(body)
        tool_index = 2 if MODE == "length" else 1
        assert len(REQUESTS) <= tool_index + 1, "additional request"
        if MODE == "length" and len(REQUESTS) == 1:
            self.response = sse([{"role": "assistant"}, *LONG_DELTAS], "length", 1, 20000)
            return
        if len(REQUESTS) == tool_index:
            tools = [t["function"] for t in body["tools"] if t["type"] == "function"]
            matches = [t for t in tools if t["name"].lower() == "bash"]
            assert len(matches) == 1, "stock Bash tool not exposed"
            tool = matches[0]
            assert {"command", "description"} <= set(tool["parameters"]["properties"])
            call = {"index": 0, "id": CALL_ID, "type": "function",
                    "function": {"name": tool["name"], "arguments": json.dumps({
                        "description": "Copy the synthetic identifier and run the fixture test",
                        "command": "cat input.txt > answer.txt && /settings/probe-check",
                    })}}
            deltas = LONG_DELTAS if MODE == "long" else []
            self.response = sse([{"role": "assistant"}, *deltas, {"tool_calls": [call]}],
                                "tool_calls", tool_index, 20000 if deltas else 3)
        else:
            history = body["messages"]
            calls = [c for m in history if m["role"] == "assistant" for c in m.get("tool_calls", [])]
            results = [m for m in history if m["role"] == "tool"]
            assert len(calls) == len(results) == 1
            assert calls[0]["id"] == results[0]["tool_call_id"] == CALL_ID
            proof = FIXTURE_ROOT / "test-evidence" / "result"
            expected = "SCREEN_TEST_PASS " + hashlib.sha256(
                (FIXTURE_ROOT / "task" / "input.txt").read_bytes()).hexdigest()
            # Check the actual model-visible result against the exact digest,
            # rather than accepting a substring or requiring a nonexistent
            # success marker. No raw tool result is printed.
            verify_tool_result(results[0]["content"], expected)
            assert proof.is_file() and not proof.is_symlink()
            assert proof.stat().st_nlink == 1
            assert proof.stat().st_size == len(expected)
            assert proof.read_bytes() == expected.encode()
            print("PASS: native tool output and pre-replay proof match", flush=True)
            self.response = sse([{"role": "assistant"}, {"content": MARKER}], "stop", tool_index + 1)

    def getresponse(self):
        return self.response

    def close(self):
        pass


def main():
    global FIXTURE_ROOT, MODE
    if sys.argv[1:] not in ([], ["--phase2-long"], ["--phase2-length"]):
        raise ValueError("unsupported offline qualification mode")
    MODE = {"--phase2-long": "long", "--phase2-length": "length"}.get(sys.argv[1] if sys.argv[1:] else "", "legacy")
    os.environ["PILOT_MODEL_PROFILE"] = "lightning"
    os.environ["SCREEN_AGENT"] = "deepseek"
    os.environ["SCREEN_PHASE"] = "probe" if MODE == "legacy" else "score"
    screen = runpy.run_path(str(ROOT / "scripts/hosted-screen.py"))
    # Replace only the isolated runner's name binding; never mutate http.client.
    scope = screen["run_agent"].__globals__
    scope["http"] = SimpleNamespace(client=SimpleNamespace(HTTPSConnection=FixtureConnection))
    scope["configure"] = configure
    if MODE != "legacy":
        from phase2.capacity import capacity_for, PHASE2_IDLE_SECONDS
        from phase2.release import ReportedBudget
        original = scope["run_agent"]
        def phase2_config(agent, model, settings, prompt, task, *, phase2=False):
            assert phase2 and task is None
            capacity = capacity_for(model)
            return configure_native(agent, model, settings, prompt, task,
                                    max_tokens=capacity["output_tokens"],
                                    context_window=capacity["context_tokens"],
                                    idle_ms=PHASE2_IDLE_SECONDS * 1000)
        scope["configure"] = phase2_config
        def phase2_run(*args, **kwargs):
            return original(*args, **kwargs, phase2_budget=ReportedBudget())
        scope["run_agent"] = phase2_run
    temp = Path(os.environ["RUNNER_TEMP"])
    evidence = temp / "evidence"
    evidence.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp, prefix="dsh-offline-") as d:
        FIXTURE_ROOT = Path(d)
        record = {}
        passed = screen["run_fixture"](Path(d), temp / "cli", "deepseek", "NVIDIA", KEY, evidence, record)
        if MODE == "length" and len(REQUESTS) == 1:
            assert not passed and not record["patch_correct"]
            assert record["phase2_terminal_finish_reason"] == "length"
            assert record.get("termination_reason") is None
            assert record["upstream_requests"] == 1
            print(json.dumps({"synthetic": True, "hosted_inference": 0,
                              "mode": MODE, "terminal_finish_reason": "length",
                              "agent_exit": record["agent_exit"], "patch_correct": False}))
            return
        assert passed, {k: record.get(k) for k in (
            "agent_exit", "agent_error", "clean_exit", "patch_correct", "in_scope",
            "agent_test_trace", "independent_test_exit", "upstream_requests")}
        expected = ["length", "tool_calls", "stop"] if MODE == "length" else ["tool_calls", "stop"]
        assert len(REQUESTS) == record["upstream_requests"] == len(expected)
        assert record["reported_models"] == [MODEL] and record["provider_statuses"] == [200] * len(expected)
        events = [json.loads(line) for line in (evidence / "telemetry.jsonl").read_text().splitlines()]
        assert len(events) == len(expected) and all(e["error"] is None and e["served_model"] == MODEL for e in events)
        completion = [3, 3] if MODE == "legacy" else ([20000, 3] if MODE == "long" else [20000, 3, 3])
        assert all(e["prompt_tokens"] == 11 and e["completion_tokens"] == n and e["total_tokens"] == 11+n
                   for e,n in zip(events,completion))
        assert [e["finish_reason"] for e in events] == expected
        if MODE != "legacy":
            assert record["phase2_capacity"]["output_tokens"] == 32768
            assert record["phase2_diagnostic_output"]["bytes_seen"] > 0
        print(json.dumps({"synthetic": True, "scored": False, "hosted_inference": 0,
                          "model": MODEL, "mode": MODE, "requests": len(expected), "tool_roundtrip": True,
                          "independent_fixture_test": True, "telemetry": "PASS"}))


if __name__ == "__main__":
    main()
