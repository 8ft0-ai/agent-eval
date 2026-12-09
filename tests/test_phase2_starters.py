"""Offline qualification of trusted, intentionally defective starter fixtures.

These tests do not run submitted candidate code, constitute hidden grading,
or provide live-execution authority.
"""
import importlib.util
import json
from itertools import product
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
        agents = ("pi", "cline", "opencode", "deepseek")
        models = ("lightning", "ultra", "super")
        task_ids = tuple(tasks)
        cells = manifest["cells"]
        self.assertEqual(len(cells), 96)
        actual = [(c["agent"], c["model"], c["task"], c["repetition"]) for c in cells]
        expected = set(product(agents, models, task_ids, (1,)))
        self.assertEqual(len(set(actual)), 96)
        self.assertEqual(set(actual), expected)
        for i, cell in enumerate(cells):
            block, position = divmod(i, 12)
            pair = (block + 5 * position) % 12
            self.assertEqual(cell, dict(ordinal=i+1, block=block+1,
                agent=agents[pair // 3], model=models[pair % 3],
                task=task_ids[(block+pair) % 8], repetition=1))
        self.assertEqual(manifest["configuration"], "phase2-design-candidate-v3")
        for field in ("runner_revision", "task_revisions", "grader_revision", "route_identity_receipts"):
            self.assertIsNone(manifest[field])
        for field in ("provider_request_cap", "token_cap"):
            self.assertIsNone(manifest["resource_limits"][field])

    def test_baselines_have_positive_and_negative_controls(self):
        for task_id, task in fixture.load_tasks().items():
            with self.subTest(task=task_id), tempfile.TemporaryDirectory() as tmp:
                dest = fixture.materialise(task_id, Path(tmp) / "starter")
                self.assertEqual({p.name for p in dest.iterdir()}, {"README.md", *task["files"]})
                # Require two working regression checks and one behavioural failure,
                # not an import failure or an unexpected exception.
                run = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", "-v", "test_smoke"],
                    cwd=dest, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(run.returncode, 1, run.stderr)
                rows = [line for line in run.stderr.splitlines() if line.startswith("test_") and " ... " in line]
                self.assertEqual(len(rows), 3, run.stderr)
                self.assertEqual(sum(line.endswith(" ... ok") for line in rows), 2, run.stderr)
                self.assertEqual(sum(line.endswith(" ... FAIL") for line in rows), 1, run.stderr)
                self.assertIn("Ran 3 tests", run.stderr)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                fixture.materialise(next(iter(fixture.load_tasks())), Path(tmp))
