"""Offline, network-free coverage and recovery tests for the public controller."""
import importlib.util
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase, mock

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/matrix110/standalone.py'
spec = importlib.util.spec_from_file_location('standalone_matrix', SOURCE)
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)


class StandaloneMatrixTests(TestCase):
    def test_controller_uses_immutable_v4_runner(self):
        # The 32-cell v3 cohort remains pinned to its original commit.
        self.assertEqual(matrix.REF, "standalone-public-v4")

    def test_v5_explicit_runner_selection_and_identity_separation(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "standalone-public-v5"}):
            v5 = runpy.run_path(str(SOURCE))
        self.assertEqual(v5["REF"], "standalone-public-v5")
        self.assertEqual(matrix.REF, "standalone-public-v4")
        baseline = next(matrix.queue(["cline"], ["ultra"], [matrix.TASKS[1]], 1,
                                     "a" * 40, "full-440-v4-20261129"))
        paced = next(v5["queue"](["cline"], ["ultra"], [matrix.TASKS[1]], 1,
                                "b" * 40, "ultra-paced-v5-20261129"))
        self.assertNotEqual(baseline[0], paced[0])
        self.assertEqual(baseline[1]["runner_revision"], "a" * 40)
        self.assertEqual(paced[1]["runner_revision"], "b" * 40)

    def test_v6_explicit_ref_is_distinct_and_restricted(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "standalone-public-v6"}):
            scope = runpy.run_path(str(SOURCE))
        self.assertEqual(scope["REF"], "standalone-public-v6")
        self.assertEqual(matrix.REF, "standalone-public-v4")
        task = matrix.TASKS[3]
        v5 = next(matrix.queue(["cline"], ["ultra"], [task], 1,
                               "8c0795c5e107a3826a97503fa88c43fe04f74358",
                               "ultra-paced-v5-20261129"))
        v6 = next(scope["queue"](["cline"], ["ultra"], [task], 1,
                                 "b" * 40, "timeout-900-v6-20261130"))
        self.assertNotEqual(v5[0], v6[0])

    def test_publication_preserves_validated_timeout_metadata(self):
        self.assertEqual(matrix.execution_metadata({
            "agent_exit": 124, "termination_reason": "agent_timeout", "clean_exit": False
        }), {"agent_exit": 124, "termination_reason": "agent_timeout"})
        self.assertEqual(matrix.execution_metadata({
            "agent_exit": 0, "clean_exit": True
        }), {"agent_exit": 0, "termination_reason": None})
        self.assertEqual(matrix.execution_metadata({
            "agent_exit": 125, "termination_reason": "request_budget_exhausted",
            "clean_exit": False,
        })["termination_reason"], "request_budget_exhausted")
        for receipt in [
            {"agent_exit": "124", "termination_reason": "agent_timeout", "clean_exit": False},
            {"agent_exit": 0, "termination_reason": "agent_timeout", "clean_exit": False},
            {"agent_exit": 124, "termination_reason": "agent_timeout", "clean_exit": True},
            {"agent_exit": 124, "termination_reason": "unsanitised-agent-output", "clean_exit": False},
            {"agent_exit": 124, "termination_reason": ["agent_timeout"], "clean_exit": False},
        ]:
            with self.subTest(receipt=receipt):
                with self.assertRaises(RuntimeError):
                    matrix.execution_metadata(receipt)

    def test_v6_timeout_retest_workflow_is_pinned_one_cell_only(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/ultra-v6-timeout-retest.yml").read_text()
        self.assertIn("standalone-public-v6", workflow)
        self.assertIn("AGENT_EVAL_RUNNER_REF: standalone-public-v6", workflow)
        self.assertIn("--agents cline", workflow)
        self.assertIn("--models ultra", workflow)
        self.assertIn("--tasks recovery.stale_handover_001", workflow)
        self.assertIn("--max-cells 1", workflow)
        self.assertIn("timeout-900-v6-20261130", workflow)
        self.assertNotIn("--auto-continue", workflow)
        self.assertIn("HOLD: v4 runner tag changed", workflow)
        self.assertIn("HOLD: v5 runner tag changed", workflow)
        self.assertIn("group: standalone-master", workflow)

    def test_report_does_not_mask_unclean_graded_runs(self):
        source = SOURCE.read_text()
        self.assertIn("Visible grade | Workflow", source)
        self.assertIn("Exit | Termination | Visible grade", source)
        self.assertIn('"unclean" if r.get("clean_exit") is False', source)
        self.assertIn('"agent_exit", "termination_reason",', source)

    def test_exact_super_alias_qualifies_route_only_on_frozen_v7(self):
        requested = matrix.SUPER_REQUESTED
        served = matrix.SUPER_SERVED_ALIAS
        receipt = {
            "requested_model": requested,
            "reported_models": [served],
            "model_identity_policy": "provider_route_alias_v1",
        }
        qualified = "provider_route_alias_checkpoint_unverified"
        self.assertEqual(matrix.identity_qualification("standalone-public-v7", "super", receipt), qualified)
        self.assertNotIn("verified_checkpoint", qualified)
        # No historical runner may silently reclassify a frozen v6 identity failure.
        for ref in ["standalone-public-v4", "standalone-public-v5", "standalone-public-v6"]:
            self.assertEqual(matrix.identity_qualification(ref, "super", receipt), "model_identity_unverified")
        for profile in ["ultra", "lightning", "bolt", "minimax"]:
            self.assertEqual(matrix.identity_qualification("standalone-public-v7", profile, receipt), "model_identity_unverified")
        for key, bad in [
            ("requested_model", "nvidia/nemotron-3.5-super-120b-a12b"),
            ("reported_models", ["private/nvidia/nemotron-3.5-super-120b-a12b", requested]),
            ("reported_models", ["nvidia/nemotron-3.5-super-120b-a12b"]),
            ("reported_models", ["private/nvidia/nemotron-3.5-super-120b-a12b-v2"]),
            ("reported_models", []),
            ("reported_models", served),
            ("reported_models", [123]),
            ("model_identity_policy", "unverified"),
        ]:
            with self.subTest(key=key, bad=bad):
                changed = dict(receipt, **{key: bad})
                self.assertEqual(matrix.identity_qualification("standalone-public-v7", "super", changed),
                                 "model_identity_unverified")
        clean = dict(receipt, reported_models=[requested])
        self.assertEqual(matrix.identity_qualification("standalone-public-v7", "super", clean),
                         "provider_response_exact")

    def test_v7_ref_and_auditable_reports_are_separate(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "standalone-public-v7"}):
            v7 = runpy.run_path(str(SOURCE))
        self.assertEqual(v7["REF"], "standalone-public-v7")
        source = SOURCE.read_text()
        self.assertIn('"model_identity_qualification", "model_identity_policy"', source)
        self.assertIn("Identity evidence | Exit", source)
        self.assertIn('record["model_identity_qualification"] = qualification', source)
        self.assertIn('if qualification == "model_identity_unverified":', source)
        self.assertIn("checkpoint_unverified", source)

    def test_v8_is_distinct_but_preserves_exact_super_route_policy(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "standalone-public-v8"}):
            v8 = runpy.run_path(str(SOURCE))
        self.assertEqual(v8["REF"], "standalone-public-v8")
        receipt = {
            "requested_model": matrix.SUPER_REQUESTED,
            "reported_models": [matrix.SUPER_SERVED_ALIAS],
            "model_identity_policy": "provider_route_alias_v1",
        }
        self.assertEqual(v8["identity_qualification"]("standalone-public-v8", "super", receipt),
                         "provider_route_alias_checkpoint_unverified")
        self.assertEqual(v8["identity_qualification"]("standalone-public-v8", "ultra", receipt),
                         "model_identity_unverified")
        old = next(matrix.queue(["codex"], ["ultra"], [matrix.TASKS[0]], 1,
                                "34553b200c0172cf5e35de844558d296967a635a",
                                "full-440-v7-route-qualified-20261130"))
        new = next(v8["queue"](["codex"], ["ultra"], [matrix.TASKS[0]], 1,
                               "b" * 40, "v8-bridge-recovery-20261201"))
        self.assertNotEqual(old[0], new[0])

    def test_failed_transport_after_successful_http_status_holds_with_specific_reason(self):
        self.assertEqual(matrix.provider_hold_reason({
            "status": "ungradeable", "provider_statuses": [429, 429, 200],
            "failure_categories": ["upstream_transient", "upstream_transport"],
        }), "upstream_transport_after_provider_retries")
        self.assertEqual(matrix.provider_hold_reason({
            "status": "ungradeable", "provider_statuses": [429, 429, 429],
            "failure_categories": ["upstream_transient"],
        }), "upstream_429_or_503_circuit_breaker")
        # Grading is independent from execution: a valid patch can be
        # graded even if the provider transport failed. Fail-stop takes precedence.
        self.assertEqual(matrix.provider_hold_reason({
            "status": "graded", "provider_statuses": [429, 429, 200],
            "failure_categories": ["upstream_transient", "upstream_transport"],
        }), "upstream_transport_after_provider_retries")
        self.assertEqual(matrix.provider_hold_reason({
            "status": "graded", "provider_statuses": [200],
            "failure_categories": ["upstream_transport"],
        }), "upstream_transport_failure")
        # Ordinary recovered 429s are compatible with a successful grade.
        self.assertEqual(matrix.provider_hold_reason({
            "status": "graded", "provider_statuses": [429, 429, 200],
            "failure_categories": ["upstream_transient"],
        }), None)
        self.assertEqual(matrix.provider_hold_reason({
            "status": "graded", "provider_statuses": [429, 429, 429],
            "failure_categories": ["upstream_transient"],
        }), None)
        self.assertEqual(matrix.provider_hold_reason({
            "status": "ungradeable", "provider_statuses": [200],
            "failure_categories": ["agent_nonzero_exit"],
        }), None)

    def test_v8_freeze_is_non_inference_and_preserves_v7_tag(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/freeze-v8-bridge-runner.yml").read_text()
        self.assertIn("group: standalone-master", workflow)
        self.assertIn("refs/tags/$tag", workflow)
        self.assertIn("HOLD: v7 tag moved", workflow)
        self.assertIn("34553b200c0172cf5e35de844558d296967a635a", workflow)
        self.assertIn("standalone-public-v8", workflow)
        self.assertIn('test "$current" = "$GITHUB_SHA"', workflow)
        self.assertNotIn("gh workflow run", workflow)

    def test_v8_recovery_launcher_is_exactly_one_pinned_cell(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/v8-codex-ultra-one-cell.yml").read_text()
        self.assertIn("group: standalone-master", workflow)
        self.assertIn("standalone-public-v8", workflow)
        self.assertIn("d862ada762deefe2c534d5a92e0ce549a315b4ec", workflow)
        self.assertIn("34553b200c0172cf5e35de844558d296967a635a", workflow)
        self.assertIn("AGENT_EVAL_RUNNER_REF: standalone-public-v8", workflow)
        self.assertIn("--agents codex", workflow)
        self.assertIn("--models ultra", workflow)
        self.assertIn("--tasks root_cause.relay_request_correlation_001", workflow)
        self.assertIn("--repeats 1", workflow)
        self.assertIn("--max-cells 1", workflow)
        self.assertIn("--configuration v8-bridge-recovery-20261201", workflow)
        self.assertNotIn("--auto-continue", workflow)
        self.assertNotIn("auto_continue=true", workflow)
        self.assertIn('assert record.get("status") == "graded"', workflow)
        self.assertIn("HOLD: recovery did not produce a grade", workflow)

    def test_v9_runner_identity_is_distinct_and_super_alias_remains_narrow(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "standalone-public-v9"}):
            v9 = runpy.run_path(str(SOURCE))
        self.assertEqual(v9["REF"], "standalone-public-v9")
        task = matrix.TASKS[0]
        old_id, _ = next(matrix.queue(
            ["codex"], ["ultra"], [task], 1,
            "d862ada762deefe2c534d5a92e0ce549a315b4ec",
            "v8-bridge-recovery-20261201"))
        new_id, _ = next(v9["queue"](
            ["codex"], ["ultra"], [task], 1,
            "f" * 40, "v9-upstream-recovery-20261201"))
        self.assertNotEqual(old_id, new_id)
        receipt = {
            "requested_model": matrix.SUPER_REQUESTED,
            "reported_models": [matrix.SUPER_SERVED_ALIAS],
            "model_identity_policy": "provider_route_alias_v1",
        }
        self.assertEqual(v9["identity_qualification"](
            "standalone-public-v9", "super", receipt),
            "provider_route_alias_checkpoint_unverified")
        self.assertEqual(v9["identity_qualification"](
            "standalone-public-v9", "ultra", receipt),
            "model_identity_unverified")

    def test_v9_freeze_checks_v7_v8_tags_and_dispatches_no_inference(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/freeze-v9-upstream-runner.yml").read_text()
        self.assertIn("group: standalone-master", workflow)
        self.assertIn("standalone-public-v7", workflow)
        self.assertIn("34553b200c0172cf5e35de844558d296967a635a", workflow)
        self.assertIn("standalone-public-v8", workflow)
        self.assertIn("d862ada762deefe2c534d5a92e0ce549a315b4ec", workflow)
        self.assertIn("tag=standalone-public-v9", workflow)
        self.assertIn('test "$current" = "$GITHUB_SHA"', workflow)
        self.assertIn("HOLD: v9 tag frozen at different commit", workflow)
        self.assertNotIn("gh workflow run", workflow)
        self.assertNotIn("NVIDIA_API_KEY", workflow)
        self.assertNotIn("matrix110/standalone.py", workflow)

    def test_v9_one_shot_recovery_is_pinned_and_refuses_replay(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/v9-codex-ultra-one-cell.yml").read_text()
        self.assertIn("paths:", workflow)
        self.assertIn(".github/workflows/v9-codex-ultra-one-cell.yml", workflow)
        self.assertIn("if: github.run_attempt == 1", workflow)
        self.assertIn("group: standalone-master", workflow)
        self.assertIn("standalone-public-v7", workflow)
        self.assertIn("standalone-public-v8", workflow)
        self.assertIn("standalone-public-v9", workflow)
        self.assertIn("fcfe616f129650984fff1a6abaee3569476a039b", workflow)
        self.assertIn("HOLD: v9 result already exists; never repeat automatically", workflow)
        self.assertIn("--agents codex", workflow)
        self.assertIn("--models ultra", workflow)
        self.assertIn("--tasks root_cause.relay_request_correlation_001", workflow)
        self.assertIn("--repeats 1", workflow)
        self.assertIn("--max-cells 1", workflow)
        self.assertIn("--configuration v9-upstream-recovery-20261201", workflow)
        self.assertNotIn("--auto-continue", workflow)
        self.assertIn("HOLD: recovery did not produce a grade", workflow)
        self.assertIn("HOLD: v9 provenance mismatch", workflow)

    def test_v7_completion_manifest_reconciles_77_historical_receipts(self):
        excluded = matrix.verified_v7_completed_keys()
        self.assertEqual(len(excluded), 77)
        self.assertIn(("ultra", "codex", matrix.TASKS[0], 1), excluded)
        self.assertEqual({key[0] for key in excluded}, set(matrix.MODELS))
        manifest = json.loads(matrix.V7_COMPLETED_MANIFEST.read_text())
        self.assertEqual(manifest["runner_revision"], matrix.V7_COMPLETED_REVISION)
        self.assertEqual(manifest["configuration"], matrix.V7_COMPLETED_CONFIGURATION)
        self.assertEqual(
            {status: sum(x["status"] == status for x in manifest["completed"])
             for status in ("graded", "ungradeable", "provider_blocked")},
            {"graded": 73, "ungradeable": 3, "provider_blocked": 1})

    def test_v9_remaining_selection_contains_exactly_363_unique_slots(self):
        excluded = matrix.verified_v7_completed_keys()
        all_cells = list(matrix.queue(matrix.AGENTS, matrix.MODELS, matrix.TASKS, 1,
                                      "fcfe616f129650984fff1a6abaee3569476a039b",
                                      matrix.V9_REMAINING_CONFIGURATION))
        self.assertEqual(len(all_cells), 440)
        remaining = [(ident, config) for ident, config in all_cells
                     if matrix.combination_key(config) not in excluded]
        self.assertEqual(len(remaining), 363)
        self.assertEqual(len({ident for ident, _ in remaining}), 363)
        self.assertEqual(len({matrix.combination_key(c) for _, c in remaining}), 363)
        self.assertTrue(all(c["runner_revision"] == "fcfe616f129650984fff1a6abaee3569476a039b"
                            for _, c in remaining))
        self.assertNotIn(("ultra", "codex", matrix.TASKS[0], 1),
                         {matrix.combination_key(c) for _, c in remaining})

    def test_v7_completion_manifest_tampering_fails_closed(self):
        manifest = json.loads(matrix.V7_COMPLETED_MANIFEST.read_text())
        with tempfile.TemporaryDirectory() as root:
            location = Path(root) / "v7.json"
            manifest["completed"][0]["status"] = "provider_blocked"
            location.write_text(json.dumps(manifest))
            with mock.patch.object(matrix, "V7_COMPLETED_MANIFEST", location):
                with self.assertRaisesRegex(RuntimeError, "Frozen v7 receipt changed"):
                    matrix.verified_v7_completed_keys()
            manifest["completed"].pop()
            location.write_text(json.dumps(manifest))
            with mock.patch.object(matrix, "V7_COMPLETED_MANIFEST", location):
                with self.assertRaisesRegex(RuntimeError, "completion count mismatch"):
                    matrix.verified_v7_completed_keys()

    def test_resume_cli_requires_complete_v9_selection_before_dispatch(self):
        env = {**os.environ, "AGENT_EVAL_RUNNER_REF": "standalone-public-v9"}
        base = [sys.executable, str(SOURCE), "--dry-run",
                "--configuration", matrix.V9_REMAINING_CONFIGURATION,
                "--exclude-v7-completed", "--max-cells", "1",
                "--agents", ",".join(matrix.AGENTS),
                "--models", ",".join(matrix.MODELS),
                "--tasks", ",".join(matrix.TASKS), "--repeats", "1"]
        complete = subprocess.run(base, env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(complete.returncode, 0, complete.stderr)
        self.assertIn("Frozen v7 exclusions verified: 77", complete.stdout)
        self.assertIn("eligible v9 first-pass cells: 363", complete.stdout)
        invalid = base.copy()
        invalid[invalid.index("--models") + 1] = "ultra"
        refused = subprocess.run(invalid, env=env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("v7 exclusion requires the complete pinned v9 first-pass grid", refused.stderr)
        env["AGENT_EVAL_RUNNER_REF"] = "standalone-public-v7"
        wrong_runner = subprocess.run(base, env=env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(wrong_runner.returncode, 0)

    def test_v9_continuation_launcher_and_dispatch_remain_serial_and_pinned(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/resume-v9-remaining.yml").read_text()
        controller = (SOURCE.parents[2] / ".github/workflows/matrix-controller.yml").read_text()
        for contents in (workflow, controller):
            self.assertIn("full-440-v9-remaining-20261201", contents)
            self.assertIn("34553b200c0172cf5e35de844558d296967a635a", contents)
            self.assertIn("d862ada762deefe2c534d5a92e0ce549a315b4ec", contents)
            self.assertIn("fcfe616f129650984fff1a6abaee3569476a039b", contents)
            self.assertIn("standalone-public-v9", contents)
            self.assertIn("--exclude-v7-completed", contents)
            self.assertIn("group: standalone-master", contents)
            self.assertIn("cancel-in-progress: false", contents)
        self.assertIn("if: github.run_attempt == 1", workflow)
        self.assertIn("--max-cells 8", workflow)
        self.assertIn("--publish --auto-continue", workflow)
        self.assertIn("HOLD: v9 continuation already started; do not duplicate", workflow)
        self.assertIn("AGENT_EVAL_RUNNER_REF=standalone-public-v9", controller)
        self.assertIn("flags+=(--exclude-v7-completed)", controller)
        self.assertIn("if [ \"$AUTO_CONTINUE\" = \"true\" ]; then flags+=(--auto-continue); fi", controller)
        self.assertIn("if combination_key(config) in excluded:", SOURCE.read_text())

    def test_unknown_runner_ref_fails_closed(self):
        with mock.patch.dict(os.environ, {"AGENT_EVAL_RUNNER_REF": "main"}):
            with self.assertRaisesRegex(ValueError, "unsupported immutable"):
                runpy.run_path(str(SOURCE))

    def test_v5_batch_is_serial_pinned_and_no_auto_continue(self):
        workflow = (SOURCE.parents[2] / ".github/workflows/ultra-v5-bounded-batch.yml").read_text()
        self.assertIn("standalone-public-v5", workflow)
        self.assertIn("AGENT_EVAL_RUNNER_REF: standalone-public-v5", workflow)
        self.assertIn("--max-cells 8", workflow)
        self.assertNotIn("--auto-continue", workflow)
        self.assertIn("git ls-remote --tags --refs", workflow)
        self.assertIn("HOLD: v5 runner tag already frozen", workflow)
        self.assertIn("ultra-paced-v5-20261129", workflow)
        self.assertIn("group: standalone-master", workflow)

    def test_reports_separate_runner_cohorts(self):
        source = SOURCE.read_text()
        self.assertIn("Separated frozen runner cohorts", source)
        self.assertIn("do not pool results", source)
        self.assertIn("pooled inventory only", source)

    def test_v6_full_matrix_launch_has_frozen_route_gate_and_serial_resume(self):
        root = SOURCE.parents[2] / ".github/workflows"
        launcher = (root / "full-440-v6-resume.yml").read_text()
        controller = (root / "matrix-controller.yml").read_text()
        self.assertIn("group: standalone-master", launcher)
        self.assertIn("AGENT_EVAL_RUNNER_REF: standalone-public-v6", launcher)
        self.assertIn("full-440-v6-20261130", launcher)
        self.assertIn("--models bolt,super,minimax,lightning,ultra", launcher)
        self.assertIn("--max-cells 5", launcher)
        self.assertIn("Fail closed unless all five routes", launcher)
        self.assertIn("grade.get(\"visible_passed\") == grade[\"visible_total\"]", launcher)
        self.assertIn("-f max_cells=8", launcher)
        self.assertIn("-f auto_continue=true", launcher)
        self.assertIn("full-440-v6-20261130", controller)
        self.assertIn("AGENT_EVAL_RUNNER_REF=standalone-public-v6", controller)
        self.assertIn("HOLD: frozen v6 runner tag missing or moved", controller)
        self.assertIn("d62bf8161aa269e217dc57595218c1ba8afd0e28", controller)
        self.assertNotIn("AGENT_EVAL_RUNNER_REF=standalone-public-v5", controller)

    def test_v7_qualified_route_preflight_is_serial_exact_and_no_retries(self):
        root = SOURCE.parents[2] / ".github/workflows"
        launcher = (root / "full-440-v7-route-resume.yml").read_text()
        controller = (root / "matrix-controller.yml").read_text()
        self.assertIn("standalone-public-v7", launcher)
        self.assertIn("34553b200c0172cf5e35de844558d296967a635a", launcher)
        self.assertIn("group: standalone-master", launcher)
        self.assertIn("--models bolt,super,minimax,lightning,ultra", launcher)
        self.assertIn("--max-cells 5", launcher)
        self.assertIn("full-440-v7-route-qualified-20261130", launcher)
        self.assertIn('"provider_route_alias_checkpoint_unverified"', launcher)
        self.assertIn('"model_identity_qualification") == qualification', launcher)
        self.assertIn('record.get("reported_models") == [served]', launcher)
        self.assertIn("sha_ok(record.get(\"patch_sha256\"))", launcher)
        self.assertIn("-f max_cells=8", launcher)
        self.assertIn("-f auto_continue=true", launcher)
        self.assertEqual(launcher.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn('AGENT_EVAL_RUNNER_REF: standalone-public-v7', launcher)
        self.assertIn("full-440-v7-route-qualified-20261130", controller)
        self.assertIn("AGENT_EVAL_RUNNER_REF=standalone-public-v7", controller)
        self.assertIn("HOLD: frozen v7 runner tag missing or moved", controller)
        self.assertIn("34553b200c0172cf5e35de844558d296967a635a", controller)
        self.assertIn("AGENT_EVAL_RUNNER_REF=standalone-public-v6", controller)

    def test_full_matrix_and_repeats(self):
        cells = list(matrix.queue(matrix.AGENTS, matrix.MODELS, matrix.TASKS, 1, 'f' * 40))
        self.assertEqual(len(cells), 440)
        self.assertEqual(len({key for key, _ in cells}), 440)
        reps = list(matrix.queue(matrix.AGENTS[:1], matrix.MODELS[:1],
                                 matrix.TASKS[:1], 3, 'f' * 40))
        self.assertEqual(len({key for key, _ in reps}), 3)

    def test_new_revision_separates_cohort(self):
        a = next(matrix.queue(['opencode'], ['ultra'], [matrix.TASKS[0]], 1, 'a' * 40))
        b = next(matrix.queue(['opencode'], ['ultra'], [matrix.TASKS[0]], 1, 'b' * 40))
        self.assertNotEqual(a[0], b[0])

    def test_configuration_version_changes_attempt_id(self):
        a = next(matrix.queue(['opencode'], ['ultra'], [matrix.TASKS[0]], 1, 'a' * 40, 'default'))
        b = next(matrix.queue(['opencode'], ['ultra'], [matrix.TASKS[0]], 1, 'a' * 40, 'credential-v2'))
        self.assertNotEqual(a[0], b[0])

    def test_auto_continue_is_opt_in_and_stops_on_infrastructure_failure(self):
        workflow = (SOURCE.parents[2] / '.github/workflows/matrix-controller.yml').read_text()
        self.assertIn('auto_continue:', workflow)
        self.assertIn('default: false', workflow)
        self.assertIn('flags+=(--auto-continue)', workflow)
        self.assertIn('"'+chr(36)+'{flags[@]}"', workflow)
        code = SOURCE.read_text()
        self.assertIn('"execution_failed"', code)
        self.assertIn('"setup_blocked"', code)

    def test_invalid_selector_is_rejected(self):
        for selection in ('ultra,ultra', 'private-paid-route'):
            with self.assertRaises(ValueError):
                matrix.selected(selection, matrix.MODELS, 'models')

    def test_ambiguous_dispatch_fails_closed(self):
        events = [
            {'databaseId': 123, 'event': 'workflow_dispatch', 'headSha': 'a' * 40},
            {'databaseId': 124, 'event': 'workflow_dispatch', 'headSha': 'a' * 40},
        ]
        with mock.patch.object(matrix, 'runs', return_value=events):
            with self.assertRaisesRegex(RuntimeError, 'Multiple matching'):
                matrix.reconcile('owner/fork', 120, 'a' * 40)

    def test_unattested_preflight_is_blocked_not_graded(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "receipt.json"
            record = {
                "attempt_id": "preflight", "task": matrix.TASKS[0],
                "agent": "opencode", "model": "ultra", "run_id": 999,
            }
            receipt = {
                "agent": "opencode", "task": None, "model_profile": "ultra",
                "source_revision": "a" * 40, "run_id": "999",
                "provider": "NVIDIA", "mode": "score",
                "harness_error": "ValueError",
            }
            with mock.patch.object(matrix, "wait", return_value={
                    "headSha": "a" * 40, "event": "workflow_dispatch", "conclusion": "failure"
            }), mock.patch.object(matrix, "download", return_value={
                    "run.json": json.dumps(receipt).encode()
            }), mock.patch.object(matrix, "save"), mock.patch.object(matrix, "render_reports"):
                matrix.evaluate("owner/fork", "preflight", record, "a" * 40, path)
            self.assertEqual(record["status"], "setup_blocked")
            self.assertNotIn("grade", record)

    def test_fork_uses_own_repo(self):
        source = SOURCE.read_text()
        self.assertIn('gh("repo", "view"', source)
        self.assertNotIn('8ft0-ai/', source)
        self.assertNotIn('opencode-eval', source)
        self.assertIn('dispatch_intent', source)
