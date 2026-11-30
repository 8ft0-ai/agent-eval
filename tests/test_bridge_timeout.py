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
        # Two server-directed 120s delays, three independent 35s upstream
        # HTTP timeouts, and scheduling margin must fit before bridge expiry.
        maximum = (relay["MAX_TRANSIENT_RETRIES"] * relay["ULTRA_MAX_RETRY_WAIT_SECONDS"]
                   + (relay["MAX_TRANSIENT_RETRIES"] + 1) * 35)
        self.assertGreater(bridge["RELAY_RESPONSE_TIMEOUT_SECONDS"], maximum + 10)
        self.assertLess(bridge["RELAY_RESPONSE_TIMEOUT_SECONDS"],
                        relay["SCORED_CIRCUIT_BREAKER_SECONDS"])
        self.assertEqual(relay["transient_retry_delay"](429, None, 0, True), 30)
        self.assertEqual(relay["transient_retry_delay"](429, None, 1, True), 60)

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

    def test_genuine_unrecovered_provider_error_remains_failure(self):
        bridge = self.bridge()
        connection = mock.Mock()
        connection.getresponse.return_value = SimpleNamespace(status=429)
        with mock.patch.object(http.client, "HTTPConnection", return_value=connection):
            with self.assertRaises(BackendError):
                bridge["chat"]("unused", b"request")
        connection.close.assert_called_once()
