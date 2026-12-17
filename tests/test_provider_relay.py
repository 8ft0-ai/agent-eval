"""Credential-free relay and budget regressions; never makes upstream calls."""
import io
import json
import os
import runpy
import sys
import threading
import tempfile
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "hosted-screen.py"
module = SimpleNamespace(**runpy.run_path(str(SCRIPT)))


class FakeResponse:
    def __init__(self, code, retry_after=None):
        self.status = code
        self.retry_after = retry_after

    def getheader(self, name, default=None):
        return (self.retry_after if name == "Retry-After"
                else "application/json" if name == "Content-Type" else default)

    def read(self, _size):
        return b'{"model":"minimaxai/minimax-m3.1-flash"}'

    def readline(self):
        return b""


class RelayTests(TestCase):
    def handler(self, statuses):
        body = json.dumps({"model": "minimaxai/minimax-m3.1-flash"}).encode()
        server = SimpleNamespace(
            host="integrate.api.nvidia.com", endpoint="/v1/chat/completions",
            key="test-key", model="minimaxai/minimax-m3.1-flash",
            statuses=[], request_limit=16, local_budget_rejections=0,
            budget_exhausted=threading.Event(), transient_retries=0,
            retry_wait_seconds=[], transport_error_types=[],
            logical_requests=0, telemetry_events=[], run_id="synthetic",
            ultra_paced=False, lightning_scored_timeout=False, minimax_scored_timeout=False,
            scored_paced=False, provider_hold=threading.Event(),
            stop_requested=threading.Event(),
            request_spacing=0.0, next_upstream_at=0.0,
            source_revision="a"*40, provider="NVIDIA",
            observe=mock.Mock(),
        )
        handler = object.__new__(module.ProviderRequest)
        handler.path = "/v1/chat/completions"
        handler.server = server
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        handler.wfile = io.BytesIO()
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler.end_headers = mock.Mock()
        handler.send_error = mock.Mock()

        queue = list(statuses)
        class Connection:
            def __init__(self, *args, **kwargs):
                pass
            def request(self, *args, **kwargs):
                pass
            def getresponse(self):
                return queue.pop(0)
            def close(self):
                pass
        return handler, Connection, queue

    def test_phase2_all_harnesses_use_documented_output_capacity(self):
        from scripts.phase2.capacity import CAPACITIES, PHASE2_IDLE_SECONDS
        for agent in ("pi", "cline", "opencode", "deepseek"):
            for model, (_, output) in CAPACITIES.items():
                with self.subTest(agent=agent, model=model):
                    handler, connection, _ = self.handler([FakeResponse(200)])
                    handler.server.model = model
                    handler.server.phase2_budget = SimpleNamespace(
                        reason=None, observe=mock.Mock(return_value=False))
                    body = {"model": model, "max_completion_tokens": 4096, "stream": True,
                            "messages": [{"role": "user", "content": "synthetic"}]}
                    raw = json.dumps(body).encode()
                    handler.headers = {"Content-Length": str(len(raw))}
                    handler.rfile = io.BytesIO(raw)
                    sent = []
                    idle = []

                    class Response(FakeResponse):
                        def getheader(self, name, default=None):
                            return "text/event-stream" if name.lower() == "content-type" else default

                        def __init__(self):
                            self.status = 200
                            payload = {"model": model, "choices": [{"finish_reason": "length"}],
                                       "usage": {"prompt_tokens": 100, "completion_tokens": 20000,
                                                 "total_tokens": 20100}}
                            self.lines = iter([b"data: " + json.dumps(payload).encode() + b"\n",
                                               b"data: [DONE]\n", b""])

                        def readline(self, _size=-1):
                            return next(self.lines)

                    class Connection(connection):
                        def __init__(self, _host, timeout):
                            idle.append(timeout)

                        def request(self, method, endpoint, raw, headers):
                            sent.append(json.loads(raw))

                        def getresponse(self):
                            return Response()

                    with mock.patch.dict(os.environ, {"SCREEN_AGENT": agent}), \
                         mock.patch.object(module.http.client, "HTTPSConnection", Connection):
                        handler.do_POST()
                    self.assertEqual(idle, [PHASE2_IDLE_SECONDS])
                    self.assertEqual(sent[0]["max_tokens"], output)
                    self.assertNotIn("max_completion_tokens", sent[0])
                    self.assertEqual(sent[0]["messages"], body["messages"])
                    self.assertEqual(sent[0]["model"], model)
                    self.assertEqual(handler.server.telemetry_events[0]["finish_reason"], "length")
                    self.assertEqual(handler.server.telemetry_events[0]["completion_tokens"], 20000)
                    self.assertFalse(handler.server.budget_exhausted.is_set())

    def test_phase2_large_wire_request_and_response_preserve_context_allowance(self):
        from scripts.phase2.capacity import transport_limits
        model="nvidia/nemotron-3.5-super-vl-120b-a12b"
        request_cap,response_cap=transport_limits(model)
        text="long context " * (1024*1024//len("long context ")+10000)
        body={"model":model,"max_tokens":2048,"stream":True,
              "messages":[{"role":"user","content":text}]}
        raw=json.dumps(body).encode()
        self.assertGreater(len(raw),1024*1024)
        self.assertLess(len(raw),request_cap)
        handler,connection,_=self.handler([])
        handler.server.model=model
        handler.server.phase2_budget=SimpleNamespace(reason=None,observe=mock.Mock(return_value=False))
        handler.headers={"Content-Length":str(len(raw))}
        handler.rfile=io.BytesIO(raw)
        # Stress the byte envelope separately from the synthetic usage count.
        content="reasoning " * 230000
        chunks=[
            {"model":model,"choices":[{"delta":{"reasoning_content":content}}]},
            {"model":model,"choices":[{"delta":{"tool_calls":[{"index":0,"id":"fixture","type":"function","function":{"name":"read","arguments":"{}"}}]},"finish_reason":"tool_calls"}]},
            {"model":model,"choices":[],"usage":{"prompt_tokens":100,"completion_tokens":1500,"total_tokens":1600}},
        ]
        wire=b"".join(b"data: "+json.dumps(c).encode()+b"\n\n" for c in chunks)+b"data: [DONE]\n\n"
        self.assertGreater(len(wire),2*1024*1024)
        self.assertLess(len(wire),response_cap)
        sent=[]
        class Response(io.BytesIO):
            status=200
            def getheader(self,name,default=None):
                return "text/event-stream" if name.lower()=="content-type" else default
        class Connection(connection):
            def request(self,method,endpoint,raw,headers):sent.append(json.loads(raw))
            def getresponse(self):return Response(wire)
        with mock.patch.dict(os.environ,{"SCREEN_AGENT":"deepseek"}), \
             mock.patch.object(module.http.client,"HTTPSConnection",Connection):
            handler.do_POST()
        self.assertEqual(sent[0]["max_tokens"],2048)
        self.assertEqual(sent[0]["messages"],body["messages"])
        self.assertEqual(handler.wfile.getvalue(),wire)
        self.assertEqual(handler.server.telemetry_events[0]["finish_reason"],"tool_calls")
        self.assertFalse(handler.server.budget_exhausted.is_set())

    def test_phase2_capacity_does_not_bypass_budget_or_identity_checks(self):
        from scripts.phase2.capacity import CAPACITIES
        model = next(iter(CAPACITIES))
        for body, reason, expected in (
            ({"model": model, "max_tokens": True, "stream": True}, None, 400),
            ({"model": "different", "max_tokens": 4096, "stream": True}, None, 400),
            ({"model": model, "max_tokens": 4096, "stream": False}, None, 400),
            ({"model": model, "max_tokens": 4096, "stream": True}, "token_cap_exceeded", 429),
        ):
            handler, _, _ = self.handler([])
            handler.server.model = model
            handler.server.phase2_budget = SimpleNamespace(reason=reason)
            raw = json.dumps(body).encode()
            handler.headers = {"Content-Length": str(len(raw))}
            handler.rfile = io.BytesIO(raw)
            with mock.patch.dict(os.environ, {"SCREEN_AGENT": "deepseek"}), \
                 mock.patch.object(module.http.client, "HTTPSConnection") as upstream:
                handler.do_POST()
            upstream.assert_not_called()
            handler.send_error.assert_called_once_with(expected)

    def test_phase2_model_metadata_and_legacy_deepseek_unchanged(self):
        from scripts.phase2.capacity import CAPACITIES, capacity_request
        for profile, model in (("lightning", "nvidia/nemotron-3.5-lightning-30b-a3b"),
                               ("ultra", "nvidia/nemotron-3-ultra-550b-a55b"),
                               ("super", "nvidia/nemotron-3.5-super-vl-120b-a12b")):
            context, output = CAPACITIES[model]
            with mock.patch.dict(os.environ, {"SCREEN_PHASE": "score", "PILOT_MODEL_PROFILE": profile}):
                scope = runpy.run_path(str(SCRIPT))
            for agent in ("pi", "opencode", "deepseek"):
                with tempfile.TemporaryDirectory() as folder:
                    settings = Path(folder)
                    env, _ = scope["configure"](agent, model, settings, "test", settings, phase2=True)
                    if agent == "pi":
                        item = json.loads((settings / "pi/models.json").read_text())["providers"]["screen"]["models"][0]
                        self.assertEqual((item["contextWindow"], item["maxTokens"]), (context, output))
                    elif agent == "opencode":
                        item = json.loads(env["OPENCODE_CONFIG_CONTENT"])["provider"]["pilot"]["models"][model]["limit"]
                        self.assertEqual((item["context"], item["output"]), (context, output))
                    else:
                        overlay = json.loads((settings / "deepseek.json").read_text())
                        item = overlay[3]["config"]["providers"]["benchmark-nvidia"]["models"][0]
                        self.assertEqual((item["contextWindow"], item["maxTokens"]), (context, output))
            with tempfile.TemporaryDirectory() as folder:
                settings = Path(folder)
                scope["configure"]("deepseek", model, settings, "test", settings)
                item = json.loads((settings / "deepseek.json").read_text())[3]["config"]["providers"]["benchmark-nvidia"]["models"][0]
                self.assertEqual((item["contextWindow"], item["maxTokens"]), (32768, 4096))
        lightning = next(iter(CAPACITIES))
        body = {"model": lightning, "reasoning_budget": 4096,
                "chat_template_kwargs": {"reasoning_budget": 4096, "enable_thinking": True}}
        result = capacity_request(body, lightning)
        self.assertEqual(result["reasoning_budget"], -1)
        self.assertEqual(result["chat_template_kwargs"]["reasoning_budget"], -1)
        self.assertEqual(body["chat_template_kwargs"]["reasoning_budget"], 4096)

    def test_429_retries_and_each_upstream_attempt_consumes_budget(self):
        handler, connection, queue = self.handler([
            FakeResponse(429, "0"), FakeResponse(503, "0"), FakeResponse(200)])
        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            with mock.patch.object(module.time, "sleep"):
                handler.do_POST()
        self.assertEqual(handler.server.statuses, [429, 503, 200])
        self.assertEqual(handler.server.transient_retries, 2)
        self.assertEqual(handler.server.retry_wait_seconds, [0.0, 0.0])
        self.assertEqual(handler.server.local_budget_rejections, 0)
        self.assertFalse(handler.server.budget_exhausted.is_set())
        self.assertEqual(len(queue), 0)
        handler.send_response.assert_called_once_with(200)

    def test_phase2_v3_retry_budget_does_not_latch_on_missing_error_usage(self):
        from scripts.phase2.release import ReportedBudget
        from scripts.phase2.capacity import CAPACITIES
        model=next(iter(CAPACITIES));cap=sum(CAPACITIES[model])
        class Response(FakeResponse):
            def read(self,_size):
                return (b'{"error":{"message":"synthetic retryable"}}' if self.status!=200
                        else json.dumps({"model":model,"choices":[{"finish_reason":"stop"}],
                              "usage":{"prompt_tokens":100,"completion_tokens":25,"total_tokens":125}}).encode())
        handler,connection,queue=self.handler([Response(429,"0"),Response(503,"0"),Response(200)])
        handler.server.model=model;handler.server.scored_paced=True
        handler.server.phase2_budget=ReportedBudget(16*cap,unknown_attempt_cap=cap)
        body=json.dumps({"model":model,"messages":[{"role":"user","content":"synthetic"}]}).encode()
        handler.headers={"Content-Length":str(len(body))};handler.rfile=io.BytesIO(body)
        with mock.patch.object(module.http.client,"HTTPSConnection",connection), \
             mock.patch.object(handler.server.stop_requested,"wait",return_value=False), \
             mock.patch.dict(os.environ,{"SCREEN_AGENT":"pi"}):
            handler.do_POST()
        self.assertEqual(handler.server.statuses,[429,503,200])
        self.assertEqual(handler.server.transient_retries,2)
        self.assertEqual(handler.server.phase2_budget.reserved_unknown,2*cap)
        self.assertEqual(handler.server.phase2_budget.total,125)
        self.assertEqual([x["total_tokens"] for x in handler.server.telemetry_events],[None,None,125])
        self.assertFalse(handler.server.budget_exhausted.is_set())
        self.assertFalse(handler.server.provider_hold.is_set())
        self.assertEqual(queue,[])
        handler.send_response.assert_called_once_with(200)

    def test_phase2_v4_retries_gateway_failures_and_preserves_missing_usage(self):
        from scripts.phase2.release import ReportedBudget,SERVICE_TRANSIENT_STATUSES
        from scripts.phase2.capacity import CAPACITIES
        model=next(iter(CAPACITIES));cap=sum(CAPACITIES[model])
        class Response(FakeResponse):
            def read(self,_size):
                return (b'{"error":{"message":"synthetic retryable"}}' if self.status!=200
                        else json.dumps({"model":model,"choices":[{"finish_reason":"stop"}],
                              "usage":{"prompt_tokens":100,"completion_tokens":25,"total_tokens":125}}).encode())
        handler,connection,queue=self.handler([Response(502,"0"),Response(504,"0"),Response(200)])
        handler.server.model=model;handler.server.scored_paced=True
        handler.server.phase2_budget=ReportedBudget(16*cap,unknown_attempt_cap=cap,transient_statuses=SERVICE_TRANSIENT_STATUSES)
        body=json.dumps({"model":model,"messages":[{"role":"user","content":"synthetic"}]}).encode()
        handler.headers={"Content-Length":str(len(body))};handler.rfile=io.BytesIO(body)
        with mock.patch.object(module.http.client,"HTTPSConnection",connection), \
             mock.patch.object(handler.server.stop_requested,"wait",return_value=False), \
             mock.patch.dict(os.environ,{"SCREEN_AGENT":"pi"}):
            handler.do_POST()
        self.assertEqual(handler.server.statuses,[502,504,200])
        self.assertEqual(handler.server.transient_retries,2)
        self.assertEqual(handler.server.phase2_budget.reserved_unknown,2*cap)
        self.assertEqual(handler.server.phase2_budget.total,125)
        self.assertEqual([x["total_tokens"] for x in handler.server.telemetry_events],[None,None,125])
        self.assertFalse(handler.server.budget_exhausted.is_set())
        self.assertFalse(handler.server.provider_hold.is_set())
        self.assertEqual(queue,[])
        handler.send_response.assert_called_once_with(200)

    def test_large_retry_after_is_respected_without_long_wait(self):
        handler, connection, queue = self.handler([FakeResponse(429, "120")])
        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            with mock.patch.object(module.time, "sleep") as sleep:
                handler.do_POST()
        sleep.assert_not_called()
        self.assertEqual(handler.server.statuses, [429])
        self.assertEqual(handler.server.transient_retries, 0)
        handler.send_response.assert_called_once_with(429)

    def test_http_date_retry_after_and_invalid_header(self):
        future = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=3))
        delay = module.transient_retry_delay(503, future, 0)
        self.assertIsNotNone(delay)
        self.assertGreaterEqual(delay, 0)
        self.assertLessEqual(delay, 3.5)
        self.assertIsNone(module.transient_retry_delay(429, "not-a-date", 0))
        self.assertIsNone(module.transient_retry_delay(429, "120", 0))
        self.assertIsNone(module.transient_retry_delay(400, None, 0))

    def test_no_retry_when_last_slot_is_used(self):
        handler, connection, queue = self.handler([FakeResponse(429, "0")])
        handler.server.statuses = [200] * 15
        handler.server.telemetry_events = [{}] * 15
        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            handler.do_POST()
        self.assertEqual(len(handler.server.statuses), 16)
        self.assertEqual(handler.server.transient_retries, 0)
        handler.send_response.assert_called_once_with(429)

    def test_reject_after_ceiling_sets_exhaustion_event_without_provider_hit(self):
        handler, connection, queue = self.handler([])
        handler.server.statuses = [200] * 16
        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            handler.do_POST()
        self.assertEqual(len(handler.server.statuses), 16)
        self.assertTrue(handler.server.budget_exhausted.is_set())
        self.assertEqual(handler.server.local_budget_rejections, 1)
        handler.send_error.assert_called_once_with(429)

    def test_candidate_v10_upstream_socket_policy_scoped_to_scored_lightning(self):
        self.assertEqual(module.UPSTREAM_SOCKET_TIMEOUT_SECONDS, 35)
        self.assertEqual(module.ULTRA_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS, 90)
        self.assertEqual(module.LIGHTNING_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS, 90)
        for phase, profile, expected in (
            ("score", "ultra", 90),
            ("score", "lightning", 90),
            ("score", "super", 35),
            ("score", "bolt", 35),
            ("score", "minimax", 35),
            ("diagnostic", "ultra", 35),
            ("diagnostic", "lightning", 35),
            ("probe", "ultra", 35),
            ("probe", "lightning", 35),
        ):
            with self.subTest(phase=phase, profile=profile):
                with mock.patch.dict(os.environ, {
                    "SCREEN_PHASE": phase, "PILOT_MODEL_PROFILE": profile
                }):
                    policy = runpy.run_path(str(SCRIPT))
                scored_lightning = phase == "score" and profile == "lightning"
                self.assertEqual(policy["upstream_socket_timeout"](
                    policy["ULTRA_PACED"], scored_lightning), expected)
                self.assertEqual(policy["SCORED_CIRCUIT_BREAKER_SECONDS"], 900)
                self.assertEqual(policy["SCORED_CIRCUIT_BREAKER_REQUESTS"], 128)

    def test_synthetic_40s_header_inactivity_succeeds_only_in_scored_ultra(self):
        seen = []
        class SlowHeaders:
            def __init__(self, _host, timeout):
                seen.append(timeout)
                self.timeout = timeout
            def request(self, *_args, **_kwargs):
                pass
            def getresponse(self):
                # No real waiting: mimic the socket's read-deadline behaviour
                # for 40s with no response headers.
                if self.timeout <= 40:
                    raise TimeoutError("simulated_40s_header_inactivity")
                return FakeResponse(200)
            def close(self):
                pass

        for paced, expected_status, error in (
            (False, None, "timeout"), (True, 200, None)
        ):
            handler, _, _ = self.handler([])
            handler.server.ultra_paced = paced
            with mock.patch.object(module.http.client, "HTTPSConnection", SlowHeaders):
                handler.do_POST()
            self.assertEqual(handler.server.statuses, [expected_status])
            self.assertEqual(handler.server.telemetry_events[0]["error"], error)
            self.assertEqual(handler.server.transient_retries, 0)
            self.assertEqual(handler.server.retry_wait_seconds, [])
            self.assertFalse(handler.server.budget_exhausted.is_set())
            if paced:
                self.assertEqual(handler.server.transport_error_types, [])
                handler.send_response.assert_called_once_with(200)
            else:
                self.assertEqual(handler.server.transport_error_types, ["TimeoutError"])
                handler.send_response.assert_not_called()
        self.assertEqual(seen, [35, 90])

    def test_candidate_v10_scored_lightning_accepts_40s_header_inactivity(self):
        timeouts = []
        class DelayedHeaders:
            def __init__(self, _host, timeout):
                timeouts.append(timeout)
                self.timeout = timeout
            def request(self, *_args, **_kwargs):
                pass
            def getresponse(self):
                if self.timeout <= 40:
                    raise TimeoutError("synthetic_40s_header_inactivity")
                return FakeResponse(200)
            def close(self):
                pass

        for scored_lightning, status, error in (
            (False, None, "timeout"), (True, 200, None)
        ):
            handler, _, _ = self.handler([])
            handler.server.lightning_scored_timeout = scored_lightning
            handler.server.ultra_paced = False
            with mock.patch.object(module.http.client, "HTTPSConnection", DelayedHeaders):
                handler.do_POST()
            self.assertEqual(handler.server.statuses, [status])
            self.assertEqual(handler.server.telemetry_events[0]["error"], error)
            self.assertEqual(handler.server.transient_retries, 0)
            self.assertEqual(handler.server.retry_wait_seconds, [])
            self.assertFalse(handler.server.budget_exhausted.is_set())
            if scored_lightning:
                handler.send_response.assert_called_once_with(200)
                self.assertEqual(handler.server.transport_error_types, [])
            else:
                handler.send_response.assert_not_called()
                self.assertEqual(handler.server.transport_error_types, ["TimeoutError"])
        self.assertEqual(timeouts, [35, 90])

    def test_candidate_v10_scored_lightning_90s_timeout_still_fails_closed(self):
        handler, _, _ = self.handler([])
        handler.server.lightning_scored_timeout = True
        observed = []
        class TimedOut:
            def __init__(self, _host, timeout):
                observed.append(timeout)
            def request(self, *_args, **_kwargs):
                pass
            def getresponse(self):
                raise TimeoutError("synthetic_90s_lightning_idle_timeout")
            def close(self):
                pass
        with mock.patch.object(module.http.client, "HTTPSConnection", TimedOut):
            handler.do_POST()
        self.assertEqual(observed, [90])
        self.assertEqual(handler.server.statuses, [None])
        self.assertEqual(handler.server.transport_error_types, ["TimeoutError"])
        self.assertEqual(handler.server.telemetry_events[0]["error"], "timeout")
        self.assertEqual(handler.server.transient_retries, 0)
        self.assertFalse(handler.server.budget_exhausted.is_set())
        handler.send_response.assert_not_called()

    def test_v12_scored_minimax_socket_policy_and_timeout_boundary(self):
        observed = []
        class DelayedHeaders:
            delay = 40
            def __init__(self, _host, timeout):
                self.timeout = timeout
                observed.append(timeout)
            def request(self, *_args, **_kwargs):
                pass
            def getresponse(self):
                if self.delay >= self.timeout:
                    raise TimeoutError("synthetic_header_inactivity")
                return FakeResponse(200)
            def close(self):
                pass
        for scored, delay, status, error in (
            (False, 40, None, "timeout"), (True, 40, 200, None),
            (True, 89, 200, None), (True, 90, None, "timeout"),
        ):
            handler, _, _ = self.handler([])
            handler.server.minimax_scored_timeout = scored
            DelayedHeaders.delay = delay
            with mock.patch.object(module.http.client, "HTTPSConnection", DelayedHeaders):
                handler.do_POST()
            self.assertEqual(handler.server.statuses, [status])
            self.assertEqual(handler.server.telemetry_events[0]["error"], error)
            self.assertEqual(handler.server.transient_retries, 0)
            self.assertFalse(handler.server.budget_exhausted.is_set())
        self.assertEqual(observed, [35, 90, 90, 90])

    def test_v9_real_90s_upstream_timeout_fails_closed_without_retry(self):
        handler, _, _ = self.handler([])
        handler.server.ultra_paced = True
        timeouts = []
        class TimedOut:
            def __init__(self, _host, timeout):
                timeouts.append(timeout)
            def request(self, *_args, **_kwargs):
                pass
            def getresponse(self):
                raise TimeoutError("synthetic_90s_upstream_read_timeout")
            def close(self):
                pass
        with mock.patch.object(module.http.client, "HTTPSConnection", TimedOut):
            handler.do_POST()
        self.assertEqual(timeouts, [90])
        self.assertEqual(handler.server.statuses, [None])
        self.assertEqual(handler.server.transport_error_types, ["TimeoutError"])
        self.assertEqual(handler.server.telemetry_events[0]["error"], "timeout")
        self.assertEqual(handler.server.transient_retries, 0)
        handler.send_response.assert_not_called()
        self.assertTrue(handler.close_connection)
        self.assertFalse(handler.server.budget_exhausted.is_set())

    def test_ultra_cooldown_is_bounded_and_recorded(self):
        handler, connection, _queue = self.handler([
            FakeResponse(429), FakeResponse(429, "45"), FakeResponse(200)])
        handler.server.ultra_paced = True
        handler.server.request_spacing = 5.0
        clock = [100.0]

        def advance(seconds):
            clock[0] += seconds

        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            with mock.patch.object(module.time, "monotonic", side_effect=lambda: clock[0]):
                with mock.patch.object(module.time, "sleep", side_effect=advance) as sleep:
                    handler.do_POST()
        self.assertEqual(handler.server.statuses, [429, 429, 200])
        self.assertEqual(handler.server.transient_retries, 2)
        self.assertEqual(handler.server.retry_wait_seconds, [30.0, 60.0])
        self.assertEqual([e["backoff_ms"] for e in handler.server.telemetry_events],
                         [30000, 60000, None])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [30.0, 60.0])
        handler.send_response.assert_called_once_with(200)

    def test_ultra_paces_separate_logical_requests(self):
        handler, connection, _queue = self.handler([FakeResponse(200), FakeResponse(200)])
        handler.server.ultra_paced = True
        handler.server.request_spacing = 5.0
        clock = [100.0]

        def advance(seconds):
            clock[0] += seconds

        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            with mock.patch.object(module.time, "monotonic", side_effect=lambda: clock[0]):
                with mock.patch.object(module.time, "sleep", side_effect=advance) as sleep:
                    handler.do_POST()
                    body = json.dumps({"model": handler.server.model}).encode()
                    handler.headers = {"Content-Length": str(len(body))}
                    handler.rfile = io.BytesIO(body)
                    handler.do_POST()
        self.assertEqual(handler.server.statuses, [200, 200])
        self.assertEqual([e["logical_request"] for e in handler.server.telemetry_events], [1, 2])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [5.0])

    def test_ultra_provider_retry_after_exceeding_ceiling_fails_closed(self):
        handler, connection, queue = self.handler([
            FakeResponse(429, "121"), FakeResponse(200)])
        handler.server.ultra_paced = True
        handler.server.request_spacing = 5.0
        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            with mock.patch.object(module.time, "sleep") as sleep:
                handler.do_POST()
        self.assertEqual(handler.server.statuses, [429])
        self.assertEqual(len(queue), 1)
        self.assertEqual(handler.server.transient_retries, 0)
        sleep.assert_not_called()
        handler.send_response.assert_called_once_with(429)

    def test_ultra_policy_is_score_only_and_other_profiles_unmodified(self):
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "score", "PILOT_MODEL_PROFILE": "ultra",
        }):
            scope = runpy.run_path(str(SCRIPT))
        self.assertTrue(scope["ULTRA_PACED"])
        self.assertEqual(scope["transient_retry_delay"](429, "0", 0, True), 30.0)
        self.assertEqual(scope["transient_retry_delay"](429, "0", 1, True), 60.0)
        self.assertEqual(scope["transient_retry_delay"](429, "90", 0, True), 90.0)
        self.assertIsNone(scope["transient_retry_delay"](429, "121", 0, True))
        self.assertEqual(scope["transient_retry_delay"](503, None, 0, True), 1.0)
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "score", "PILOT_MODEL_PROFILE": "lightning",
        }):
            self.assertFalse(runpy.run_path(str(SCRIPT))["ULTRA_PACED"])
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "diagnostic", "PILOT_MODEL_PROFILE": "ultra",
        }):
            self.assertFalse(runpy.run_path(str(SCRIPT))["ULTRA_PACED"])

    def test_v11_pacing_is_scored_nvidia_only_all_profiles(self):
        for phase, profile, paced in (
            *((phase, profile, phase == "score")
              for phase in ("score", "diagnostic", "probe")
              for profile in ("ultra", "lightning", "bolt", "super", "minimax")),
        ):
            with self.subTest(phase=phase, profile=profile):
                with mock.patch.dict(os.environ, {
                    "SCREEN_PHASE": phase, "PILOT_MODEL_PROFILE": profile
                }):
                    scope = runpy.run_path(str(SCRIPT))
                with tempfile.TemporaryDirectory() as directory:
                    with scope["ProviderRelay"](Path(directory) / "relay", "NVIDIA", "synthetic") as relay:
                        self.assertIs(relay.scored_paced, paced)
                        self.assertEqual(relay.request_spacing, 5.0 if paced else 0.0)
                        self.assertFalse(relay.provider_hold.is_set())
                        self.assertEqual(relay.request_limit, 128 if paced else scope["REQUEST_LIMIT"])
                        self.assertEqual(scope["upstream_socket_timeout"](
                            relay.ultra_paced, relay.lightning_scored_timeout, relay.minimax_scored_timeout),
                            90 if paced and profile in ("ultra", "lightning", "minimax") else 35)

    def test_v11_conservative_429_and_503_delays_respect_provider(self):
        for code in (429, 503):
            self.assertEqual(module.transient_retry_delay(code, None, 0, scored_paced=True), 30)
            self.assertEqual(module.transient_retry_delay(code, "0", 1, scored_paced=True), 60)
            self.assertEqual(module.transient_retry_delay(code, "90", 0, scored_paced=True), 90)
            self.assertIsNone(module.transient_retry_delay(code, "121", 0, scored_paced=True))
            self.assertIsNone(module.transient_retry_delay(code, "invalid", 0, scored_paced=True))
            self.assertIsNone(module.transient_retry_delay(code, None, 2, scored_paced=True))
        self.assertEqual(module.transient_retry_delay(429, None, 0), 1)
        self.assertIsNone(module.transient_retry_delay(401, None, 0, scored_paced=True))

    def test_v11_recovered_request_and_next_logical_are_paced(self):
        handler, connection, queue = self.handler([
            FakeResponse(429, "0"), FakeResponse(503, "45"),
            FakeResponse(200), FakeResponse(200)])
        handler.server.scored_paced = True
        handler.server.request_spacing = 5.0
        clock = [100.0]
        waits = []
        def wait(seconds):
            waits.append(seconds)
            clock[0] += seconds
            return False
        with (mock.patch.object(module.http.client, "HTTPSConnection", connection),
              mock.patch.object(module.time, "monotonic", side_effect=lambda: clock[0]),
              mock.patch.object(handler.server.stop_requested, "wait", side_effect=wait)):
            handler.do_POST()
            body = json.dumps({"model": handler.server.model}).encode()
            handler.rfile = io.BytesIO(body)
            handler.do_POST()
        self.assertEqual(handler.server.statuses, [429, 503, 200, 200])
        self.assertEqual(waits, [30.0, 60.0, 5.0])
        self.assertEqual(handler.server.retry_wait_seconds, [30.0, 60.0])
        self.assertFalse(handler.server.provider_hold.is_set())
        self.assertEqual([e["logical_request"] for e in handler.server.telemetry_events], [1, 1, 1, 2])
        self.assertEqual(queue, [])

    def test_v11_unrecovered_transient_latches_and_prevents_new_upstream_calls(self):
        for responses, expected in (
            ([FakeResponse(429), FakeResponse(429), FakeResponse(429)], [429, 429, 429]),
            ([FakeResponse(503, "121")], [503]),
            ([FakeResponse(429, "invalid")], [429]),
        ):
            with self.subTest(expected=expected):
                handler, connection, queue = self.handler(responses + [FakeResponse(200)])
                handler.server.scored_paced = True
                handler.server.request_spacing = 5.0
                clock = [100.0]
                def wait(seconds):
                    clock[0] += seconds
                    return False
                with (mock.patch.object(module.http.client, "HTTPSConnection", connection),
                      mock.patch.object(module.time, "monotonic", side_effect=lambda: clock[0]),
                      mock.patch.object(handler.server.stop_requested, "wait", side_effect=wait)):
                    handler.do_POST()
                    self.assertTrue(handler.server.provider_hold.is_set())
                    self.assertFalse(handler.server.budget_exhausted.is_set())
                    # A broken client repeatedly tries again. No new provider call.
                    for _ in range(20):
                        handler.do_POST()
                self.assertEqual(handler.server.statuses, expected)
                self.assertEqual(len(handler.server.telemetry_events), len(expected))
                self.assertEqual(handler.server.logical_requests, 1)
                self.assertEqual(len(queue), 1)
                self.assertEqual(handler.send_error.call_count, 20)
                handler.send_error.assert_called_with(503)

    def test_v11_shutdown_interrupts_retry_and_prevents_new_upstream_calls(self):
        handler, connection, queue = self.handler([FakeResponse(429), FakeResponse(200)])
        handler.server.scored_paced = True
        def interrupt(_seconds):
            handler.server.stop_requested.set()
            return True
        with (mock.patch.object(module.http.client, "HTTPSConnection", connection),
              mock.patch.object(handler.server.stop_requested, "wait", side_effect=interrupt)):
            handler.do_POST()
            handler.do_POST()
        self.assertEqual(handler.server.statuses, [429])
        self.assertEqual(len(handler.server.telemetry_events), 1)
        self.assertEqual(len(queue), 1)

    def test_v11_provider_hold_terminates_agent_without_budget_exhaustion(self):
        held = threading.Event()
        budget = threading.Event()
        timer = threading.Timer(0.1, held.set)
        timer.start()
        try:
            exit_code, _, reason = module.run_with_budget(
                [sys.executable, "-c", "import time;time.sleep(10)"],
                os.environ.copy(), budget, 4, provider_hold_event=held)
        finally:
            timer.join()
        self.assertEqual(exit_code, 126)
        self.assertEqual(reason, "provider_transient_exhausted")
        self.assertFalse(budget.is_set())

    def test_scored_limits_are_circuit_breakers_not_sixteen_step_budgets(self):
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "score", "PILOT_MODEL_PROFILE": "ultra",
        }):
            scope = runpy.run_path(str(SCRIPT))
        self.assertEqual(scope["REQUEST_LIMIT"], 128)
        self.assertEqual(scope["AGENT_STEP_LIMIT"], 128)
        self.assertEqual(scope["EXECUTION_POLICY"], "circuit_breakers_v1")
        env, _command = scope["configure"](
            "opencode", "nvidia/nemotron-3-ultra-550b-a55b",
            Path("."), "test prompt", Path("."))
        config = json.loads(env["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(config["agent"]["build"]["steps"], 128)

        # Previous internal 16-turn caps on Goose/mini distorted clean completion.
        with tempfile.TemporaryDirectory() as folder:
            settings = Path(folder)
            goose_env, _ = scope["configure"]("goose", "model", settings, "test", settings)
            self.assertEqual(goose_env["GOOSE_MAX_TURNS"], "128")
            _mini_env, _ = scope["configure"]("mini", "model", settings, "test", settings)
            self.assertEqual(json.loads((settings / "mini.yaml").read_text())["agent"]["step_limit"], 128)

    def test_scored_wallclock_is_900_seconds_and_probe_remains_90(self):
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "score", "PILOT_MODEL_PROFILE": "ultra",
        }):
            scope = runpy.run_path(str(SCRIPT))
        self.assertEqual(scope["SCORED_CIRCUIT_BREAKER_SECONDS"], 900)
        self.assertEqual(scope["REQUEST_LIMIT"], 128)
        self.assertEqual(scope["AGENT_STEP_LIMIT"], 128)
        source = SCRIPT.read_text()
        self.assertIn("SCORED_CIRCUIT_BREAKER_SECONDS if task else 90", source)
        self.assertNotIn("600 if task else 90", source)

    def test_v7_scored_receipts_declare_route_qualification_without_mutating_model(self):
        source = SCRIPT.read_text()
        self.assertIn('"model_identity_policy": "provider_route_alias_v1" if PHASE == "score"', source)
        self.assertIn('SCORED_CIRCUIT_BREAKER_SECONDS = 900', source)
        self.assertIn('SCORED_CIRCUIT_BREAKER_REQUESTS = 128', source)
        self.assertIn('SCORED_CIRCUIT_BREAKER_STEPS = 128', source)
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "score", "PILOT_MODEL_PROFILE": "super"
        }):
            scope = runpy.run_path(str(SCRIPT))
        self.assertEqual(scope["MODEL_PROFILES"]["super"]["NVIDIA"][2],
                         "nvidia/nemotron-3.5-super-vl-120b-a12b")
        self.assertEqual(scope["SCORED_CIRCUIT_BREAKER_SECONDS"], 900)

    def test_historical_diagnostics_remain_outside_new_cohort(self):
        with mock.patch.dict(os.environ, {
            "SCREEN_PHASE": "diagnostic", "PILOT_MODEL_PROFILE": "ultra",
        }):
            scope = runpy.run_path(str(SCRIPT))
        self.assertEqual(scope["REQUEST_LIMIT"], 18)
        self.assertEqual(scope["AGENT_STEP_LIMIT"], 16)

    def test_circuit_breaker_stops_at_128_not_on_the_sixteenth_request(self):
        handler, connection, queue = self.handler([FakeResponse(200)])
        handler.server.request_limit = 128
        handler.server.statuses = [200] * 127
        handler.server.telemetry_events = [{}] * 127
        with mock.patch.object(module.http.client, "HTTPSConnection", connection):
            handler.do_POST()
        self.assertEqual(len(handler.server.statuses), 128)
        self.assertFalse(handler.server.budget_exhausted.is_set())
        handler.do_POST()
        self.assertEqual(handler.server.local_budget_rejections, 1)
        self.assertTrue(handler.server.budget_exhausted.is_set())
        self.assertEqual(len(handler.server.statuses), 128)
        handler.send_error.assert_called_once_with(429)

    def test_process_group_stops_after_budget_event(self):
        event = threading.Event()
        ready = threading.Timer(0.1, event.set)
        ready.start()
        try:
            exit_code, _, reason = module.run_with_budget(
                [sys.executable, "-c", "import time;time.sleep(10)"],
                os.environ.copy(), event, 4)
        finally:
            ready.join()
        self.assertEqual(exit_code, 125)
        self.assertEqual(reason, "request_budget_exhausted")

    def test_timeout_remains_bounded(self):
        exit_code, _, reason = module.run_with_budget(
            [sys.executable, "-c", "import time;time.sleep(10)"],
            os.environ.copy(), threading.Event(), 0.2)
        self.assertEqual(exit_code, 124)
        self.assertEqual(reason, "agent_timeout")


if __name__ == "__main__":
    import unittest
    unittest.main()
