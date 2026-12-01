"""Offline, fail-closed acceptance for one frozen v10 source-rejection recovery."""
import io
import json
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v10_reviewed_batch as b

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / ".github/workflows/matrix-controller.yml"
RECOVERY_GATE = ROOT / ".github/workflows/v10-seven-recovery.yml"
OLD_GATE = ROOT / ".github/workflows/v10-reviewed-batch-release.yml"


def mock_git():
    """Unit tests run on shallow CI; full-clone acceptance checks real ancestry."""
    return mock.patch.object(b.subprocess, "run",
                             return_value=SimpleNamespace(returncode=0))


class SevenCellRecoveryTests(TestCase):
    @staticmethod
    def manifest():
        return json.loads((ROOT / b.MANIFEST_RELATIVE_PATH).read_text())

    @staticmethod
    def seven():
        return SevenCellRecoveryTests.manifest()["attempt_ids"][9:]

    @staticmethod
    def options(*, maximum="7", recovery=True, dry=True, publish=True,
                recursive=False, mixed=False):
        result = [
            "standalone.py", "--agents", ",".join(m.AGENTS),
            "--models", ",".join(m.MODELS),
            "--tasks", ",".join(m.TASKS),
            "--repeats", "1", "--max-cells", maximum,
            "--configuration", m.V10_REMAINING_CONFIGURATION,
            "--exclude-prior-105-completed", "--v10-reviewed-batch",
            "--v10-batch-chunk", "0",
        ]
        if recovery:
            result += ["--v10-recovery-seven"]
        if publish:
            result += ["--publish"]
        if recursive:
            result += ["--auto-continue"]
        if mixed:
            result += ["--v10-third-eight-approved"]
        if dry:
            result += ["--dry-run"]
        return result

    def test_original_sixteen_entrypoint_still_stops_on_ninth_rejection(self):
        with mock_git():
            with self.assertRaisesRegex(
                    RuntimeError, "invalid or unresolved persisted receipt"):
                b.verify(m, 0, 16, True)
        self.assertIs(m.V10_RECOVERY_SEVEN_RELEASED, True)

    def test_exact_rejected_ninth_preserves_scientific_failure_and_telemetry(self):
        attempt = self.manifest()["attempt_ids"][8]
        self.assertEqual(attempt, b.RECOVERY_STOPPED_ID)
        # The source identity is pinned by attempt ID; shallow CI does not
        # need Git ancestry to test the receipt and telemetry bytes.
        record_config = next(config for ident, config in
                             m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                     m.V10_RUNNER_REVISION,
                                     m.V10_REMAINING_CONFIGURATION)
                             if ident == attempt)
        receipt = b._verified_rejected_receipt(m, attempt, record_config)
        self.assertEqual(receipt["status"], "ungradeable")
        self.assertEqual(receipt["reason"], "non_source_changes")
        self.assertEqual(receipt["failure_categories"], ["source_rejected"])
        self.assertEqual(receipt["non_source_paths"],
                         ["tests/test_authorised.py",
                          "visible_tests/test_security_boundary.py"])
        self.assertEqual(receipt["requests"], 38)
        self.assertEqual(receipt["provider_statuses"], [200] * 38)
        self.assertNotIn("grade", receipt)
        self.assertNotIn("patch_sha256", receipt)
        self.assertEqual(
            sha256((ROOT / "results/attempts" / (attempt + ".json")).read_bytes()).hexdigest(),
            b.RECOVERY_REJECTED_RECEIPT_SHA256)
        self.assertEqual(
            sha256((ROOT / "results/telemetry" / (attempt + ".jsonl")).read_bytes()).hexdigest(),
            b.RECOVERY_REJECTED_TELEMETRY_SHA256)

    def test_recovery_dry_run_is_only_next_seven_no_replay_and_no_inference(self):
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(m, "gh") as gh,
              mock.patch.object(sys, "argv", self.options()),
              mock_git(),
              redirect_stdout(io.StringIO()) as output):
            m.main()
        lines = output.getvalue().splitlines()
        selected = [line.split()[0] for line in lines if
                    len(line.split()) == 5 and
                    len(line.split()[0]) == 24]
        self.assertEqual(selected, self.seven())
        self.assertEqual(len(selected), 7)
        self.assertNotIn(b.RECOVERY_STOPPED_ID, selected)
        self.assertIn("seven-cell source-rejection recovery", output.getvalue())
        repo.assert_not_called()
        evaluate.assert_not_called()
        gh.assert_not_called()

    def test_release_preserves_closed_lock_fail_stop_and_manual_boundary(self):
        self.assertIs(m.V10_RECOVERY_SEVEN_RELEASED, True)
        self.assertEqual(m.V10_REVIEWED_BATCH_APPROVED_SHA256,
                         m.V10_REVIEWED_BATCH_FROZEN_SHA256)
        # Retain the original default-closed source-release regression: the
        # controls-only state must continue to reject all live recovery calls.
        with (mock.patch.object(m, "V10_RECOVERY_SEVEN_RELEASED", False),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate):
            with self.assertRaisesRegex(
                    RuntimeError, "seven-cell recovery requires separate reviewed owner release"):
                b.verify(m, 0, 7, False, recovery_seven=True)
            repo.assert_not_called()
            evaluate.assert_not_called()
        # This pure planning readback does not call model inference or dispatch.
        with (mock_git(),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate):
            plan = b.verify(m, 0, 7, False, recovery_seven=True)
            self.assertEqual([i for i, _ in plan["selected"]], self.seven())
            repo.assert_not_called()
            evaluate.assert_not_called()

    def test_manual_recovery_flag_alone_or_wrong_scope_rejected(self):
        for flags in (
            ["standalone.py", "--v10-recovery-seven"],
            self.options(maximum="8"),
            self.options(maximum="16"),
            self.options(maximum="32"),
            self.options(recursive=True),
            self.options(mixed=True),
            self.options(dry=False, publish=False),
        ):
            with self.subTest(flags=flags):
                with (mock.patch.object(m, "REF", "standalone-public-v10"),
                      mock.patch.object(m, "repo") as repo,
                      mock.patch.object(m, "evaluate") as evaluate,
                      mock.patch.object(sys, "argv", flags)):
                    with self.assertRaises((SystemExit, RuntimeError)):
                        m.main()
                    repo.assert_not_called()
                    evaluate.assert_not_called()
        with self.assertRaisesRegex(
                RuntimeError, "chunk index outside approved manifest"):
            b.verify(m, 1, 7, True, recovery_seven=True)

    def test_mutated_or_missing_ninth_receipt_never_authorises_seven(self):
        original = ROOT / "results/attempts" / (b.RECOVERY_STOPPED_ID + ".json")
        telemetry = ROOT / "results/telemetry" / (b.RECOVERY_STOPPED_ID + ".jsonl")
        source = json.loads(original.read_text())
        expected = {key: source[key] for key in
                    ("agent", "model", "task", "repetition", "configuration")}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rc = root / "results/attempts" / original.name
            rt = root / "results/telemetry" / telemetry.name
            rc.parent.mkdir(parents=True)
            rt.parent.mkdir(parents=True)
            shutil.copyfile(original, rc)
            shutil.copyfile(telemetry, rt)
            with mock.patch.object(m, "ROOT", root):
                self.assertEqual(
                    b._verified_rejected_receipt(m, b.RECOVERY_STOPPED_ID,
                                                 expected)["status"], "ungradeable")
                rc.write_text(json.dumps({**source, "status": "graded"}))
                with self.assertRaisesRegex(RuntimeError, "receipt bytes changed"):
                    b._verified_rejected_receipt(m, b.RECOVERY_STOPPED_ID, expected)
                shutil.copyfile(original, rc)
                rt.write_bytes(rt.read_bytes() + b"altered")
                with self.assertRaisesRegex(RuntimeError, "telemetry missing or changed"):
                    b._verified_rejected_receipt(m, b.RECOVERY_STOPPED_ID, expected)
                rc.unlink()
                with self.assertRaisesRegex(RuntimeError, "missing immutable ninth"):
                    b._verified_rejected_receipt(m, b.RECOVERY_STOPPED_ID, expected)

    def test_original_nine_paths_githistory_is_immutable(self):
        ids = self.manifest()["attempt_ids"][:8]
        with mock_git() as git:
            b._verify_recovery_baseline(m, ids, b.RECOVERY_STOPPED_ID)
        self.assertEqual(git.call_count, 2)
        self.assertEqual(git.call_args_list[0].args[0][:4],
                         ["git", "merge-base", "--is-ancestor",
                          b.RECOVERY_RESULT_BASELINE])
        diff = git.call_args_list[1].args[0]
        self.assertEqual(diff[:4],
                         ["git", "diff", "--quiet", b.RECOVERY_RESULT_BASELINE])
        self.assertEqual(len(diff[6:]), 26)  # 8×(receipt,patch,telemetry)+2
        self.assertNotIn("results/patches/" + b.RECOVERY_STOPPED_ID + ".patch", diff)
        with mock.patch.object(b.subprocess, "run",
                               return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(RuntimeError, "snapshot is not an ancestor"):
                b._verify_recovery_baseline(m, ids, b.RECOVERY_STOPPED_ID)
        with mock.patch.object(b.subprocess, "run",
                               side_effect=[SimpleNamespace(returncode=0),
                                            SimpleNamespace(returncode=1)]):
            with self.assertRaisesRegex(RuntimeError, "evidence changed"):
                b._verify_recovery_baseline(m, ids, b.RECOVERY_STOPPED_ID)

    def test_any_new_ungradeable_receipt_is_not_an_allowed_exception(self):
        target = self.seven()[0]
        expected = next(config for ident, config in
                        m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                m.V10_RUNNER_REVISION,
                                m.V10_REMAINING_CONFIGURATION)
                        if ident == target)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "results/attempts" / (target + ".json")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "attempt_id": target, **expected, "status": "ungradeable",
                "failure_categories": ["source_rejected"],
            }))
            with mock.patch.object(m, "ROOT", root):
                with self.assertRaisesRegex(RuntimeError, "invalid or unresolved"):
                    b._verified_receipt(m, target, expected)
                with self.assertRaisesRegex(RuntimeError, "unrecognised"):
                    b._verified_rejected_receipt(m, target, expected)

    def test_default_off_workflow_with_separate_exact_one_dispatch(self):
        master = MASTER.read_text()
        gate = RECOVERY_GATE.read_text()
        original = OLD_GATE.read_text()
        source = (ROOT / "scripts/matrix110/standalone.py").read_text()
        self.assertIn("V10_RECOVERY_SEVEN_RELEASED = True", source)
        self.assertIn("v10_recovery_seven:", master)
        self.assertIn("default: false", master)
        self.assertIn('if [[ "$V10_RECOVERY_SEVEN" == "true" &&', master)
        self.assertIn('flags+=(--v10-recovery-seven)', master)
        self.assertIn("authorise_recovery:", gate)
        self.assertIn("default: false", gate)
        self.assertIn("github.run_attempt == 1", gate)
        self.assertIn("fetch-depth: 0", gate)
        self.assertIn("persist-credentials: false", gate)
        preflight, dispatch = gate.split("  dispatch:", 1)
        self.assertNotIn("gh workflow run", preflight)
        self.assertIn("--dry-run", preflight)
        self.assertIn("--max-cells 7", preflight)
        self.assertIn("--v10-recovery-seven", preflight)
        self.assertIn("github.event_name == 'workflow_dispatch'", dispatch)
        self.assertIn("inputs.authorise_recovery == true", dispatch)
        self.assertEqual(dispatch.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn("-f max_cells=7", dispatch)
        self.assertIn("-f v10_recovery_seven=true", dispatch)
        self.assertIn("-f auto_continue=false", dispatch)
        self.assertNotIn("NVIDIA_API_KEY", gate)
        self.assertNotIn("v10_recovery_seven=true", original)
