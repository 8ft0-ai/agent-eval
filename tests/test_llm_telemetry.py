"""Offline contract tests: no credentials or provider access required."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from llm_telemetry import (SCHEMA, FIELDS, canonical, digest, validate, aggregate,
                           completion_fields, MAX_BYTES)

def event(sequence=1, logical=1, retry=0, status=200, latency=100, **fields):
    value = {k: None for k in FIELDS}
    value.update(schema_version=SCHEMA, run_id="42", source_revision="a" * 40,
                 provider="NVIDIA", requested_model="nvidia/test",
                 logical_request=logical, sequence=sequence, retry_ordinal=retry,
                 started_at="2026-11-29T00:00:00.000Z",
                 latency_ms=latency, status=status, error=None)
    value.update(fields)
    return value

def receipt(data, count):
    return dict(run_id="42", source_revision="a"*40, provider="NVIDIA",
                requested_model="nvidia/test", upstream_requests=count,
                telemetry_sha256=digest(data))

class TelemetryTests(unittest.TestCase):
    def test_success_and_aggregation(self):
        events = [
            event(prompt_tokens=10, completion_tokens=5, total_tokens=15, latency=100),
            event(2, 2, status=429, error="http", latency=200, backoff_ms=1000),
            event(3, 2, retry=1, status=200, latency=300,
                  prompt_tokens=20, completion_tokens=10, total_tokens=30),
        ]
        data = b"".join(map(canonical, events))
        self.assertEqual(validate(data, receipt(data, 3)), events)
        metrics = aggregate(events)
        self.assertEqual(metrics["retry_attempts"], 1)
        self.assertEqual(metrics["logical_requests"], 2)
        self.assertEqual(metrics["p50_latency_ms"], 200)
        self.assertEqual(metrics["p95_latency_ms"], 290)
        self.assertEqual(metrics["reported_input_tokens"], None)
        self.assertEqual(metrics["known_input_tokens"], 30)
        self.assertEqual(metrics["known_output_tokens"], 15)
        self.assertEqual(metrics["known_total_tokens"], 45)
        self.assertEqual(metrics["successful_responses"], 2)
        self.assertEqual(metrics["successful_response_token_coverage"], 1.0)
        self.assertEqual(metrics["successful_input_tokens"], 30)
        self.assertEqual(metrics["error_rate"], .3333)

    def test_success_usage_gap_remains_explicit_and_no_invented_zero(self):
        rows = [
            event(prompt_tokens=10, completion_tokens=3, total_tokens=13),
            event(2, 2, status=200, prompt_tokens=None, completion_tokens=None),
            event(3, 3, status=503, error="http"),
        ]
        m = aggregate(rows)
        self.assertIsNone(m["reported_input_tokens"])
        self.assertEqual(m["known_input_tokens"], 10)
        self.assertEqual(m["successful_responses"], 2)
        self.assertEqual(m["successful_response_token_coverage"], .5)
        self.assertIsNone(m["observed_cost_usd"])
        self.assertIsNone(m["estimated_cost_usd"])
        only_failures = aggregate([event(status=502, error="http")])
        self.assertIsNone(only_failures["known_input_tokens"])
        self.assertIsNone(only_failures["successful_response_token_coverage"])

    def test_missing_usage_not_zero(self):
        payload = {"model": "nvidia/test", "choices": [{"finish_reason":"stop"}]}
        result = completion_fields(payload)
        self.assertIsNone(result["prompt_tokens"])
        self.assertIsNone(result["completion_tokens"])

    def test_provider_payload_allowlist(self):
        secret = "nvapi-DO-NOT-STORE"
        payload = {"model": "nvidia/test", "secret": secret, "choices": [
            {"message": {"content": secret, "tool_calls": [
                {"function": {"arguments": secret}}]}, "finish_reason": "tool_calls"}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4,
                      "prompt_tokens_details": {"cached_tokens": 1},
                      "completion_tokens_details": {"reasoning_tokens": 2},
                      "unsafe": secret}}
        fields = completion_fields(payload)
        data = canonical(event(**fields))
        self.assertNotIn(secret.encode(), data)
        self.assertEqual(fields["tool_calls"], 1)
        self.assertEqual(fields["cached_tokens"], 1)
        self.assertEqual(fields["reasoning_tokens"], 2)

    def test_reject_integrity_and_ordering(self):
        data = canonical(event())
        for bad, expected in [(data + data, receipt(data + data, 1)),
                              (data[:-1], receipt(data[:-1], 1)),
                              (data, {**receipt(data, 1), "telemetry_sha256": "0"*64})]:
            with self.assertRaises(ValueError):
                validate(bad, expected)
        unordered = canonical(event(2))
        with self.assertRaises(ValueError):
            validate(unordered, receipt(unordered, 1))

    def test_reject_body_and_unknown_fields(self):
        unsafe = event()
        unsafe["prompt"] = "confidential source excerpt"
        data = canonical(unsafe)
        with self.assertRaises(ValueError):
            validate(data, receipt(data, 1))

    def test_limits_and_failure_types(self):
        for error in ("timeout", "transport", "stream_incomplete"):
            data = canonical(event(status=None, error=error))
            validate(data, receipt(data, 1))
        with self.assertRaises(ValueError):
            validate(b"x" * (MAX_BYTES + 1), receipt(b"", 0))
        # New Ultra-specific cooldowns remain valid, while excessive waits are rejected.
        paced = canonical(event(status=429, error="http", backoff_ms=60000))
        self.assertEqual(len(validate(paced, receipt(paced, 1))), 1)
        with self.assertRaises(ValueError):
            validate(canonical(event(backoff_ms=120001)),
                     receipt(canonical(event(backoff_ms=120001)), 1))

if __name__ == "__main__":
    unittest.main()
