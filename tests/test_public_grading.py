"""No network or secrets: public grading protocol and fork-safety contracts."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
GRADER = ROOT / 'scripts/grading/public_grade.py'
spec = importlib.util.spec_from_file_location('standalone_grader', GRADER)
grader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grader)


class PublicGraderTests(unittest.TestCase):
    def test_exact_frozen_task_inventory(self):
        self.assertEqual(len(grader.TASKS), 8)
        for task in grader.TASKS.values():
            root = ROOT / 'tasks/engineering' / task
            self.assertTrue((root / 'repo_before').is_dir())
            self.assertTrue((root / 'visible_tests').is_dir())
            self.assertFalse((root / 'hidden_tests').exists())
            self.assertFalse((root / 'oracle.patch').exists())

    def test_container_isolation(self):
        host = GRADER.read_text()
        for flag in ('--network', 'none', '--read-only', '--cap-drop', 'ALL',
                     'no-new-privileges', '--pids-limit', '--memory', '--user'):
            self.assertIn(flag, host)
        self.assertNotIn('--privileged', host)
        self.assertNotIn('--network host', host)
        self.assertNotIn('opencode-eval', host)
        self.assertNotIn('agent-runner', host)

    def test_public_grade_protocol_distinct_from_private(self):
        source = (ROOT / 'scripts/grading/grade_inside.py').read_text()
        self.assertIn('public_visible_v1', source)
        self.assertIn('visible_passed', source)
        self.assertIn('test_integrity_failure', source)
        self.assertNotIn('hidden_tests', source)

    def test_build_diagnostics_are_allowlisted_not_raw(self):
        self.assertEqual(grader.build_failure_category(b"toomanyrequests: secret=not-emitted"),"registry_rate_limit")
        self.assertEqual(grader.build_failure_category(b"lookup registry: no such host"),"network_dns")
        self.assertEqual(grader.build_failure_category(b"unexpected secret"),"unclassified_build_failure")

    def test_forkable_workflow(self):
        workflow = (ROOT / '.github/workflows/standalone-eval.yml').read_text()
        self.assertIn('permissions:\n  contents: read', workflow)
        self.assertIn('secrets.NVIDIA_API_KEY', workflow)
        self.assertIn('public_grade.py', workflow)
        self.assertNotIn('8ft0-ai/', workflow)
        self.assertNotIn('opencode-eval', workflow)
        self.assertNotIn('OPENROUTER_API_KEY', workflow)


if __name__ == '__main__':
    unittest.main()
