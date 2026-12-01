"""Offline safety assertions for the approved 348-cell v9 continuation."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / ".github/workflows/resume-v9-after-92.yml"
CONTROLLER = ROOT / ".github/workflows/matrix-controller.yml"
SOURCE = ROOT / "scripts/matrix110/standalone.py"


class Resume348SafetyTests(unittest.TestCase):
    def test_merge_triggered_once_and_serial(self):
        workflow = LAUNCHER.read_text()
        self.assertIn("branches: [main]", workflow)
        self.assertIn("- .github/workflows/resume-v9-after-92.yml", workflow)
        self.assertIn("if: github.run_attempt == 1", workflow)
        self.assertIn("group: standalone-master", workflow)
        self.assertIn("cancel-in-progress: false", workflow)
        self.assertIn("fetch-depth: 0", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("NVIDIA_API_KEY", workflow)

    def test_existing_92_are_pinned_and_reconciled_before_dispatch(self):
        workflow = LAUNCHER.read_text()
        before, dispatch = workflow.split("      - name: Dispatch existing serial fail-stop controller", 1)
        for required in (
            "84c1d5a7cae6d09affffe3ee0e75ad1c26dd1d5b",
            "34553b200c0172cf5e35de844558d296967a635a",
            "d862ada762deefe2c534d5a92e0ce549a315b4ec",
            "fcfe616f129650984fff1a6abaee3569476a039b",
            "git merge-base --is-ancestor",
            "git diff --quiet",
            "verified_v7_completed_keys",
            "len(frozen) == 77",
            "len(cohort) == 15",
            'r.get("status") in m.TERMINAL',
            '"graded": 11, "ungradeable": 3, "provider_blocked": 1',
            "f7697d9487f79a5b17036376",
            "46548996987",
            "upstream_transport_failure",
            "source_patch_sha256",
            "440 - len(frozen) - len(keys) == 348",
            "published report census mismatch",
        ):
            self.assertIn(required, before)
        self.assertNotIn("gh workflow run", before)
        self.assertNotIn("gh workflow run standalone-eval.yml", workflow)

    def test_dispatch_reuses_frozen_complete_grid_and_fail_stop(self):
        workflow = LAUNCHER.read_text()
        dispatch = workflow.split("      - name: Dispatch existing serial fail-stop controller", 1)[1]
        self.assertEqual(workflow.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn("gh workflow run matrix-controller.yml --ref main", dispatch)
        self.assertIn("-f agents=opencode,mini,cline,goose,pi,copilot,claude,continue,qwen,codex,aider", dispatch)
        self.assertIn("-f models=ultra,lightning,bolt,super,minimax", dispatch)
        self.assertIn("-f repeats=1", dispatch)
        self.assertIn("-f configuration=full-440-v9-remaining-20261201", dispatch)
        self.assertIn("-f max_cells=8 -f auto_continue=true", dispatch)
        master = CONTROLLER.read_text()
        source = SOURCE.read_text()
        self.assertIn("flags+=(--exclude-v7-completed)", master)
        self.assertIn("standalone-public-v9", master)
        self.assertIn("if record[\"status\"] in TERMINAL:", source)
        self.assertIn('if record["status"] in {"setup_blocked", "provider_blocked"', source)
        self.assertIn("if blocked:", source)
        self.assertIn('raise SystemExit("HOLD: controller stopped after publishing terminal evidence")', source)
        self.assertIn("if args.auto_continue and done > 0:", source)


if __name__ == "__main__":
    unittest.main()
