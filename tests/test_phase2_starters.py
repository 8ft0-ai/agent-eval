"""Offline qualification of trusted, intentionally defective starter fixtures.

These tests do not run submitted candidate code, constitute hidden grading,
or provide live-execution authority.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("phase2_materialise", ROOT / "scripts/phase2/materialise.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)

class Phase2StarterTests(unittest.TestCase):
    def test_manifest_matches_catalogue(self):
        manifest = json.loads((ROOT / "docs/phase2-design-candidate.json").read_text())
        tasks = fixture.load_tasks()
        self.assertEqual(set(tasks), {c["task"] for c in manifest["cells"]})
        self.assertFalse(manifest["dispatch_authorised"])
        self.assertEqual(len(manifest["cells"]), 96)

    def test_baselines_have_positive_and_negative_controls(self):
        for task_id, task in fixture.load_tasks().items():
            with self.subTest(task=task_id), tempfile.TemporaryDirectory() as tmp:
                dest = fixture.materialise(task_id, Path(tmp) / "starter")
                self.assertEqual({p.name for p in dest.iterdir()}, {"README.md", *task["files"]})
                # -v emits one status per test; require two completed assertions,
                # one pass and one ordinary failure/error, not a broken import.
                run = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", "-v", "test_smoke"],
                    cwd=dest, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(run.returncode, 1, run.stderr)
                rows = [line for line in run.stderr.splitlines() if line.startswith("test_") and " ... " in line]
                self.assertEqual(len(rows), 2, run.stderr)
                self.assertEqual(sum(line.endswith(" ... ok") for line in rows), 1, run.stderr)
                self.assertEqual(sum(line.endswith((" ... FAIL", " ... ERROR")) for line in rows), 1, run.stderr)
                self.assertIn("Ran 2 tests", run.stderr)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                fixture.materialise(next(iter(fixture.load_tasks())), Path(tmp))
