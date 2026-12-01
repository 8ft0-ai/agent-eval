"""Offline safety checks for the authorised final-350 v9 continuation bootstrap."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/resume-v9-after-90.yml"


class TestV9After90Resume(unittest.TestCase):
    def test_one_shot_main_only_serial_workflow(self):
        text = WORKFLOW.read_text()
        self.assertIn("branches: [main]", text)
        self.assertIn("- .github/workflows/resume-v9-after-90.yml", text)
        self.assertIn("if: github.run_attempt == 1", text)
        self.assertIn("group: standalone-master", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("ref: main", text)
        self.assertIn("fetch-depth: 0", text)
        self.assertIn("git merge-base --is-ancestor", text)
        self.assertIn('"git", "show", baseline + ":"', text)
        self.assertNotIn("NVIDIA_API_KEY", text)
        self.assertNotIn("run_id=46540641491", text)

    def test_existing_90_are_verified_and_frozen(self):
        text = WORKFLOW.read_text()
        for frozen in (
            "51b179142d1b48e3075edd600da596de0c9b898c",
            "34553b200c0172cf5e35de844558d296967a635a",
            "d862ada762deefe2c534d5a92e0ce549a315b4ec",
            "fcfe616f129650984fff1a6abaee3569476a039b",
            "full-440-v9-remaining-20261201",
            "standalone-public-v9",
            "verified_v7_completed_keys",
            "len(cohort) == len(keys) == 13",
            "sum(r[\"status\"] == \"graded\" for r in cohort) == 11",
            "sum(r[\"status\"] == \"ungradeable\" for r in cohort) == 2",
            "440 - len(frozen) - len(cohort) == 350",
            "git diff --quiet",
            "results/attempts",
        ):
            self.assertIn(frozen, text)

    def test_first_eight_are_serial_without_auto_continue(self):
        text = WORKFLOW.read_text()
        section = text.split("      - name: Execute exactly one serial eight-cell gate", 1)[1].split(
            "      - name: Verify eight new independent outcomes", 1)[0]
        self.assertIn("--exclude-v7-completed --max-cells 8 --publish", section)
        self.assertNotIn("--auto-continue", section)
        self.assertNotIn("gh workflow run", section)
        self.assertIn("--agents opencode,mini,cline,goose,pi,copilot,claude,continue,qwen,codex,aider", section)
        self.assertIn("--models ultra,lightning,bolt,super,minimax", section)

    def test_gate_checks_terminal_results_provenance_and_reports(self):
        text = WORKFLOW.read_text()
        section = text.split("      - name: Verify eight new independent outcomes", 1)[1].split(
            "      - name: Authorised serial continuation", 1)[0]
        for expected in (
            "len(cohort) == 21",
            "len(old) == 13 and len(new) == 8",
            'r["status"] in {"graded", "ungradeable"}',
            "historical receipt mutated",
            "model_identity_qualification",
            "provider_hold_reason(r) is None",
            'r.get("clean_exit") is True',
            "agent_eval_v2",
            "grade_sha256",
            "patch_sha256",
            "reports/attempts.csv",
            "reports/matrix.md",
            "HOLD: published reports do not reconcile",
        ):
            self.assertIn(expected, section)
        self.assertNotIn("gh workflow run", section)
        self.assertNotIn("--auto-continue", section)

    def test_only_verified_batch_can_enable_existing_controller(self):
        text = WORKFLOW.read_text()
        phase = text.split("      - name: Authorised serial continuation", 1)[1]
        self.assertIn("gh workflow run matrix-controller.yml --ref main", phase)
        self.assertIn("-f configuration=full-440-v9-remaining-20261201", phase)
        self.assertIn("-f max_cells=8 -f auto_continue=true", phase)
        self.assertNotIn("--ref standalone-public-v9", phase)
        self.assertEqual(text.count("gh workflow run matrix-controller.yml"), 1)


if __name__ == "__main__":
    unittest.main()
