"""No-inference regression for the Codex/Claude bridge response timeout."""
import http.client
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "scripts" / "screen-protocol-bridge.py"
RUNNER = ROOT / "scripts" / "hosted-screen.py"


class BackendError(Exception):
    pass


class BridgeTimeoutTests(TestCase):
    def bridge(self):
        # Stub the pinned upstream translator; no provider traffic or credentials.
        with mock.patch.dict(sys.modules, {
            "nvidia_build_bridge": SimpleNamespace(_BackendError=BackendError)
        }):
            return runpy.run_path(str(BRIDGE), run_name="unit_test")

    def test_bridge_deadline_covers_two_maximum_ultra_cooldowns(self):
        bridge = self.bridge()
        relay = runpy.run_path(str(RUNNER))
        # Two server-directed 120s delays and three separate 90s upstream
        # inactivity windows; 600s bridge retains 90s bounded margin.
        maximum = (relay["MAX_TRANSIENT_RETRIES"] * relay["ULTRA_MAX_RETRY_WAIT_SECONDS"]
                   + (relay["MAX_TRANSIENT_RETRIES"] + 1)
                   * relay["ULTRA_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS"])
        self.assertEqual(maximum, 510)
        self.assertEqual(bridge["ULTRA_RELAY_RESPONSE_TIMEOUT_SECONDS"], 600)
        self.assertGreater(bridge["ULTRA_RELAY_RESPONSE_TIMEOUT_SECONDS"], maximum + 60)
        self.assertLess(bridge["ULTRA_RELAY_RESPONSE_TIMEOUT_SECONDS"],
                        relay["SCORED_CIRCUIT_BREAKER_SECONDS"])
        self.assertEqual(bridge["RELAY_RESPONSE_TIMEOUT_SECONDS"], 420)
        self.assertEqual(relay["transient_retry_delay"](429, None, 0, True), 30)
        self.assertEqual(relay["transient_retry_delay"](429, None, 1, True), 60)

    def test_bridge_chooses_600s_only_for_fixed_ultra_model(self):
        bridge = self.bridge()
        for model, expected in [
            (bridge["ULTRA_MODEL"], 600),
            ("nvidia/nemotron-3.5-lightning-30b-a3b", 420),
            ("minimaxai/minimax-m3.1-flash", 420),
        ]:
            with self.subTest(model=model):
                connection = mock.Mock()
                connection.getresponse.return_value = SimpleNamespace(
                    status=200, read=lambda _limit: b'{"ok":true}')
                with mock.patch.dict("os.environ", {"BENCHMARK_MODEL": model}):
                    with mock.patch.object(http.client, "HTTPConnection",
                                           return_value=connection) as constructor:
                        self.assertEqual(bridge["chat"]("unused", b"request"), b'{"ok":true}')
                constructor.assert_called_once_with("127.0.0.1", 8017, timeout=expected)
                connection.close.assert_called_once()

    def test_v11_scored_paced_bridge_covers_bounded_cooldowns_all_routes(self):
        bridge = self.bridge()
        for model in ("nvidia/nemotron-3.5-lightning-30b-a3b",
                      "nvidia/nemotron-3.5-super-vl-120b-a12b",
                      "nvidia/nemotron-3.5-bolt-e4b",
                      "minimaxai/minimax-m3.1-flash", bridge["ULTRA_MODEL"]):
            with self.subTest(model=model):
                connection = mock.Mock()
                connection.getresponse.return_value = SimpleNamespace(
                    status=200, read=lambda _limit: b'{"ok":true}')
                with mock.patch.dict("os.environ", {"BENCHMARK_MODEL": model,
                        "BENCHMARK_SCORED_RELAY_PACED": "1"}):
                    with mock.patch.object(http.client, "HTTPConnection",
                                           return_value=connection) as constructor:
                        self.assertEqual(bridge["chat"]("unused", b"request"), b'{"ok":true}')
                constructor.assert_called_once_with("127.0.0.1", 8017, timeout=600)
        self.assertGreater(600, 5 + 2 * 120 + 3 * 90)

    def test_bridge_uses_timeout_for_successful_relay_response(self):
        bridge = self.bridge()
        connection = mock.Mock()
        connection.getresponse.return_value = SimpleNamespace(
            status=200, read=lambda _max: b'{"ok":true}'
        )
        with mock.patch.object(http.client, "HTTPConnection",
                               return_value=connection) as constructor:
            self.assertEqual(bridge["chat"]("unused", b"request"), b'{"ok":true}')
        constructor.assert_called_once_with(
            "127.0.0.1", 8017, timeout=bridge["RELAY_RESPONSE_TIMEOUT_SECONDS"])
        connection.request.assert_called_once_with(
            "POST", "/v1/chat/completions", b"request",
            {"Content-Type": "application/json"})
        connection.close.assert_called_once()

    def test_429_429_200_survives_real_local_relay_and_reaches_bridge(self):
        # Exercise real HTTP loopback forwarding into ProviderRequest. Only
        # the HTTPS upstream is fake; no external networking or credentials.
        import json
        import threading
        from http.server import ThreadingHTTPServer

        relay = runpy.run_path(str(RUNNER), run_name="unit_test")
        model = "nvidia/nemotron-3-ultra-550b-a55b"
        payload = json.dumps({
            "id": "synthetic", "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"},
                         "finish_reason": "stop"}],
        }).encode()
        response_statuses = [429, 429, 200]
        requests = []
        sleeps = []
        upstream_socket_timeouts = []
        synthetic_delayed_headers = []

        class FakeUpstreamResponse:
            def __init__(self, status):
                self.status = status

            def getheader(self, key, default=None):
                if key == "Content-Type":
                    return "application/json"
                return default

            def read(self, _limit):
                return payload

        class FakeUpstreamConnection:
            def __init__(self, host, timeout):
                self.host, self.timeout = host, timeout
                upstream_socket_timeouts.append(timeout)

            def request(self, method, endpoint, body, headers):
                requests.append((method, endpoint, json.loads(body), headers))

            def getresponse(self):
                status = response_statuses.pop(0)
                if status == 200:
                    # Synthetic 40s response-header inactivity would have
                    # timed out under v8's 35s deadline, but fits v9's 90s.
                    synthetic_stall_seconds = 40
                    if self.timeout <= synthetic_stall_seconds:
                        raise TimeoutError("simulated_delayed_response_headers")
                    synthetic_delayed_headers.append(synthetic_stall_seconds)
                return FakeUpstreamResponse(status)

            def close(self):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), relay["ProviderRequest"])
        server.host = "integrate.api.nvidia.com"
        server.endpoint = "/v1/chat/completions"
        server.key = "synthetic-test-only"
        server.model = model
        server.statuses = []
        server.models = set()
        server.usage = []
        server.request_limit = 128
        server.local_budget_rejections = 0
        server.budget_exhausted = threading.Event()
        server.transient_retries = 0
        server.retry_wait_seconds = []
        server.transport_error_types = []
        server.logical_requests = 0
        server.telemetry_events = []
        server.run_id = "synthetic"
        server.source_revision = "a" * 40
        server.provider = "NVIDIA"
        server.ultra_paced = True
        server.scored_paced = False
        server.provider_hold = threading.Event()
        server.stop_requested = threading.Event()
        server.lightning_scored_timeout = False
        server.minimax_scored_timeout = False
        server.request_spacing = 0.0
        server.next_upstream_at = 0.0
        server.observe = lambda body: relay["ProviderRelay"].observe(server, body)

        real_http_connection = http.client.HTTPConnection

        def connect_relocated(host, port, timeout):
            self.assertEqual((host, port), ("127.0.0.1", 8017))
            return real_http_connection(host, server.server_address[1],
                                        timeout=timeout)

        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with mock.patch.object(http.client, "HTTPSConnection", FakeUpstreamConnection):
                with mock.patch.object(http.client, "HTTPConnection",
                                       side_effect=connect_relocated):
                    with mock.patch.object(relay["time"], "sleep",
                                           side_effect=sleeps.append):
                        forwarded = self.bridge()["chat"]("unused", json.dumps({
                            "model": model, "messages": [{"role": "user", "content": "ping"}]
                        }).encode())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

        self.assertEqual(forwarded, payload)
        self.assertEqual(response_statuses, [])
        self.assertEqual(len(requests), 3)
        self.assertEqual(upstream_socket_timeouts, [90, 90, 90])
        self.assertEqual(synthetic_delayed_headers, [40])
        self.assertTrue(all(item[2]["model"] == model for item in requests))
        self.assertEqual(sleeps, [30.0, 60.0])
        self.assertEqual(server.statuses, [429, 429, 200])
        self.assertEqual(server.logical_requests, 1)
        self.assertEqual(server.transient_retries, 2)
        self.assertEqual(server.retry_wait_seconds, [30.0, 60.0])
        self.assertEqual([event["status"] for event in server.telemetry_events],
                         [429, 429, 200])
        self.assertEqual([event["error"] for event in server.telemetry_events],
                         ["http", "http", None])
        self.assertEqual(server.transport_error_types, [])
        self.assertEqual(server.models, {model})
        self.assertFalse(server.budget_exhausted.is_set())

    def test_genuine_unrecovered_provider_error_remains_failure(self):
        bridge = self.bridge()
        connection = mock.Mock()
        connection.getresponse.return_value = SimpleNamespace(status=429)
        with mock.patch.object(http.client, "HTTPConnection", return_value=connection):
            with self.assertRaises(BackendError):
                bridge["chat"]("unused", b"request")
        connection.close.assert_called_once()
