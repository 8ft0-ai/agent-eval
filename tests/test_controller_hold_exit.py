"""Regression tests: durable HOLD results must not yield green controller CI."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from scripts.matrix110 import standalone as matrix


class ControllerHoldExitTests(TestCase):
    def _run(self, blocked, auto_continue):
        runner_sha = "a" * 40
        config = {
            "protocol": matrix.PROTOCOL,
            "runner_revision": runner_sha,
            "configuration": "hold-exit-regression",
            "model": "ultra",
            "agent": "opencode",
            "task": matrix.TASKS[0],
            "repetition": 1,
        }
        ident = "0" * 24
        published = []

        def save(path, record, publish):
            assert publish
            published.append(json.loads(json.dumps(record)))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record))

        def evaluate(_repo, _ident, record, _sha, path, publish):
            record.update({
                "status": "graded",
                "grade": {"status": "graded", "visible_passed": 2, "visible_total": 2},
                "failure_categories": ["upstream_transport"] if blocked else [],
                "provider_statuses": [200, None, 200] if blocked else [200],
            })
            save(path, record, publish)

        def selected_queue(*_args):
            return iter([(ident, config)])

        argv = [str(matrix.SOURCE) if hasattr(matrix, "SOURCE") else "standalone.py",
                "--agents", "opencode", "--models", "ultra",
                "--tasks", matrix.TASKS[0],
                "--configuration", "hold-exit-regression",
                "--max-cells", "1", "--publish"]
        if auto_continue:
            argv.append("--auto-continue")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (mock.patch.object(matrix, "ROOT", root),
                  mock.patch.object(matrix, "queue", side_effect=selected_queue),
                  mock.patch.object(matrix, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(matrix, "revision", return_value=runner_sha),
                  mock.patch.object(matrix, "evaluate", side_effect=evaluate),
                  mock.patch.object(matrix, "save", side_effect=save),
                  mock.patch.object(matrix, "gh") as gh,
                  mock.patch.object(sys, "argv", argv)):
                if blocked:
                    with self.assertRaises(SystemExit) as failure:
                        matrix.main()
                    self.assertTrue(failure.exception.code)
                    self.assertIn("HOLD", str(failure.exception))
                else:
                    matrix.main()
                self.assertTrue(published)
                last = json.loads((root / "results/attempts" / (ident + ".json")).read_text())
                self.assertEqual(last["grade"]["visible_passed"], 2)
                if blocked:
                    self.assertEqual(last["status"], "provider_blocked")
                    self.assertEqual(last["reason"], "upstream_transport_failure")
                    self.assertEqual(published[-1], last)
                    gh.assert_not_called()
                else:
                    self.assertEqual(last["status"], "graded")
                    gh.assert_not_called()

    def test_graded_attempt_with_transport_error_publishes_hold_then_exits_nonzero(self):
        self._run(blocked=True, auto_continue=True)

    def test_clean_terminal_attempt_succeeds_without_auto_continue(self):
        self._run(blocked=False, auto_continue=False)

    def test_clean_terminal_attempt_with_auto_continue_finishes_without_queueing(self):
        self._run(blocked=False, auto_continue=True)

    def test_no_new_dispatch_on_no_op_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            with (mock.patch.object(matrix, "ROOT", Path(directory)),
                  mock.patch.object(matrix, "queue", return_value=iter(())),
                  mock.patch.object(matrix, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(matrix, "revision", return_value="a" * 40),
                  mock.patch.object(matrix, "gh") as gh,
                  mock.patch.object(sys, "argv", ["standalone.py",
                                                  "--agents", "opencode", "--models", "ultra",
                                                  "--tasks", matrix.TASKS[0],
                                                  "--max-cells", "1", "--publish",
                                                  "--auto-continue"])):
                matrix.main()
                gh.assert_not_called()
