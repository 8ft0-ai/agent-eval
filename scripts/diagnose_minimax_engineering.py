"""Non-scored v12 MiniMax engineering diagnostic.

Exercise the real pinned mini adapter in its frozen sandbox on two matched,
new synthetic engineering workloads. Trace only request shape and transport
phase, never prompts, tool arguments/IDs, response content or credentials.
No benchmark task, patch, grade, results publication or restart authority.
"""
import argparse
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import time
from types import SimpleNamespace

from scripts import llm_telemetry
from scripts.matrix110 import standalone as m
from scripts.matrix110 import v12_registration as reg
from scripts.matrix110 import v12_continuation as continuation
from scripts.matrix110 import v11_continuation as shared

BASELINE = "42f6406ac568835ffe4e6518450f8bab5b68c385"
HELD = "e58bb58145e7ef7b0a94eaf7"
MODEL = "minimaxai/minimax-m3.1-flash"
LIMIT = 16
ARMS = ("single", "multiple")
OUTPUT_FIELDS = ("run_id", "source_revision", "provider", "requested_model")


def preflight():
    paths = ("results/attempts", "results/patches", "results/telemetry", "reports")
    if (shared.git(m, "diff", "--name-status", BASELINE, "HEAD", "--", *paths)
            or shared.git(m, "status", "--porcelain", "--untracked-files=all", "--", *paths)):
        raise RuntimeError("HOLD: stopped cohort evidence changed")
    try:
        continuation.plan(m, max_cells=64)
    except RuntimeError as error:
        if str(error) != "HOLD: v11 operational quarantine second operational failure in frozen chunk: " + HELD:
            raise
    else:
        raise RuntimeError("HOLD: v12 breaker no longer latched")


def request_shape(body):
    """Measure structural facts only; discard all strings other than fixed keys."""
    invalid = {"shape_valid": False}
    if not isinstance(body, (str, bytes)) or not 0 < len(body) <= 1024 * 1024:
        return invalid
    try:
        value = json.loads(body)
        messages = value.get("messages")
        tools = value.get("tools", [])
        if (not isinstance(messages, list) or not isinstance(tools, list)
                or any(not isinstance(item, dict) for item in messages)):
            return invalid
        latest = -1
        for index, msg in enumerate(messages):
            if msg.get("role") == "assistant" and msg.get("tool_calls"):
                latest = index
        calls = messages[latest]["tool_calls"] if latest >= 0 else []
        if not isinstance(calls, list) or any(not isinstance(call, dict) for call in calls):
            return invalid
        ids = [call.get("id") for call in calls]
        following = [msg.get("tool_call_id") for msg in messages[latest+1:]
                     if msg.get("role") == "tool"] if latest >= 0 else []
        if any(not isinstance(item, str) or not item for item in ids + following):
            return invalid
        matched = set(ids).intersection(following)
        limit = value.get("max_tokens", value.get("max_completion_tokens"))
        return {"shape_valid": True,
                "body_bytes": len(body.encode("utf-8") if isinstance(body, str) else body),
                "message_count": len(messages), "tools_count": len(tools),
                "stream": value.get("stream") is True,
                "max_tokens": llm_telemetry.safe_count(limit),
                "latest_assistant_calls": len(ids),
                "following_tool_results": len(following),
                "matched_tool_results": len(matched),
                "duplicate_call_ids": len(ids) - len(set(ids)),
                "duplicate_result_ids": len(following) - len(set(following)),
                "unmatched_results": len(set(following) - set(ids)),
                "unresolved_calls": len(set(ids) - matched),
                "reasoning_present": latest >= 0 and bool(messages[latest].get("reasoning_content"))}
    except (ValueError, TypeError, AttributeError, UnicodeError, RecursionError):
        return invalid


def elapsed(start):
    return min(3600000, max(0, int((time.monotonic() - start) * 1000)))


def traced_connection(base, traces):
    """Observe host HTTP phases without changing the underlying transport."""
    class Traced(base):
        def request(self, method, url, body=None, headers=None, *, encode_chunked=False):
            self.trace = {"sequence": len(traces)+1, **request_shape(body),
                          "phase": "request_send", "connect_ms": None,
                          "request_ms": None, "headers_ms": None}
            traces.append(self.trace)
            start = time.monotonic()
            try:
                result = super().request(method, url, body, headers or {},
                                         encode_chunked=encode_chunked)
                self.trace["phase"] = "request_sent"
                return result
            finally:
                self.trace["request_ms"] = elapsed(start)

        def connect(self):
            self.trace["phase"] = "connect"
            start = time.monotonic()
            try:
                result = super().connect()
                self.trace["phase"] = "request_send"
                return result
            finally:
                self.trace["connect_ms"] = elapsed(start)

        def getresponse(self):
            self.trace["phase"] = "waiting_headers"
            start = time.monotonic()
            try:
                result = super().getresponse()
                self.trace["phase"] = "headers_received"
                return result
            finally:
                self.trace["headers_ms"] = elapsed(start)
    return Traced


def install_trace(runner_globals, traces):
    """Scope instrumentation to the frozen runner's own HTTP name binding.

    CPython 3.12 HTTPSConnection.__init__ uses super(HTTPSConnection, self)
    in the stdlib module. Replacing that module's class changes the meaning
    of super and breaks construction. Leave the stdlib untouched.
    """
    if runner_globals.get("http") is not http:
        raise RuntimeError("HOLD: unexpected frozen runner HTTP binding")
    runner_globals["http"] = SimpleNamespace(
        client=SimpleNamespace(HTTPSConnection=traced_connection(http.client.HTTPSConnection, traces)))


def fixture(work, arm):
    """Identical synthetic project and task; only inspection grouping differs."""
    for folder in ("src", "tests", "fixtures"):
        (work/folder).mkdir(parents=True)
    (work/"src/ledger.py").write_text(
        'def active_unique(records):\n'
        '    """Return active transactions, retaining the first occurrence of each ID."""\n'
        '    return list(records)\n')
    (work/"src/report.py").write_text(
        'from ledger import active_unique\n\n'
        'def totals(records):\n'
        '    """Return integer cents by currency, excluding cancelled transactions."""\n'
        '    result = {}\n'
        '    for row in active_unique(records):\n'
        '        currency = row["currency"]\n'
        '        result[currency] = result.get(currency, 0) + row["cents"]\n'
        '    return result\n')
    rows = [{"id": f"demo-{i//2:03}", "currency": ("AUD","EUR","USD")[i%3],
             "cents": 100+i*17, "cancelled": i%7 == 0,
             "description": f"Synthetic invoice line {i:03} for the sample ledger"}
            for i in range(80)]
    (work/"fixtures/records.json").write_text(json.dumps(rows, indent=2)+"\n")
    (work/"tests/test_report.py").write_text(
        'import json\nimport unittest\nfrom pathlib import Path\nfrom report import totals\n\n'
        'class ReportTests(unittest.TestCase):\n'
        '    def test_example(self):\n'
        '        rows = json.loads(Path("fixtures/records.json").read_text())\n'
        '        seen = set()\n        expected = {}\n'
        '        for row in rows:\n'
        '            if row["cancelled"] or row["id"] in seen:\n                continue\n'
        '            seen.add(row["id"])\n'
        '            currency = row["currency"]\n'
        '            expected[currency] = expected.get(currency, 0) + row["cents"]\n'
        '        self.assertEqual(totals(rows), expected)\n')
    if arm == "single":
        grouping = ("Use one tool call containing both file reads in each inspection turn. "
                    "Do not issue multiple tool calls in a single response.")
    else:
        grouping = ("Where supported, issue two independent tool calls in the same response "
                    "for each inspection turn, one per file. Do not combine the two reads.")
    return ("Repair this synthetic ledger report. First inspect src/ledger.py and src/report.py. "
            "In the next inspection turn inspect tests/test_report.py and fixtures/records.json. "
            + grouping + " Then fix active_unique so cancelled rows are excluded and the first "
            "non-cancelled occurrence of each ID is retained. Preserve the public totals API, "
            "integer cents, and input order; do not edit tests or fixtures. "
            "Run python3 -m unittest discover -s tests and submit when done.")


def safe_ledger(raw, run_id, count):
    if not 1 <= count <= LIMIT:
        raise ValueError("diagnostic request bound")
    events = llm_telemetry.validate(raw, {
        "upstream_requests": count, "telemetry_sha256": sha256(raw).hexdigest(),
        "run_id": run_id, "source_revision": reg.RUNNER, "provider": "NVIDIA",
        "requested_model": MODEL})
    if any(not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z",
                            event["started_at"]) for event in events):
        raise ValueError("diagnostic timestamp")
    redacted = False
    for event in events:
        if event["served_model"] not in (None, MODEL):
            event["served_model"] = None
            redacted = True
    return events, redacted


def assess(arm, record, events, traces, redacted):
    """Conservative transport qualification, not proof of coding correctness."""
    aligned = (bool(events) and len(traces) == len(events) and all(t["sequence"] == e["sequence"]
               and t.get("shape_valid") is True for t,e in zip(traces,events)))
    successful = [e for e in events if e["status"] == 200 and e["error"] is None
                  and e["served_model"] == MODEL]
    qualifying = set()
    for t,e in zip(traces,events):
        calls = t.get("latest_assistant_calls",0)
        if (e in successful and (calls == 1 if arm == "single" else calls >= 2)
                and t.get("following_tool_results") == calls
                and t.get("matched_tool_results") == calls
                and all(t.get(k) == 0 for k in ("duplicate_call_ids","duplicate_result_ids",
                                                "unmatched_results","unresolved_calls"))):
            qualifying.add(e["logical_request"])
    # Throttles may recover, but any missing/failed transport or non-exact
    # HTTP200 is a HOLD. Require at least two representative tool-result turns.
    recovered_only = all(
        (e["status"] == 200 and e["error"] is None and e["served_model"] == MODEL)
        or (e["status"] in (429,503) and e["error"] == "http"
            and e["served_model"] is None
            and e["retry_ordinal"] in (0,1)
            and type(e["backoff_ms"]) is int
            and (30000,60000)[e["retry_ordinal"]] <= e["backoff_ms"] <= 120000
            and any(s["logical_request"] == e["logical_request"]
                    and s["sequence"] > e["sequence"] for s in successful))
        for e in events)
    qualified = (aligned and not redacted and record.get("clean_exit") is True
                 and record.get("agent_exit") == 0
                 and record.get("termination_reason") is None
                 and record.get("local_budget_rejections") == 0
                 and len(qualifying) >= 2 and recovered_only)
    return {"arm": arm, "status": "qualified" if qualified else "HOLD",
            "submission": record.get("clean_exit") is True,
            "agent_exit": record.get("agent_exit"),
            "termination_reason": record.get("termination_reason"),
            "requests": len(events), "successful_exact_responses": len(successful),
            "transport_failures": sum(e["error"] in ("timeout","transport","stream_incomplete") for e in events),
            "representative_successful_turns": len(qualifying),
            "trace_alignment": aligned, "unapproved_model_metadata_redacted": redacted}


def trial(runner, cli, arm, key, run_id, output):
    scope = runpy.run_path(str(runner/"scripts/hosted-screen.py"))
    glob = scope["run_agent"].__globals__
    # More restrictive diagnostic-only limits; the scored runner stays frozen.
    glob["REQUEST_LIMIT"] = LIMIT
    glob["AGENT_STEP_LIMIT"] = LIMIT
    if (glob["ROUTES"]["NVIDIA"][2] != MODEL or not glob["SCORED_NVIDIA_PACED"]
            or glob["SCORED_CIRCUIT_BREAKER_SECONDS"] != 900
            or glob["upstream_socket_timeout"](False,False,True) != 90):
        raise RuntimeError("HOLD: diagnostic runner contract mismatch")
    traces, record = [], {}
    install_trace(glob, traces)
    old_temp = os.environ["RUNNER_TEMP"]
    events, redacted = [], False
    failure_stage = "execution"
    diagnostic_error = None
    try:
        with tempfile.TemporaryDirectory(prefix="engineering-diagnostic-",dir=old_temp) as directory:
            root = Path(directory)
            work, settings = root/"task", root/"settings"
            work.mkdir(); settings.mkdir(); (root/"evidence").mkdir()
            prompt = fixture(work,arm)
            os.environ["RUNNER_TEMP"] = directory
            try:
                scope["run_agent"](root,work,settings,cli,"mini","NVIDIA",key,record,prompt,work)
            finally:
                os.environ["RUNNER_TEMP"] = old_temp
            failure_stage = "ledger_validation"
            raw = (root/"evidence/telemetry.jsonl").read_bytes()
            events, redacted = safe_ledger(raw,run_id,record["upstream_requests"])
            if sha256(raw).hexdigest() != record.get("telemetry_sha256"):
                raise ValueError("diagnostic ledger receipt mismatch")
    except Exception:
        # Retain only a closed stage label, not exception text or agent output.
        diagnostic_error = failure_stage
        events = []
        record = {}
    finally:
        os.environ["RUNNER_TEMP"] = old_temp
    raw = b"".join(llm_telemetry.canonical(e) for e in events)
    trace_raw = (json.dumps(traces,sort_keys=True,separators=(",",":"))+"\n").encode()
    result = {**assess(arm,record,events,traces,redacted),
              "schema": "minimax_engineering_diagnostic_v1", "run_id": run_id,
              "runner_revision": reg.RUNNER, "agent": "mini", "agent_version": "2.4.6",
              "request_limit": LIMIT, "agent_limit_seconds": 900, "scored": False,
              "diagnostic_error": diagnostic_error,
              "telemetry_sha256": sha256(raw).hexdigest(), "trace_sha256": sha256(trace_raw).hexdigest()}
    (output/(arm+".jsonl")).write_bytes(raw)
    (output/(arm+".trace.json")).write_bytes(trace_raw)
    (output/(arm+".json")).write_text(json.dumps(result,sort_keys=True)+"\n")
    print(arm,result["status"],result["requests"],result["successful_exact_responses"],
          result["representative_successful_turns"],flush=True)
    return result["status"] == "qualified"


def run(runner, output):
    if not (os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("GITHUB_REF") == "refs/heads/main"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("ENGINEERING_DIAGNOSTIC_AUTHORISED") == "true"):
        raise RuntimeError("HOLD: explicit first-attempt diagnostic authority required")
    if (subprocess.check_output(["git","rev-parse","HEAD"],cwd=runner,text=True,timeout=20).strip() != reg.RUNNER
            or subprocess.run(["git","diff","--quiet","HEAD"],cwd=runner,timeout=20).returncode):
        raise RuntimeError("HOLD: frozen runner checkout mismatch")
    key = os.environ.pop("PILOT_API_KEY","")
    run_id = os.environ.get("GITHUB_RUN_ID","")
    if not key or not re.fullmatch(r"[0-9]{1,20}",run_id):
        raise RuntimeError("HOLD: missing diagnostic credential or run identity")
    os.environ.update(PILOT_MODEL_PROFILE="minimax",SCREEN_PHASE="score",GITHUB_SHA=reg.RUNNER)
    output.mkdir(parents=True,exist_ok=False)
    cli = Path(os.environ["RUNNER_TEMP"])/"cli"
    outcomes = []
    for arm in ARMS:
        if outcomes:
            time.sleep(5)
        outcomes.append(trial(runner,cli,arm,key,run_id,output))
    if not all(outcomes):
        raise RuntimeError("HOLD: representative engineering diagnostic not qualified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight",action="store_true")
    parser.add_argument("--runner",type=Path)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    if args.preflight:
        preflight()
        print("PASS: original 368 attempts and v12 circuit breaker preserved")
    elif args.runner and args.output:
        run(args.runner.resolve(),args.output.resolve())
    else:
        parser.error("require preflight or runner and output")
