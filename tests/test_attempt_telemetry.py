"""Unified telemetry regression tests; synthetic, credential-free."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from attempt_telemetry import event, encode, parse, metrics, patch_stats, hash_bytes, stamp, SCHEMA, llm_to_event

STAMP = "2026-11-29T01:00:00.000Z"
def fake(kind, source, duration, data):
    return event(kind, source, STAMP, duration, data)

class MixedEvents(unittest.TestCase):
    def test_overlapping_llm_lifecycle_and_tool(self):
        lifecycle = fake("agent", "runner_clock", 1000, {"phase":"execution","outcome":"ok"})
        tool = fake("tool", "adapter_hook", 120, {"category":"shell", "outcome":"failed",
                    "retry_ordinal":0, "input_bytes":3, "output_bytes":10})
        tool2 = fake("tool", "adapter_hook", 40, {"category":"test", "outcome":"ok",
                    "retry_ordinal":0, "input_bytes":5, "output_bytes":0})
        validation = fake("validation", "runner_clock", 60, {"phase":"public_checks","outcome":"ok"})
        events = [lifecycle, tool, tool2, validation]
        raw = encode(events)
        result = parse(raw, {"events":4,"llm_attempts":0,"hash":hash_bytes(raw)})
        m = metrics(result)
        self.assertEqual(m["observed_tool_calls"], 2)
        self.assertEqual(m["failed_tool_calls"], 1)
        self.assertEqual(m["p50_tool_latency_ms"], 80)
        self.assertEqual(m["p95_tool_latency_ms"], 116)
        self.assertEqual(m["tool_duration_sum_ms"], 160)
        self.assertEqual(m["validation_duration_sum_ms"], 60)

    def test_one_llm_provider_attempt_with_lifecycle(self):
        llm = {
            "schema_version":"llm_request_v1","run_id":"42",
            "source_revision":"a"*40,"provider":"NVIDIA",
            "requested_model":"nvidia/test","served_model":"nvidia/test",
            "logical_request":1,"sequence":1,"retry_ordinal":0,
            "started_at":STAMP,"latency_ms":250,"status":200,
            "error":None,"backoff_ms":None,"prompt_tokens":100,
            "completion_tokens":25,"total_tokens":125,
            "cached_tokens":None,"reasoning_tokens":None,
            "finish_reason":"stop","tool_calls":None,
        }
        raw = encode([fake("agent","runner_clock",1000,{"phase":"execution","outcome":"ok"}),
                      llm_to_event(llm)])
        verified = parse(raw, {"events":2,"llm_attempts":1,"hash":hash_bytes(raw),
                 "run_id":"42","source_revision":"a"*40,
                 "requested_model":"nvidia/test","provider":"NVIDIA"})
        result = metrics(verified)
        self.assertEqual(result["reported_input_tokens"],100)
        self.assertEqual(result["p50_latency_ms"],250)
        self.assertEqual(result["token_reporting_coverage"],1)

    def test_uninstrumented_tool_is_missing_not_zero(self):
        stream = encode([fake("agent", "runner_clock", 100, {"phase":"execution","outcome":"ok"})])
        m = metrics(parse(stream, {"events":1,"llm_attempts":0}))
        self.assertIsNone(m["observed_tool_calls"])
        self.assertIsNone(m["failed_tool_calls"])
        self.assertEqual(m["tool_instrumentation"], "unavailable")

    def test_no_command_or_secret_is_allowed(self):
        for payload in ({"phase":"execution","outcome":"ok","command":"cat $SECRET"},
                        {"phase":"execution","outcome":"ok","path":"/home/private"},
                        {"phase":"execution","outcome":"ok","stdout":"nvapi-secret"}):
            raw = encode([fake("agent","runner_clock",0,payload)])
            with self.assertRaises(ValueError):
                parse(raw)

    def test_patch_counts_without_paths(self):
        patch = (b"diff --git a/src/secret.py b/src/secret.py\n"
                 b"--- a/src/secret.py\n+++ b/src/secret.py\n@@ -1 +1 @@\n"
                 b"-password=before\n+password=after\n")
        result = patch_stats(patch)
        self.assertEqual((result["files"],result["additions"],result["deletions"]),(1,1,1))
        self.assertNotIn("password", str(result))
        self.assertNotIn("secret.py", str(result))

    def test_source_and_grader_schema(self):
        a = fake("code_change","source_patch",0,{"files":2,"additions":4,
                 "deletions":1,"patch_bytes":200,"source_boundary":"accepted"})
        b = fake("grader","public_grader",200,{"protocol":"public_visible_v1",
                 "status":"graded","visible_passed":6,"visible_total":7,
                 "revision":"a"*40,"receipt_sha256":"b"*64})
        c = fake("grader","public_grader",0,{"protocol":"public_visible_v1",
                 "status":"graded","test_index":1,"test_outcome":"failed"})
        raw = encode([a,b,c])
        self.assertEqual([x["event_type"] for x in parse(raw)],["code_change","grader","grader"])
        summary = metrics(parse(raw))
        self.assertEqual(summary["visible_failed"], 1)
        self.assertEqual(summary["test_outcome_coverage"], 1/7)
        with self.assertRaises(ValueError):
            parse(raw, {"hash":"0"*64})

    def test_deterministic_sequence_and_bounds(self):
        e = fake("agent","runner_clock",0,{"phase":"setup","outcome":"ok"})
        raw = encode([e,e])
        self.assertEqual([x["sequence"] for x in parse(raw)],[1,2])
        with self.assertRaises(ValueError):
            encode([e]*161)

if __name__ == "__main__":
    unittest.main()
