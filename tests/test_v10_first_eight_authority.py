"""F1 regression: direct and repeated v10 controller entries cannot leave stage one."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m


class V10FirstEightAuthorityTests(TestCase):
    @staticmethod
    def prior_105():
        original = set(m.verified_v7_completed_keys())
        for path in (m.ROOT / "results/attempts").glob("*.json"):
            receipt = json.loads(path.read_text())
            if receipt.get("configuration") == m.V9_REMAINING_CONFIGURATION:
                original.add(m.combination_key(receipt))
        assert len(original) == 105
        return original

    @staticmethod
    def argv(max_cells="8", auto_continue=False, include_exclusion=True,
             configuration=None):
        args = [
            "standalone.py", "--agents", ",".join(m.AGENTS),
            "--models", ",".join(m.MODELS),
            "--tasks", ",".join(m.TASKS), "--repeats", "1",
            "--configuration", configuration or m.V10_REMAINING_CONFIGURATION,
            "--max-cells", max_cells, "--publish",
        ]
        if include_exclusion:
            args.append("--exclude-prior-105-completed")
        if auto_continue:
            args.append("--auto-continue")
        return args

    def test_first_stage_eight_are_stable_from_105_not_current_receipt_status(self):
        historical = self.prior_105()
        expected = [m.combination_key(conf)
                    for _, conf in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                           m.V10_RUNNER_REVISION,
                                           m.V10_REMAINING_CONFIGURATION)
                    if m.combination_key(conf) not in historical][:8]
        actual = m.v10_first_stage_keys(historical)
        self.assertEqual(actual, frozenset(expected))
        self.assertEqual(len(actual), 8)
        self.assertEqual(len(set(expected) & historical), 0)

    def test_direct_unbounded_or_recursive_v10_is_rejected_before_dispatch(self):
        historical = self.prior_105()
        for maximum, continue_flag in (("32", True), ("32", False),
                                        ("8", True), ("9", False),
                                        ("1", False)):
            with self.subTest(max_cells=maximum, auto_continue=continue_flag):
                with (mock.patch.object(m, "REF", "standalone-public-v10"),
                      mock.patch.object(m, "verified_prior_105_completed_keys",
                                        return_value=historical) as verifier,
                      mock.patch.object(m, "repo") as repo,
                      mock.patch.object(m, "evaluate") as evaluate,
                      mock.patch.object(sys, "argv",
                                        self.argv(maximum, continue_flag))):
                    with self.assertRaises(SystemExit) as err:
                        m.main()
                    self.assertNotEqual(err.exception.code, 0)
                    verifier.assert_not_called()
                    repo.assert_not_called()
                    evaluate.assert_not_called()

    def test_missing_scope_or_unexpected_runner_and_configuration_refused(self):
        for ref, include, config in (
            ("standalone-public-v10", False, m.V10_REMAINING_CONFIGURATION),
            ("standalone-public-v4", True, m.V10_REMAINING_CONFIGURATION),
            ("standalone-public-v10", True, "unreviewed-v10"),
        ):
            with self.subTest(ref=ref, exclude=include, config=config):
                with (mock.patch.object(m, "REF", ref),
                      mock.patch.object(m, "repo") as repo,
                      mock.patch.object(m, "evaluate") as evaluate,
                      mock.patch.object(sys, "argv",
                                        self.argv(include_exclusion=include,
                                                  configuration=config))):
                    with self.assertRaises(SystemExit) as err:
                        m.main()
                    self.assertNotEqual(err.exception.code, 0)
                    repo.assert_not_called()
                    evaluate.assert_not_called()

    def test_repeated_first_stage_cannot_dispatch_ninth_or_later_cell(self):
        historical = self.prior_105()
        allowed = m.v10_first_stage_keys(historical)
        evaluated = []

        def synthetic_evaluate(_repo, attempt_id, record, _sha, path, publish):
            self.assertTrue(publish)
            self.assertIn(m.combination_key(record), allowed)
            evaluated.append(m.combination_key(record))
            record.update(status="graded", failure_categories=[],
                          provider_statuses=[200])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, sort_keys=True))

        with tempfile.TemporaryDirectory() as temp:
            with (mock.patch.object(m, "ROOT", Path(temp)),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=historical),
                  mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(m, "revision", return_value=m.V10_RUNNER_REVISION),
                  mock.patch.object(m, "evaluate", side_effect=synthetic_evaluate),
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv", self.argv())):
                m.main()
                self.assertEqual(len(evaluated), 8)
                self.assertEqual(set(evaluated), allowed)
                # A second authorised-looking direct dispatch must stop at
                # exactly the same first-eight cohort, not start the next eight.
                m.main()
                self.assertEqual(len(evaluated), 8)
                gh.assert_not_called()
                receipt_count = len(list((Path(temp) / "results/attempts").glob("*.json")))
                self.assertEqual(receipt_count, 8)

    def test_all_v10_workflow_entrypoints_enforce_same_boundary(self):
        root = Path(__file__).resolve().parents[1]
        master = (root / ".github/workflows/matrix-controller.yml").read_text()
        gate = (root / ".github/workflows/v10-continuation-gate.yml").read_text()
        source = (root / "scripts/matrix110/standalone.py").read_text()
        self.assertIn('if [[ "$MAX_CELLS" != "8" || "$AUTO_CONTINUE" != "false" ]]', master)
        self.assertIn("v10 first-stage requires max_cells=8 and auto_continue=false", master)
        self.assertIn("V10_FIRST_STAGE_CELLS = 8", source)
        self.assertIn("if first_stage is not None and key not in first_stage:", source)
        self.assertIn("v10 first-eight stage exhausted", source)
        self.assertIn("args.max_cells != V10_FIRST_STAGE_CELLS or args.auto_continue", source)
        self.assertIn("--repeats 1 --max-cells 8 --dry-run", gate)
        self.assertIn("-f max_cells=8", gate)
        self.assertIn("-f auto_continue=false", gate)
