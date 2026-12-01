"""V10 registration must not dispatch inference or alter accepted v7/v9 evidence."""
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/freeze-v10-lightning-runner.yml"


class V10FreezeTests(TestCase):
    def test_freeze_is_single_shot_on_own_main_path(self):
        text = WORKFLOW.read_text()
        self.assertIn("branches: [main]", text)
        self.assertIn("- .github/workflows/freeze-v10-lightning-runner.yml", text)
        self.assertIn("if: github.run_attempt == 1", text)
        self.assertIn("group: standalone-master", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("fetch-depth: 0", text)
        self.assertNotIn("workflow_dispatch:", text)

    def test_exact_reviewed_source_and_historical_evidence_are_preserved(self):
        text = WORKFLOW.read_text()
        for item in (
            "2370b8e0646922ee34a0f2fb0a41fcf646c4c29e",
            "bfe8a83314ff261e372cf5ab54cd612bdaa4a56e",
            "34553b200c0172cf5e35de844558d296967a635a",
            "d862ada762deefe2c534d5a92e0ce549a315b4ec",
            "fcfe616f129650984fff1a6abaee3569476a039b",
            "git merge-base --is-ancestor",
            "git diff --quiet",
            "verified_v7_completed_keys",
            "len(v9) == 28",
            "len(v7 | seen) == 105",
            '"graded": 22, "ungradeable": 4, "provider_blocked": 2',
            "tag=standalone-public-v10",
            "git tag \"$tag\" \"$reviewed\"",
            'test "$(tag_sha "$tag")" = "$reviewed"',
        ):
            self.assertIn(item, text)
        self.assertEqual(text.count("git push origin"), 1)

    def test_registration_contains_no_execution_or_provider_secrets(self):
        text = WORKFLOW.read_text()
        for forbidden in (
            "gh workflow run", "NVIDIA_API_KEY", "PILOT_API_KEY",
            "scripts/hosted-screen.py\n", "python3 scripts/matrix110/standalone.py",
            "--publish", "--auto-continue",
        ):
            self.assertNotIn(forbidden, text)
