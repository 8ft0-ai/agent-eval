"""Offline serial-benchmark planning, fail-closed dispatch recovery and scoreboard."""
import importlib.util
from pathlib import Path
import tempfile
from unittest import TestCase, mock

SOURCE = Path(__file__).resolve().parents[1] / "scripts/matrix110/serial.py"
spec = importlib.util.spec_from_file_location("matrix110", SOURCE)
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)


class SerialMatrixTests(TestCase):
    def test_cell_inventory(self):
        all_cells = list(matrix.cells(matrix.AGENTS, matrix.MODELS, False))
        pilots = list(matrix.cells(matrix.AGENTS, matrix.MODELS, True))
        self.assertEqual(len(all_cells), 440)
        self.assertEqual(len(pilots), 55)
        self.assertEqual(len(set(k for k, *_ in all_cells)), 440)

    def test_dispatch_intent_reconciled_without_duplicate_submission(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "journal.json"
            cell = {"public_baseline": 123, "status": "public_dispatch_intent", "agent": "goose", "model": "ultra", "task": matrix.TASKS[0]}
            state = {"cells": {"key": cell}}
            with mock.patch.object(matrix, "current_run_id", return_value=125), \
                 mock.patch.object(matrix, "gh", side_effect=AssertionError("duplicate dispatch")):
                self.assertEqual(matrix.submit(
                    state, path, cell, "public", matrix.PUBLIC,
                    matrix.PUBLIC_WORKFLOW, matrix.RUNNER, {"task": "ignored"}), 125)
            self.assertEqual(cell["public_id"], 125)
            self.assertIn("gradeable / attempted", path.with_suffix(".md").read_text())

    def test_ambiguous_workflow_match_rejected(self):
        with mock.patch.object(matrix, "runs", return_value=[
            {"databaseId": 101, "event": "workflow_dispatch", "headSha": matrix.RUNNER},
            {"databaseId": 102, "event": "workflow_dispatch", "headSha": matrix.RUNNER},
        ]):
            with self.assertRaisesRegex(RuntimeError, "Ambiguous"):
                matrix.current_run_id(matrix.PUBLIC, matrix.PUBLIC_WORKFLOW, 100, matrix.RUNNER)

    def test_sanitised_scoreboard(self):
        state = {"runner_sha": matrix.RUNNER, "cells": {"x": {
            "agent": "goose", "model": "ultra",
            "task": matrix.TASKS[0], "status": "graded", "score": 90,
            "public_id": 123, "grade_id": 456, "clean_exit": True,
            "provider_statuses": [200]}}}
        rendered = matrix.render(state)
        self.assertIn("90/90", rendered)
        self.assertIn("actions/runs/123", rendered)
        self.assertNotIn("result.patch", rendered)
