"""Offline regression for immutable v9 ungradeable receipt reconciliation."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from unittest import TestCase, mock

from test_standalone_matrix import matrix


class UngradeableReceiptTests(TestCase):
    def setUp(self):
        self.task = "refactor.backwards_compatible_api_001"
        self.patch = b"diff --git a/src/ledger/api.py b/src/ledger/api.py\n"
        self.patch_hash = sha256(self.patch).hexdigest()

    def grade(self, **changes):
        receipt = {
            "protocol": "public_visible_v1",
            "task": self.task,
            "status": "ungradeable",
            "reason": "test_integrity_failure",
            **changes,
        }
        return receipt

    def test_immutable_grader_rejection_without_source_hash_is_ungradeable(self):
        receipt = self.grade()
        self.assertEqual(matrix.verified_public_grade(receipt, self.task, self.patch_hash),
                         "ungradeable")
        self.assertNotIn("source_patch_sha256", receipt)

    def test_graded_receipt_still_requires_matching_source_hash(self):
        grade = {
            "protocol": "public_visible_v1",
            "task": self.task,
            "status": "graded",
            "visible_passed": 0,
            "visible_total": 5,
        }
        for source_hash in (None, "0" * 64):
            with self.subTest(source_hash=source_hash):
                with self.assertRaisesRegex(RuntimeError, "Grading receipt provenance mismatch"):
                    matrix.verified_public_grade({**grade, "source_patch_sha256": source_hash},
                                                 self.task, self.patch_hash)
        self.assertEqual(matrix.verified_public_grade(
            {**grade, "source_patch_sha256": self.patch_hash}, self.task, self.patch_hash),
            "graded")

    def test_rejected_receipt_rejects_forged_hash_scores_and_reason(self):
        bad = [
            {"source_patch_sha256": "0" * 64},
            {"source_patch_sha256": None},
            {"reason": "arbitrary_hidden_test_failure"},
            {"reason": ["test_integrity_failure"]},
            {"visible_passed": 5, "visible_total": 5},
            {"score_percent": 100},
            {"test_outcomes": {}},
            {"status": "graded"},
            {"protocol": "different"},
            {"task": "different"},
        ]
        for changes in bad:
            with self.subTest(changes=changes):
                with self.assertRaises(RuntimeError):
                    matrix.verified_public_grade(self.grade(**changes), self.task, self.patch_hash)

    def test_optional_rejected_patch_hash_must_match(self):
        self.assertEqual(matrix.verified_public_grade(
            self.grade(source_patch_sha256=self.patch_hash), self.task, self.patch_hash),
            "ungradeable")

    def test_existing_run_is_reconciled_without_any_dispatch(self):
        # Controller receives an existing run_id and immutable candidate
        # artefacts; it must classify the rejection, not dispatch new inference.
        when = "2026-12-01T00:00:00.000Z"
        events = matrix.telemetry_encode([
            matrix.telemetry_event("agent", "runner_clock", when, 0,
                                   {"phase": "setup", "outcome": "ok"}),
            matrix.telemetry_event("agent", "runner_clock", when, 1500,
                                   {"phase": "execution", "outcome": "ok",
                                    "exit_code": 0, "interventions": 0}),
        ])
        grade = self.grade()
        grade_bytes = (json.dumps(grade, sort_keys=True) + "\n").encode()
        run = {
            "agent": "aider",
            "model_profile": "ultra",
            "source_revision": "a" * 40,
            "run_id": "99",
            "provider": "NVIDIA",
            "mode": "score",
            "task": self.task,
            "requested_model": "nvidia/nemotron-3-ultra-550b-a55b",
            "reported_models": ["nvidia/nemotron-3-ultra-550b-a55b"],
            "upstream_requests": 0,
            "provider_statuses": [],
            "telemetry_sha256": sha256(events).hexdigest(),
            "telemetry_schema_version": "agent_eval_v2",
            "telemetry_event_count": 2,
            "tool_instrumentation": "unavailable",
            "model_identity_policy": "provider_route_alias_v1",
            "agent_exit": 0,
            "clean_exit": True,
            "failure_categories": [],
        }
        candidate = {
            "run.json": json.dumps(run).encode(),
            "telemetry.jsonl": events,
            "result.patch": self.patch,
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "results/attempts/held.json"
            record = {"agent": "aider", "model": "ultra",
                      "task": self.task, "run_id": 99, "status": "running"}
            def get_artifact(repository, run_id, name):
                if name == "candidate-99-1":
                    return candidate
                if name == "public-grade-99-1":
                    return {"grade.json": grade_bytes}
                raise AssertionError("Unexpected artifact download")
            with mock.patch.object(matrix, "ROOT", root), \
                 mock.patch.object(matrix, "wait", return_value={
                     "headSha": "a" * 40, "event": "workflow_dispatch",
                     "conclusion": "failure"}), \
                 mock.patch.object(matrix, "download", side_effect=get_artifact), \
                 mock.patch.object(matrix, "save") as save, \
                 mock.patch.object(matrix, "gh", side_effect=AssertionError(
                     "No GitHub dispatch on reconciliation")):
                matrix.evaluate("owner/repo", "held", record, "a" * 40, path)
            self.assertEqual(record["status"], "ungradeable")
            self.assertEqual(record["reason"], "test_integrity_failure")
            self.assertEqual(record["grade_sha256"], sha256(grade_bytes).hexdigest())
            self.assertEqual(record["patch_sha256"], self.patch_hash)
            self.assertEqual(record["grade"], grade)
            self.assertEqual(record["model_identity_qualification"], "provider_response_exact")
            self.assertEqual(record["telemetry_schema_version"], "agent_eval_v2")
            self.assertTrue((root / "results/patches/held.patch").is_file())
            self.assertTrue((root / "results/telemetry/held.jsonl").is_file())
            save.assert_called_once()

    def test_reconcile_workflow_is_one_shot_and_has_no_dispatch_path(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/reconcile-v9-held-aider.yml").read_text()
        self.assertIn("github.run_attempt == 1", workflow)
        self.assertIn("group: standalone-master", workflow)
        self.assertIn("permissions:\n  actions: read\n  contents: write", workflow)
        self.assertIn("4f903b7b30b1fbcb0d61f896", workflow)
        self.assertIn('path = m.ROOT / "results/attempts" / (ident + ".json")', workflow)
        self.assertNotIn('path = Path("results/attempts")', workflow)
        self.assertIn("46540641491", workflow)
        self.assertIn("fcfe616f129650984fff1a6abaee3569476a039b", workflow)
        self.assertIn('"status") == "running"', workflow)
        self.assertIn("m.evaluate(repository, ident, record, runner_sha, path, publish=True)", workflow)
        self.assertIn("HOLD: reconciliation cannot be repeated or dispatched", workflow)
        self.assertNotIn("--auto-continue", workflow)
        self.assertNotIn("gh workflow run", workflow)
        self.assertNotIn("m.main(", workflow)
        self.assertNotIn("NVIDIA_API_KEY", workflow)
