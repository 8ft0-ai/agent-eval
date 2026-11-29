"""Offline regressions for benchmark source-only eligibility diagnostics."""
import runpy
import tempfile
from unittest import mock
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(ROOT / "scripts" / "hosted-screen.py"))


class SourceBoundaryTests(TestCase):
    def test_prompt_explicitly_states_source_only_contract(self):
        notice = module["SOURCE_ONLY_NOTICE"]
        self.assertIn("edit only files within src/", notice)
        self.assertIn("candidate is ungradeable", notice)
        runner = (ROOT / "scripts" / "hosted-screen.py").read_text()
        self.assertIn('prompt = (task / "instruction.md").read_text() + SOURCE_ONLY_NOTICE', runner)

    def test_outside_paths_preserved_without_patch_contents(self):
        result = module["source_scope_report"]([
            b"src/ledger/api.py",
            b"tests/test_contract.py",
            b"README.md",
            b"docs/notes.md",
        ])
        self.assertEqual(result["non_source_change_count"], 3)
        self.assertEqual(result["non_source_paths"],
                         ["tests/test_contract.py", "README.md", "docs/notes.md"])
        self.assertEqual(result["non_source_paths_omitted"], 0)

    def test_unsafe_names_are_redacted_and_path_list_bounded(self):
        changed = [b"src/ok.py", b"notes/secret-token.txt", b"bad\x00name"]
        changed.extend(f"tests/test_{n}.py".encode() for n in range(35))
        result = module["source_scope_report"](changed)
        self.assertEqual(result["non_source_change_count"], 37)
        self.assertEqual(result["non_source_paths"][:2], ["<redacted>", "<redacted>"])
        self.assertEqual(len(result["non_source_paths"]), 30)
        self.assertEqual(result["non_source_paths_omitted"], 7)

    def test_source_only_changes_have_no_rejection_diagnostics(self):
        result = module["source_scope_report"]([b"src/ledger/api.py"])
        self.assertEqual(result["non_source_change_count"], 0)
        self.assertEqual(result["non_source_paths"], [])

    def test_git_workspace_rejects_outside_file_without_exporting_patch(self):
        with tempfile.TemporaryDirectory(prefix="scope-test-") as tmp:
            root = Path(tmp)
            evidence = root / "evidence"
            evidence.mkdir()
            record = {"task": "feature.minimal_report_format_001"}

            def fake_agent(_root, work, _settings, _cli, _agent, _provider,
                           _key, candidate, prompt, _task):
                self.assertIn("edit only files within src/", prompt)
                (work / "tests" / "incidental.txt").write_text("generated file\n")
                candidate["clean_exit"] = True

            runner = module["run_score"]
            with mock.patch.dict(runner.__globals__, {"run_agent": fake_agent}):
                accepted = runner(root, root / "cli", "mini", "NVIDIA",
                                  "synthetic", evidence, record)
            self.assertFalse(accepted)
            self.assertEqual(record["patch_withheld"], "non_source_changes")
            self.assertEqual(record["non_source_change_count"], 1)
            self.assertEqual(record["non_source_paths"], ["tests/incidental.txt"])
            self.assertFalse((evidence / "result.patch").exists())
