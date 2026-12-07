"""Offline diagnostic safeguards and content-free observations."""
import http.client
import io
import ssl
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase, mock

from scripts import diagnose_minimax_engineering as d


def body(calls=2, result_ids=None):
    ids = ["SENSITIVE_CALL_"+str(i) for i in range(calls)]
    return json.dumps({"model":d.MODEL,"max_tokens":4096,"stream":False,
        "messages":[{"role":"user","content":"SENSITIVE_PROMPT"},
                    {"role":"assistant","reasoning_content":"SENSITIVE_REASONING",
                     "tool_calls":[{"id":i,"function":{"name":"bash","arguments":"SENSITIVE_ARGUMENT"}} for i in ids]}]+
                    [{"role":"tool","tool_call_id":i,"content":"SENSITIVE_RESULT"}
                     for i in (ids if result_ids is None else result_ids)],
        "tools":[{"type":"function","function":{"name":"bash"}}]})


class DiagnosticTests(TestCase):
    def test_shape_matched_and_content_free(self):
        for n in (1,2):
            shape = d.request_shape(body(n))
            self.assertIs(shape["shape_valid"],True)
            self.assertEqual(shape["latest_assistant_calls"],n)
            self.assertEqual(shape["matched_tool_results"],n)
            self.assertEqual(shape["unresolved_calls"],0)
            self.assertNotIn("SENSITIVE",json.dumps(shape))
        shape = d.request_shape(body(2,["SENSITIVE_CALL_0","SENSITIVE_CALL_0","OTHER"]))
        self.assertEqual((shape["matched_tool_results"],shape["duplicate_result_ids"],
                          shape["unmatched_results"],shape["unresolved_calls"]),(1,1,1,1))
        for raw in ("null","[]","{",json.dumps({"messages":[{"role":"assistant","tool_calls":[{"id":None}]}]})):
            self.assertEqual(d.request_shape(raw),{"shape_valid":False})

    def test_trace_failure_stages(self):
        class Base:
            fail = None
            def connect(self):
                if self.fail == "connect": raise TimeoutError()
            def request(self,*args,**kwargs):
                self.connect()
                if self.fail == "request_send": raise TimeoutError()
            def getresponse(self):
                if self.fail == "waiting_headers": raise TimeoutError()
                return object()
        for stage in ("connect","request_send","waiting_headers",None):
            traces = []
            connection = d.traced_connection(Base,traces)()
            connection.fail = stage
            try:
                connection.request("POST","/v1/chat/completions",body(),
                                   {"Authorization":"SENSITIVE_CREDENTIAL"})
                connection.getresponse()
            except TimeoutError:
                self.assertIsNotNone(stage)
            self.assertEqual(traces[0]["phase"],stage or "headers_received")
            self.assertNotIn("SENSITIVE",json.dumps(traces))
            self.assertEqual(traces[0]["sequence"],1)

    def test_real_stdlib_https_scoped_instrumentation(self):
        # Real Python HTTPS constructor, request, connect and response methods;
        # only the network socket and TLS handshake are replaced.
        original = http.client.HTTPSConnection
        traces = []
        scope = {"http": http}
        d.install_trace(scope, traces)
        self.assertIs(http.client.HTTPSConnection, original)
        connection = scope["http"].client.HTTPSConnection("example.invalid", timeout=90)
        self.assertIsInstance(connection, original)
        raw = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK"
        sock = mock.Mock()
        sock.makefile.return_value = io.BytesIO(raw)
        with (mock.patch.object(connection, "_create_connection", return_value=sock) as connect,
              mock.patch.object(ssl.SSLContext, "wrap_socket", return_value=sock)):
            try:
                connection.request("POST", "/v1/chat/completions", body(),
                                   {"Authorization":"SENSITIVE_CREDENTIAL"})
                response = connection.getresponse()
                self.assertEqual((response.status, response.read()), (200,b"OK"))
                connect.assert_called_once()
                self.assertEqual(traces[0]["phase"], "headers_received")
                self.assertEqual(traces[0]["matched_tool_results"], 2)
                self.assertNotIn("SENSITIVE", json.dumps(traces))
            finally:
                connection.close()
        self.assertIs(http.client.HTTPSConnection, original)
        # An independent real constructor still works in the same process.
        original("example.invalid", timeout=90).close()

    def test_real_stdlib_https_timeout_preserves_phase(self):
        traces = []
        scope = {"http": http}
        d.install_trace(scope, traces)
        sock = mock.Mock()
        sock.makefile.side_effect = TimeoutError("synthetic header timeout")
        connection = scope["http"].client.HTTPSConnection("example.invalid", timeout=90)
        with (mock.patch.object(connection, "_create_connection", return_value=sock),
              mock.patch.object(ssl.SSLContext, "wrap_socket", return_value=sock)):
            try:
                connection.request("POST", "/v1/chat/completions", body())
                with self.assertRaises(TimeoutError):
                    connection.getresponse()
                self.assertEqual(traces[0]["phase"], "waiting_headers")
            finally:
                connection.close()

    def test_empty_trace_is_not_aligned(self):
        result = d.assess("single", {}, [], [], False)
        self.assertFalse(result["trace_alignment"])
        self.assertEqual(result["status"], "HOLD")

    def test_qualification_requires_real_representative_turns(self):
        record = {"clean_exit":True,"agent_exit":0,"local_budget_rejections":0}
        def event(i,status=200,error=None):
            return {"sequence":i,"logical_request":i,"retry_ordinal":0,
                    "status":status,"error":error,"served_model":d.MODEL if status==200 else None}
        events = [event(i) for i in range(1,3)]
        traces = [{"sequence":i,**d.request_shape(body())} for i in range(1,3)]
        self.assertEqual(d.assess("multiple",record,events,traces,False)["status"],"qualified")
        for arm,rec,ev,tr,redacted in (
            ("single",record,events,traces,False),
            ("multiple",{**record,"clean_exit":False},events,traces,False),
            ("multiple",record,[events[0],event(2,None,"timeout")],traces,False),
            ("multiple",record,events,traces[:1],False),
            ("multiple",record,events,traces,True),
            ("multiple",record,events,[traces[0],{**traces[1],"unresolved_calls":1}],False)):
            self.assertEqual(d.assess(arm,rec,ev,tr,redacted)["status"],"HOLD")

    def test_fixture_identical_except_prompt(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            a,b = root/"a",root/"b"
            p1,p2 = d.fixture(a,"single"),d.fixture(b,"multiple")
            files = lambda p:{str(f.relative_to(p)):f.read_bytes() for f in p.rglob("*") if f.is_file()}
            self.assertEqual(files(a),files(b))
            self.assertNotEqual(p1,p2)
            self.assertIn("one tool call",p1)
            self.assertIn("two independent tool calls",p2)

    def test_no_authority_no_inference(self):
        with mock.patch.dict(os.environ,{},clear=True), mock.patch.object(d,"trial") as trial:
            with self.assertRaisesRegex(RuntimeError,"authority"):
                d.run(Path("/unused"),Path("/unused"))
            trial.assert_not_called()
