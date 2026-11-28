"""Offline, network-free coverage and recovery tests for the public controller."""
import importlib.util
from pathlib import Path
from unittest import TestCase, mock

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/matrix110/standalone.py'
spec = importlib.util.spec_from_file_location('standalone_matrix', SOURCE)
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)


class StandaloneMatrixTests(TestCase):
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

    def test_fork_uses_own_repo(self):
        source = SOURCE.read_text()
        self.assertIn('gh("repo", "view"', source)
        self.assertNotIn('8ft0-ai/', source)
        self.assertNotIn('opencode-eval', source)
        self.assertIn('dispatch_intent', source)
