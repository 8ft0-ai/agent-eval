"""Credential-free integration tests exercising the real Unix relay handler."""
import importlib.util
import json
import socket
import tempfile
import threading
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("hosted_screen", ROOT / "scripts/hosted-screen.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

class Response:
    def __init__(self, status=200, payload=b"{}", stream=None):
        self.status = status
        self.payload = payload
        self.lines = iter(stream or [])
        self.stream = stream is not None
    def getheader(self, key, default=None):
        if key == "Content-Type":
            return "text/event-stream" if self.stream else "application/json"
        return default
    def read(self, amount):
        return self.payload[:amount]
    def readline(self):
        return next(self.lines, b"")

class Connection:
    responses = []
    def __init__(self, *args, **kwargs):
        pass
    def request(self, method, url, body, headers):
        assert method == "POST"
    def getresponse(self):
        return self.responses.pop(0)
    def close(self):
        pass

class RelayTests(TestCase):
    def request(self, responses):
        Connection.responses = list(responses)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "relay.sock"
            with runner.ProviderRelay(path, "NVIDIA", "fake-key") as relay:
                relay.run_id = "42"
                relay.source_revision = "a" * 40
                thread = threading.Thread(target=relay.serve_forever, daemon=True)
                thread.start()
                body = json.dumps({"model": relay.model, "messages": []}).encode()
                with patch.object(runner.http.client, "HTTPSConnection", Connection):
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                        sock.settimeout(5)
                        sock.connect(str(path))
                        sock.sendall(b"POST /v1/chat/completions HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: "
                                     + str(len(body)).encode() + b"\r\n\r\n" + body)
                        while sock.recv(65536):
                            pass
                relay.shutdown()
                thread.join(timeout=5)
                return relay.telemetry_events, relay.statuses

    def test_http_retry_emits_two_provider_attempts(self):
        payload = json.dumps({"model":"nvidia/test","usage":{"prompt_tokens":5,
                              "completion_tokens":2,"total_tokens":7}}).encode()
        events, statuses = self.request([Response(429), Response(200, payload)])
        self.assertEqual(statuses, [429, 200])
        self.assertEqual([e["sequence"] for e in events], [1, 2])
        self.assertEqual([e["logical_request"] for e in events], [1, 1])
        self.assertEqual([e["retry_ordinal"] for e in events], [0, 1])
        self.assertEqual([e["error"] for e in events], ["http", None])
        self.assertIsNone(events[0]["prompt_tokens"])
        self.assertEqual(events[1]["prompt_tokens"], 5)

    def test_stream_usage_emitted_once(self):
        chunks = [
            b'data: {"model":"nvidia/test","choices":[{"delta":{"content":"secret"}}]}\n\n',
            b'data: {"model":"nvidia/test","usage":{"prompt_tokens":9,"completion_tokens":3,"total_tokens":12}}\n\n',
            b'data: [DONE]\n\n',
        ]
        events, statuses = self.request([Response(200, stream=chunks)])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["total_tokens"], 12)
        self.assertEqual(events[0]["status"], 200)
        self.assertIsNone(events[0]["error"])
        self.assertNotIn("secret", json.dumps(events))

    def test_stream_preserves_finish_and_model_after_usage_only_chunk(self):
        chunks = [
            b'data: {"model":"nvidia/test","choices":[{"delta":{"content":"secret"}}]}\n\n',
            b'data: {"model":"nvidia/test","choices":[{"finish_reason":"stop","delta":{}}]}\n\n',
            b'data: {"usage":{"prompt_tokens":29,"completion_tokens":7,"total_tokens":36},'
            b'"choices":[]}\n\n',
            b'data: [DONE]\n\n',
        ]
        events, statuses = self.request([Response(200, stream=chunks)])
        self.assertEqual(statuses, [200])
        self.assertEqual(events[0]["served_model"], "nvidia/test")
        self.assertEqual(events[0]["finish_reason"], "stop")
        self.assertEqual(events[0]["total_tokens"], 36)
        self.assertNotIn("secret", json.dumps(events))
        self.assertNotIn("delta", json.dumps(events))

    def test_stream_malformed_usage_does_not_erase_known_fields(self):
        chunks = [
            b'data: {"model":"nvidia/test","choices":[{"finish_reason":"tool_calls"}]}\n\n',
            b'data: {"usage":{"prompt_tokens":"sensitive","completion_tokens":null},'
            b'"choices":[]}\n\n',
            b'data: [DONE]\n\n',
        ]
        events, _ = self.request([Response(200, stream=chunks)])
        self.assertEqual(events[0]["finish_reason"], "tool_calls")
        self.assertIsNone(events[0]["prompt_tokens"])
        self.assertNotIn("sensitive", json.dumps(events))

    def test_missing_done_distinguished(self):
        events, _ = self.request([Response(200, stream=[b'data: {"model":"nvidia/test"}\n\n'])])
        self.assertEqual(events[0]["error"], "stream_incomplete")

if __name__ == "__main__":
    import unittest
    unittest.main()
