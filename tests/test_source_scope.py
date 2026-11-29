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


class ControllerPublicationTests(TestCase):
    def test_synthetic_rejection_is_persisted_without_patch_or_grade(self):
        """Exercise actual controller reconciliation with committed-style JSONL."""
        import importlib.util
        import json

        path = ROOT / "scripts" / "matrix110" / "standalone.py"
        spec = importlib.util.spec_from_file_location("standalone_scope_test", path)
        matrix = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(matrix)
        revision = "a" * 40
        run_id = 999
        events = [json.loads(line) for line in (
            ROOT / "docs" / "telemetry-synthetic.jsonl").read_text().splitlines()[:4]]
        events[2]["data"]["run_id"] = str(run_id)
        stream = matrix.telemetry_encode(events)
        scope = {"non_source_change_count": 2,
                 "non_source_paths": ["docs/notes.md", "tests/test_extra.py"],
                 "non_source_paths_omitted": 0}
        receipt = {
            "agent": "mini", "model_profile": "ultra",
            "source_revision": revision, "run_id": str(run_id),
            "provider": "NVIDIA", "mode": "score",
            "task": "feature.minimal_report_format_001",
            "requested_model": "nvidia/test",
            "upstream_requests": 1,
            "provider_statuses": [200], "reported_models": ["nvidia/test"],
            "telemetry_sha256": matrix.telemetry_digest(stream),
            "telemetry_event_count": 4,
            "telemetry_schema_version": "agent_eval_v2",
            "tool_instrumentation": "unavailable",
            "patch_withheld": "non_source_changes", **scope,
        }
        record = {"agent": "mini", "model": "ultra", "run_id": run_id,
                  "task": receipt["task"], "status": "running"}
        with tempfile.TemporaryDirectory(prefix="controller-rejection-") as tmp:
            root = Path(tmp)
            destination = root / "attempt.json"
            candidate = {"run.json": json.dumps(receipt).encode(),
                         "telemetry.jsonl": stream}
            def download(_repository, _run_id, name):
                return candidate if name.startswith("candidate-") else None
            def save(path, data, publish):
                self.assertFalse(publish)
                path.write_text(json.dumps(data))

            with mock.patch.object(matrix, "ROOT", root), \
                    mock.patch.object(matrix, "wait", return_value={
                        "headSha": revision, "event": "workflow_dispatch",
                        "conclusion": "failure"
                    }), \
                    mock.patch.object(matrix, "download", side_effect=download), \
                    mock.patch.object(matrix, "save", side_effect=save):
                matrix.evaluate("owner/fork", "anomaly-synthetic", record,
                                revision, destination)

            published = json.loads(destination.read_text())
            self.assertEqual(published["status"], "ungradeable")
            self.assertEqual(published["reason"], "non_source_changes")
            self.assertEqual(published["non_source_change_count"], 2)
            self.assertEqual(published["non_source_paths"], scope["non_source_paths"])
            self.assertEqual(published["non_source_paths_omitted"], 0)
            self.assertNotIn("grade", published)
            self.assertTrue((root / "results" / "telemetry" /
                             "anomaly-synthetic.jsonl").is_file())
            self.assertFalse((root / "results" / "patches").exists())

    def test_controller_rejects_invalid_scope_diagnostic_paths(self):
        source = (ROOT / "scripts" / "matrix110" / "standalone.py").read_text()
        self.assertIn('p.startswith("/")', source)
        self.assertIn('".." in p.split("/")', source)
