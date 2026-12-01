"""No-inference assurance for the 335-cell v10 continuation."""
import json
import os
import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/matrix110/standalone.py"
WORKFLOW = ROOT / ".github/workflows/v10-continuation-gate.yml"
MASTER = ROOT / ".github/workflows/matrix-controller.yml"


class V10ContinuationTests(TestCase):
    def test_original_105_are_verified_excluded_and_unique(self):
        with mock.patch.object(m.subprocess, "run",
                               return_value=SimpleNamespace(returncode=0)) as run:
            inherited = m.verified_prior_105_completed_keys()
        self.assertEqual(len(inherited), 105)
        self.assertEqual(len(m.verified_v7_completed_keys()), 77)
        self.assertEqual(len(inherited - m.verified_v7_completed_keys()), 28)
        self.assertEqual(run.call_count, 2)
        base = run.call_args_list[1].args[0]
        self.assertEqual(base[:5], [
            "git", "diff", "--quiet", m.V9_COMPLETED_BASELINE, "HEAD"])
        self.assertEqual(base[5], "--")
        self.assertEqual(len(base[6:]), 105 * 3)
        cells = list(m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                             m.V10_RUNNER_REVISION,
                             m.V10_REMAINING_CONFIGURATION))
        self.assertEqual(len(cells), 440)
        remaining = [c for _, c in cells if m.combination_key(c) not in inherited]
        self.assertEqual(len(remaining), 335)
        self.assertEqual(len({m.combination_key(c) for c in remaining}), 335)

    def test_missing_accepted_baseline_fails_closed(self):
        with mock.patch.object(m.subprocess, "run",
                               return_value=SimpleNamespace(returncode=1)) as run:
            with self.assertRaisesRegex(RuntimeError, "baseline not an ancestor"):
                m.verified_prior_105_completed_keys()
        self.assertEqual(run.call_count, 1)

    def test_modified_historical_receipts_fail_closed(self):
        with mock.patch.object(m.subprocess, "run",
                               side_effect=[SimpleNamespace(returncode=0),
                                            SimpleNamespace(returncode=1)]):
            with self.assertRaisesRegex(RuntimeError, "committed evidence paths changed"):
                m.verified_prior_105_completed_keys()

    def test_wrong_census_fails_closed_before_any_git_action(self):
        with (mock.patch.object(m, "V9_REMAINING_CONFIGURATION", "tampered-v9-cohort"),
              mock.patch.object(m.subprocess, "run") as run):
            with self.assertRaisesRegex(RuntimeError, "v9 completion count mismatch"):
                m.verified_prior_105_completed_keys()
        run.assert_not_called()

    def test_v10_runner_identity_and_model_alias_scope(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "standalone-public-v10"}):
            v10 = runpy.run_path(str(SOURCE))
        self.assertEqual(v10["REF"], "standalone-public-v10")
        self.assertNotEqual(
            next(v10["queue"](["mini"], ["lightning"], [m.TASKS[0]], 1,
                              v10["V10_RUNNER_REVISION"],
                              v10["V10_REMAINING_CONFIGURATION"]))[0],
            next(m.queue(["mini"], ["lightning"], [m.TASKS[0]], 1,
                         v10["V9_COMPLETED_REVISION"],
                         v10["V9_REMAINING_CONFIGURATION"]))[0])
        receipt = {
            "requested_model": m.SUPER_REQUESTED,
            "reported_models": [m.SUPER_SERVED_ALIAS],
            "model_identity_policy": m.IDENTITY_POLICY,
        }
        self.assertEqual(v10["identity_qualification"](
            "standalone-public-v10", "super", receipt),
            "provider_route_alias_checkpoint_unverified")
        self.assertEqual(v10["identity_qualification"](
            "standalone-public-v10", "lightning", receipt),
            "model_identity_unverified")
        self.assertEqual(m.REF, "standalone-public-v4")

    def test_v10_only_selects_complete_first_pass_grid(self):
        source = SOURCE.read_text()
        self.assertIn("args.exclude_prior_105_completed", source)
        self.assertIn('REF != "standalone-public-v10"', source)
        self.assertIn("args.configuration != V10_REMAINING_CONFIGURATION", source)
        self.assertIn("args.repeats != 1", source)
        self.assertIn("set(agents) != set(AGENTS)", source)
        self.assertIn("set(models) != set(MODELS)", source)
        self.assertIn("set(tasks) != set(TASKS)", source)
        self.assertIn("if combination_key(config) in excluded:", source)
        self.assertIn("if record[\"status\"] in TERMINAL:", source)
        self.assertIn("if blocked:", source)
        self.assertIn('raise SystemExit("HOLD: controller stopped after publishing terminal evidence")', source)

    def test_pinned_master_uses_distinct_v10_configuration(self):
        source = MASTER.read_text()
        for value in (
            "2370b8e0646922ee34a0f2fb0a41fcf646c4c29e",
            "34553b200c0172cf5e35de844558d296967a635a",
            "d862ada762deefe2c534d5a92e0ce549a315b4ec",
            "fcfe616f129650984fff1a6abaee3569476a039b",
            "full-440-v10-remaining-20261201",
            "AGENT_EVAL_RUNNER_REF=standalone-public-v10",
            "flags+=(--exclude-prior-105-completed)",
            "fetch-depth: 0",
            "group: standalone-master",
        ):
            self.assertIn(value, source)
        self.assertIn("flags+=(--exclude-v7-completed)", source)
        self.assertIn("AGENT_EVAL_RUNNER_REF=standalone-public-v9", source)

    def test_gate_uses_no_inference_on_push_and_manual_explicit_eight(self):
        text = WORKFLOW.read_text()
        self.assertIn("- .github/workflows/v10-continuation-gate.yml", text)
        self.assertIn("authorise_first_eight:", text)
        self.assertIn("default: false", text)
        self.assertIn("if: github.run_attempt == 1", text)
        self.assertIn("fetch-depth: 0", text)
        self.assertIn("group: standalone-master", text)
        before, dispatch = text.split("  dispatch:", 1)
        self.assertNotIn("gh workflow run", before)
        self.assertIn("--dry-run", before)
        self.assertIn("--exclude-prior-105-completed", before)
        self.assertIn("335 eligible, no inference", before)
        self.assertIn("github.event_name == 'workflow_dispatch'", dispatch)
        self.assertIn("inputs.authorise_first_eight == true", dispatch)
        self.assertEqual(dispatch.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn("-f auto_continue=false", dispatch)
        self.assertIn("-f max_cells=8", dispatch)
        self.assertNotIn("NVIDIA_API_KEY", text)
