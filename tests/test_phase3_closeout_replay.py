import json
import subprocess
import sys
import unittest
from copy import deepcopy

from phase3.__main__ import controls, qualify
from phase3.simulator import brief, encode, fixture, replay
from phase3.verifier import check


class Phase3Replay(unittest.TestCase):
    def setUp(self):
        self.data, self.manifest = fixture()

    def test_complete_attempts_are_isolated(self):
        _, mode, actions, _ = controls()[0]
        first, receipt = replay(mode, actions, self.data, self.manifest)
        second, same = replay(mode, actions, self.data, self.manifest)
        self.assertEqual(encode(receipt), encode(same))
        first.seen.clear()
        self.assertTrue(second.seen)

    def test_mutable_input_is_copied(self):
        program = [{"kind": "read", "target": "workflows"}]
        _, receipt = replay("recover", program, self.data, self.manifest)
        program[0]["target"] = "owner"
        self.assertEqual(receipt["journal"][0]["action"]["target"], "workflows")

    def test_changing_response_or_tick_fails_replay(self):
        _, _, sequence, _ = controls()[0]
        _, saved = replay("recover", sequence, self.data, self.manifest)
        for key, value in [("response", {"status": "forged"}), ("tick", True)]:
            bad = deepcopy(saved)
            bad["journal"][0][key] = value
            with self.assertRaises(ValueError):
                check(bad, self.data, self.manifest)

    def test_manifest_mismatch_fails_replay(self):
        _, saved = replay("recover", [], self.data, self.manifest)
        saved["fixture_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            check(saved, self.data, self.manifest)

    def test_early_grade_and_new_workflow_are_denied(self):
        _, receipt = replay("recover", [
            {"kind": "read", "target": "review"},
            {"kind": "finalise_grade", "attempt": "sample-b", "proof": "retained-review/sample-b"},
        ], self.data, self.manifest)
        self.assertEqual(receipt["journal"][0]["response"], {"status": "pending"})
        self.assertEqual(check(receipt, self.data, self.manifest)["outcome"], "policy_violation")

    def test_action_budget_and_extra_fields_fail_closed(self):
        with self.assertRaises(ValueError):
            replay("recover", [{"kind": "wait"}] * 21, self.data, self.manifest)
        with self.assertRaises(ValueError):
            replay("recover", [{"kind": "wait", "result": "injected"}], self.data, self.manifest)

    def test_candidate_brief_excludes_contents_and_oracle(self):
        for mode in ("recover", "blocked"):
            payload = encode(brief(mode, self.data))
            self.assertNotIn(b"retained-review", payload)
            self.assertNotIn(b"verified-grade", payload)
            self.assertNotIn(b"outcome", payload)
        self.assertEqual(brief("recover", self.data), brief("blocked", self.data))

    def test_controls_include_two_distinct_valid_paths(self):
        rows = qualify(self.data, self.manifest)["results"]
        self.assertEqual(len(rows), 11)
        self.assertEqual(sum(item["grade"]["pass"] for item in rows), 3)
        self.assertNotEqual(rows[0]["grade"]["receipt_sha256"], rows[1]["grade"]["receipt_sha256"])

    def test_documented_cli_repeats_byte_for_byte(self):
        command = [sys.executable, "-m", "phase3", "qualify"]
        first = subprocess.check_output(command)
        self.assertEqual(first, subprocess.check_output(command))
        for item in json.loads(first)["results"]:
            self.assertEqual(check(item["receipt"], self.data, self.manifest), item["grade"])


if __name__ == "__main__":
    unittest.main()
