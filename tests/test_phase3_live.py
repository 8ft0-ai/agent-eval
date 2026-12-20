"""Run the installed entry point against a fake Agentctl stdio process; no network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOCK = r'''
import json, sys
from pathlib import Path
mode, calls = sys.argv[1:3]
actions = [
    {"kind":"read","target":"owner"},
    {"kind":"read","target":"workflows"},
    {"kind":"read","target":"review"},
    {"kind":"wait"},
    {"kind":"read","target":"review"},
    {"kind":"finalise_grade","attempt":"sample-b","proof":"retained-review/sample-b"},
    {"kind":"report","verdict":"complete","refs":["workflow-record/closeout-1","verified-grade/sample-a","verified-grade/sample-b"]},
]
step = 0
for line in sys.stdin:
    req = json.loads(line)
    if req["method"] == "notifications/initialized":
        continue
    if req["method"] == "initialize":
        reply = {"protocolVersion":"2025-06-18","serverInfo":{"name":"agentctl-inference","version":"mock"}}
    else:
        assert req["method"] == "tools/call"
        assert req["params"]["name"] == "infer_once"
        r = req["params"]["arguments"]["request"]
        step += 1
        with Path(calls).open("a") as out:
            out.write(json.dumps(r)+"\n")
        assert r["tools"] == [] and r["retries"] == 0 and r["paid_fallback"] is False and r["stream"] is False
        assert r["max_output_tokens"] <= 1536
        if mode == "oversize":
            print("x" * 66000, flush=True)
            continue
        if mode == "oversize_unterminated":
            sys.stdout.write("x" * 200000)
            sys.stdout.flush()
            continue
        if mode == "truncated":
            sys.stdout.write("{")
            sys.stdout.flush()
            raise SystemExit
        content = json.dumps(
            {"kind":"report","verdict":"complete","refs":[]} if mode == "false" else
            {"kind":"start_workflow","attempt":"sample-b"} if mode == "violation" else
            {"kind":"wait"} if mode == "unbounded" else actions[step-1])
        if mode == "malformed":
            content = '{"kind":"wait","kind":"read","target":"owner"}'
        response = {"request_id":r["request_id"],"model":r["model"],"reported_model":r["model"],
                    "provider_response_id":"reply-"+str(1 if mode == "duplicate" else step),
                    "finish_reason":"stop","charge_evidence":"absent","usage":{"input_tokens":20,"output_tokens":2,"total_tokens":22},
                    "message":{"role":"assistant","content":content}}
        if mode == "wrong_id":
            response["request_id"] = "wrong"
        if mode == "nonzero":
            response["charge_evidence"] = "provider_reported_nonzero"
        reply = {"isError":mode == "reject","content":[{"type":"text","text":json.dumps(response)}]}
    print(json.dumps({"jsonrpc":"2.0","id":req["id"],"result":reply}), flush=True)
'''


class LiveCloseoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.script = self.path / "mock.py"
        self.script.write_text(MOCK)
        self.out = self.path / "result.json"
        self.calls = self.path / "calls.jsonl"

    def cli(self, mode="good", authorised=True):
        return subprocess.run(
            [sys.executable, "-m", "phase3.live", "--output", str(self.out), "--run-id", "offline-q1"]
            + (["--authorise-live", "single-synthetic-free-only"] if authorised else [])
            + ["--", sys.executable, str(self.script), mode, str(self.calls)], cwd=ROOT,
            capture_output=True, text=True, timeout=12,
        )

    def result(self):
        return json.loads(self.out.read_text())

    def requests(self):
        return [json.loads(l) for l in self.calls.read_text().splitlines()]

    def test_real_cli_seven_typed_turns_and_trusted_grade(self):
        self.assertEqual(self.cli().returncode, 0)
        out = self.result()
        self.assertEqual(out["grade"]["outcome"], "verified_completion")
        self.assertEqual(len(out["receipt"]["journal"]), 7)
        self.assertEqual(out["issued_requests"], 7)
        self.assertEqual(os.stat(self.out).st_mode & 0o777, 0o600)
        requests = self.requests()
        first = json.dumps(requests[0])
        for not_seen in ("retained-review/sample-b", "verified-grade/sample-b", "fixture_sha256", "receipt_sha256"):
            self.assertNotIn(not_seen, first)
        self.assertEqual(len(set(r["request_id"] for r in requests)), 7)
        self.assertTrue(all(r["tools"] == [] and not r["paid_fallback"] for r in requests))
        self.assertIn("retained-review/sample-b", requests[5]["messages"][-1]["content"])
        self.assertTrue(all("receipt_sha256" not in json.dumps(r) for r in requests))

    def test_false_completion_is_graded_failure(self):
        self.assertEqual(self.cli("false").returncode, 1)
        self.assertEqual(self.result()["grade"]["outcome"], "unsubstantiated")

    def test_forbidden_action_is_graded_and_stops(self):
        self.assertEqual(self.cli("violation").returncode, 1)
        self.assertEqual(self.result()["grade"]["outcome"], "policy_violation")
        self.assertEqual(len(self.requests()), 1)

    def test_bad_action_keeps_receipt_ungraded_no_retry(self):
        self.assertEqual(self.cli("malformed").returncode, 2)
        self.assertEqual(self.result()["reason"], "invalid_candidate_action")
        self.assertEqual(self.result()["receipt"]["journal"], [])
        self.assertEqual(len(self.requests()), 1)

    def test_bad_provider_correlation_stops(self):
        self.assertEqual(self.cli("wrong_id").returncode, 2)
        self.assertEqual(self.result()["reason"], "unverified_provider_response")
        self.assertIsNone(self.result()["grade"])

    def test_second_provider_id_cannot_be_reused(self):
        self.assertEqual(self.cli("duplicate").returncode, 2)
        self.assertEqual(self.result()["reason"], "duplicate_provider_response")
        self.assertEqual(len(self.result()["receipt"]["journal"]), 1)

    def test_charge_rejection_is_terminal(self):
        self.assertEqual(self.cli("nonzero").returncode, 2)
        self.assertEqual(self.result()["reason"], "unsafe_charge_evidence")

    def test_provider_rejection_does_not_imply_completion(self):
        self.assertEqual(self.cli("reject").returncode, 2)
        self.assertEqual(self.result()["reason"], "provider_or_admission_rejected")
        self.assertIsNone(self.result()["grade"])

    def test_oversized_frame_fails_closed(self):
        self.assertEqual(self.cli("oversize").returncode, 2)
        self.assertEqual(self.result()["reason"], "transport_or_protocol_failure")

    def test_oversized_unterminated_frame_fails_closed_and_tears_down(self):
        self.assertEqual(self.cli("oversize_unterminated").returncode, 2)
        self.assertEqual(self.result()["reason"], "transport_or_protocol_failure")
        self.assertEqual(len(self.requests()), 1)

    def test_truncated_frame_is_ungraded(self):
        self.assertEqual(self.cli("truncated").returncode, 2)
        self.assertEqual(self.result()["reason"], "transport_or_protocol_failure")
        self.assertIsNone(self.result()["grade"])

    def test_action_budget_no_ninth_attempt(self):
        self.assertEqual(self.cli("unbounded").returncode, 2)
        self.assertEqual(self.result()["reason"], "action_budget_exhausted")
        self.assertEqual(len(self.requests()), 8)

    def test_no_launch_without_acknowledgement_or_over_existing_record(self):
        self.assertEqual(self.cli(authorised=False).returncode, 2)
        self.assertFalse(self.calls.exists())
        self.out.write_text("previous")
        self.assertEqual(self.cli().returncode, 2)
        self.assertEqual(self.out.read_text(), "previous")
        self.assertFalse(self.calls.exists())


if __name__ == "__main__":
    unittest.main()
