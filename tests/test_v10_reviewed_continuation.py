"""Fail-closed regression coverage for separately reviewed v10 continuation."""
import json
import sys
import tempfile
import io
from contextlib import redirect_stdout
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / ".github/workflows/matrix-controller.yml"
GATE = ROOT / ".github/workflows/v10-reviewed-continuation.yml"
OLD_GATE = ROOT / ".github/workflows/v10-continuation-gate.yml"


class ReviewedV10ContinuationTests(TestCase):
    @staticmethod
    def historical():
        prior = set(m.verified_v7_completed_keys())
        for path in (m.ROOT / "results/attempts").glob("*.json"):
            receipt = json.loads(path.read_text())
            if receipt.get("configuration") == m.V9_REMAINING_CONFIGURATION:
                prior.add(m.combination_key(receipt))
        assert len(prior) == 105
        return prior

    @staticmethod
    def reviewed_later_keys(prior):
        """Explicitly permit only the frozen manifest prefix in history tests.

        Runtime dispatch without --v10-reviewed-batch still rejects these
        newly persisted receipts; tests do not grant execution authority.
        """
        manifest = json.loads((ROOT / "scripts/matrix110/v10_reviewed_batch.json").read_text())
        ordered = [c for _, c in m.queue(
            m.AGENTS, m.MODELS, m.TASKS, 1,
            m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
            if m.combination_key(c) not in prior]
        last = manifest["accepted_first_passes"] - 105 + len(manifest["attempt_ids"])
        return frozenset(m.combination_key(c) for c in ordered[24:last])

    @staticmethod
    def argv(*, max_cells="8", continuation=False, auto=False, exclusion=True):
        args = ["standalone.py", "--agents", ",".join(m.AGENTS),
                "--models", ",".join(m.MODELS), "--tasks", ",".join(m.TASKS),
                "--repeats", "1", "--max-cells", max_cells,
                "--configuration", m.V10_REMAINING_CONFIGURATION, "--publish"]
        if exclusion:
            args.append("--exclude-prior-105-completed")
        if continuation:
            args.append("--v10-continuation-approved")
        if auto:
            args.append("--auto-continue")
        return args

    def test_real_first_eight_receipts_hashes_and_baseline_are_reconciled(self):
        prior = self.historical()
        # Use an isolated snapshot of the actual frozen eight, rather than
        # coupling this historical acceptance to future live outcomes.
        with tempfile.TemporaryDirectory() as d:
            self.prepare_accepted_first_eight(Path(d), prior)
            with (mock.patch.object(m, "ROOT", Path(d)),
                  mock.patch.object(m.subprocess, "run",
                      return_value=SimpleNamespace(returncode=0)) as git):
                keys = m.verified_v10_first_eight_acceptance(
                    prior, allow_fourth=True,
                    permitted_later_keys=self.reviewed_later_keys(prior))
        self.assertEqual(keys, m.v10_first_stage_keys(prior))
        self.assertEqual(len(keys), 8)
        self.assertEqual(git.call_count, 2)
        self.assertEqual(git.call_args_list[0].args[0][:4],
                         ["git", "merge-base", "--is-ancestor",
                          m.V10_FIRST_EIGHT_ACCEPTED_BASELINE])
        command = git.call_args_list[1].args[0]
        self.assertEqual(command[:5], ["git", "diff", "--quiet",
                                      m.V10_FIRST_EIGHT_ACCEPTED_BASELINE, "HEAD"])
        self.assertEqual(command[5], "--")
        self.assertEqual(len(command[6:]), 8 * 3)

    def test_missing_or_modified_original_eight_are_fail_closed(self):
        prior = self.historical()
        with tempfile.TemporaryDirectory() as d:
            self.prepare_accepted_first_eight(Path(d), prior)
            with (mock.patch.object(m, "ROOT", Path(d)),
                  mock.patch.object(m.subprocess, "run",
                      return_value=SimpleNamespace(returncode=1))):
                with self.assertRaisesRegex(RuntimeError, "baseline not an ancestor"):
                    m.verified_v10_first_eight_acceptance(
                        prior, allow_fourth=True,
                        permitted_later_keys=self.reviewed_later_keys(prior))
            with (mock.patch.object(m, "ROOT", Path(d)),
                  mock.patch.object(m.subprocess, "run",
                      side_effect=[SimpleNamespace(returncode=0),
                                   SimpleNamespace(returncode=1)])):
                with self.assertRaisesRegex(RuntimeError, "evidence paths changed"):
                    m.verified_v10_first_eight_acceptance(
                        prior, allow_fourth=True,
                        permitted_later_keys=self.reviewed_later_keys(prior))

    def test_unapproved_unbounded_or_recursive_v10_is_rejected(self):
        prior = self.historical()
        for maximum, continuation, auto in (
                ("32", True, True), ("32", True, False),
                ("9", True, False), ("8", False, True),
                ("8", True, True)):
            with self.subTest(maximum=maximum, continuation=continuation, auto=auto):
                with (mock.patch.object(m, "REF", "standalone-public-v10"),
                      mock.patch.object(m, "verified_prior_105_completed_keys",
                                        return_value=prior) as verifier,
                      mock.patch.object(m, "repo") as repo,
                      mock.patch.object(m, "evaluate") as evaluate,
                      mock.patch.object(sys, "argv",
                                        self.argv(max_cells=maximum,
                                                  continuation=continuation,
                                                  auto=auto))):
                    with self.assertRaises(SystemExit) as err:
                        m.main()
                    self.assertNotEqual(err.exception.code, 0)
                    verifier.assert_not_called()
                    repo.assert_not_called()
                    evaluate.assert_not_called()

    def test_direct_dispatch_never_enables_recursive_next_eight(self):
        prior = self.historical()
        self.assertIs(m.V10_CONTINUATION_RELEASED, True)
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "verified_prior_105_completed_keys",
                                return_value=prior) as verifier,
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(sys, "argv",
                                self.argv(continuation=True, auto=True))):
            with self.assertRaises(SystemExit) as err:
                m.main()
            self.assertNotEqual(err.exception.code, 0)
            verifier.assert_not_called()
            repo.assert_not_called()
            evaluate.assert_not_called()

    def test_scope_mismatch_cannot_enable_continuation(self):
        for runner, exclusion in (
                ("standalone-public-v4", True),
                ("standalone-public-v10", False)):
            with (mock.patch.object(m, "REF", runner),
                  mock.patch.object(m, "repo") as repo,
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(sys, "argv",
                                    self.argv(continuation=True, exclusion=exclusion))):
                with self.assertRaises(SystemExit):
                    m.main()
                repo.assert_not_called()
                evaluate.assert_not_called()

    def test_manual_release_runs_only_next_eight_and_preserves_first_eight(self):
        prior = self.historical()
        original = m.v10_first_stage_keys(prior)
        executed = []

        def simulate(_repo, ident, record, _sha, path, publish):
            self.assertTrue(publish)
            self.assertNotIn(m.combination_key(record), original)
            self.assertNotIn(m.combination_key(record), prior)
            executed.append(m.combination_key(record))
            record.update(status="graded", failure_categories=[],
                          provider_statuses=[200])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record))

        expected = [m.combination_key(config)
                    for _, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                             m.V10_RUNNER_REVISION,
                                             m.V10_REMAINING_CONFIGURATION)
                    if m.combination_key(config) not in prior][8:16]
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "results/attempts"
            folder.mkdir(parents=True)
            original_paths = []
            for ident, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                         m.V10_RUNNER_REVISION,
                                         m.V10_REMAINING_CONFIGURATION):
                if m.combination_key(config) in original:
                    path = folder / (ident + ".json")
                    path.write_text(json.dumps({"attempt_id": ident, **config,
                                                "status": "graded"}))
                    original_paths.append(path)
            frozen = [p.read_bytes() for p in original_paths]
            with (mock.patch.object(m, "ROOT", Path(d)),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "V10_CONTINUATION_RELEASED", True),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m, "verified_v10_first_eight_acceptance",
                                    return_value=original) as accepted,
                  mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(m, "revision", return_value=m.V10_RUNNER_REVISION),
                  mock.patch.object(m, "evaluate", side_effect=simulate),
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv", self.argv(continuation=True))):
                m.main()
                accepted.assert_called_once_with(prior)
                self.assertEqual(executed, expected)
                self.assertEqual([p.read_bytes() for p in original_paths], frozen)
                gh.assert_not_called()
                self.assertEqual(len(list(folder.glob("*.json"))), 16)

    @classmethod
    def prepare_accepted_first_eight(cls, directory, prior):
        """Use genuine frozen receipts/patches/telemetry; no provider calls."""
        first = m.v10_first_stage_keys(prior)
        for ident, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                     m.V10_RUNNER_REVISION,
                                     m.V10_REMAINING_CONFIGURATION):
            if m.combination_key(config) not in first:
                continue
            for folder, suffix in (("attempts", ".json"),
                                   ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                relative = Path("results") / folder / (ident + suffix)
                target = directory / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(m.ROOT / relative, target)
        next_cell = next(
            (ident, config) for ident, config in
            m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                    m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
            if m.combination_key(config) not in prior | first
        )
        return next_cell

    def test_every_persisted_continuation_hold_blocks_next_dispatch(self):
        prior = self.historical()
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            ident, config = self.prepare_accepted_first_eight(location, prior)
            path = location / "results/attempts" / (ident + ".json")
            for status in sorted(m.V10_UNRESOLVED_HOLD_STATES):
                with self.subTest(status=status):
                    path.write_text(json.dumps({
                        "attempt_id": ident, **config, "status": status,
                        "reason": "synthetic_persisted_hold",
                    }))
                    with (mock.patch.object(m, "ROOT", location),
                          mock.patch.object(m, "REF", "standalone-public-v10"),
                          mock.patch.object(m, "V10_CONTINUATION_RELEASED", True),
                          mock.patch.object(m, "verified_prior_105_completed_keys",
                                            return_value=prior),
                          mock.patch.object(m.subprocess, "run",
                                            return_value=SimpleNamespace(returncode=0)),
                          mock.patch.object(m, "repo") as repo,
                          mock.patch.object(m, "evaluate") as evaluate,
                          mock.patch.object(m, "gh") as gh,
                          mock.patch.object(sys, "argv",
                                            self.argv(continuation=True))):
                        with self.assertRaisesRegex(
                                RuntimeError, "unresolved prior v10 continuation"):
                            m.main()
                        repo.assert_not_called()
                        evaluate.assert_not_called()
                        gh.assert_not_called()
            # A graded interim receipt can be published before HOLD override;
            # transport evidence must still block subsequent dispatch.
            path.write_text(json.dumps({
                "attempt_id": ident, **config, "status": "graded",
                "failure_categories": ["upstream_transport"],
                "provider_statuses": [200, None],
            }))
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "V10_CONTINUATION_RELEASED", True),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(m, "repo") as repo,
                  mock.patch.object(sys, "argv",
                                    self.argv(continuation=True))):
                with self.assertRaisesRegex(RuntimeError, "unresolved prior v10 continuation"):
                    m.main()
                evaluate.assert_not_called()
                repo.assert_not_called()

    def test_reentry_after_recorded_transport_hold_cannot_run_next_cell(self):
        prior = self.historical()
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            ident, config = self.prepare_accepted_first_eight(location, prior)

            def persist(path, record, publish=False):
                self.assertTrue(publish)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(record))

            def blocked_evaluate(_repository, attempt, record, _sha, path, publish):
                self.assertEqual(attempt, ident)
                self.assertEqual(m.combination_key(record),
                                 m.combination_key(config))
                record.update(status="graded",
                              failure_categories=["upstream_transport"],
                              provider_statuses=[200, None])
                persist(path, record, publish)

            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "V10_CONTINUATION_RELEASED", True),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(m, "revision",
                                    return_value=m.V10_RUNNER_REVISION),
                  mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(m, "evaluate", side_effect=blocked_evaluate)
                                    as evaluate,
                  mock.patch.object(m, "save", side_effect=persist),
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv",
                                    self.argv(continuation=True))):
                # First authorised call records a durable provider HOLD, and
                # stops without scheduling the next master invocation.
                with self.assertRaises(SystemExit) as first:
                    m.main()
                self.assertIn("HOLD", str(first.exception))
                self.assertEqual(evaluate.call_count, 1)
                persisted = json.loads((location / "results/attempts" /
                                        (ident + ".json")).read_text())
                self.assertEqual(persisted["status"], "provider_blocked")
                gh.assert_not_called()
                # A fresh manual/recursive invocation may not skip the blocked
                # terminal receipt and run the next available combination.
                with self.assertRaisesRegex(RuntimeError,
                                            "unresolved prior v10 continuation"):
                    m.main()
                self.assertEqual(evaluate.call_count, 1)
                gh.assert_not_called()


    def test_next_eight_fixed_cohort_and_no_moving_window(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        next_eight = m.v10_next_eight_stage_keys(prior, first)
        self.assertEqual(len(next_eight), 8)
        self.assertFalse(next_eight & first)
        self.assertFalse(next_eight & prior)
        self.assertEqual(next_eight, frozenset(m.V10_NEXT_EIGHT_COHORT))
        self.assertEqual([k[1] for k in m.V10_NEXT_EIGHT_COHORT],
                         ["cline", "cline", *["goose"] * 6])
        self.assertEqual([k[2] for k in m.V10_NEXT_EIGHT_COHORT],
                         [*m.TASKS[6:8], *m.TASKS[:6]])
        self.assertEqual(set(k[0] for k in next_eight), {"lightning"})
        self.assertEqual(m.v10_next_eight_stage_keys(prior), next_eight)
        with self.assertRaisesRegex(RuntimeError, "next-eight Lightning cohort"):
            m.v10_next_eight_stage_keys(prior - {next(
                m.combination_key(config) for _, config in
                m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                        m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                if m.combination_key(config) in prior)}, first)

    def test_v10_dry_run_previews_only_genuine_next_eight(self):
        prior = self.historical()
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            self.prepare_accepted_first_eight(location, prior)
            output = io.StringIO()
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(m, "repo") as repo,
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv",
                                    self.argv(continuation=True) + ["--dry-run"]),
                  redirect_stdout(output)):
                m.main()
            rows = [line.split() for line in output.getvalue().splitlines()
                    if len(line.split()) == 5 and line.split()[1] in ("cline", "goose")]
            self.assertEqual(len(rows), 8)
            self.assertEqual(
                [(row[2], row[1], row[3], int(row[4])) for row in rows],
                list(m.V10_NEXT_EIGHT_COHORT))
            frozen_ids = {
                ident for ident, config in
                m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                        m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                if m.combination_key(config) in m.V10_NEXT_EIGHT_COHORT
            }
            self.assertEqual(set(row[0] for row in rows), frozen_ids)
            repo.assert_not_called()
            evaluate.assert_not_called()
            gh.assert_not_called()

    def test_repeated_next_eight_cannot_advance_to_seventeenth(self):
        prior = self.historical()
        stage = m.v10_next_eight_stage_keys(prior)
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            self.prepare_accepted_first_eight(location, prior)
            for ident, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                         m.V10_RUNNER_REVISION,
                                         m.V10_REMAINING_CONFIGURATION):
                if m.combination_key(config) in stage:
                    path = location / "results/attempts" / (ident + ".json")
                    path.write_text(json.dumps({"attempt_id": ident, **config,
                                                "status": "graded"}))
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(m, "revision",
                                    return_value=m.V10_RUNNER_REVISION),
                  mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv", self.argv(continuation=True))):
                m.main()
                m.main()
                evaluate.assert_not_called()
                gh.assert_not_called()
            self.assertEqual(len(list((location / "results/attempts").glob("*.json"))), 16)

    def test_unexpected_post_next_eight_receipt_is_fail_closed(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        approved = m.v10_next_eight_stage_keys(prior, first)
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            self.prepare_accepted_first_eight(location, prior)
            ident, config = next(
                (ident, config) for ident, config in
                m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                        m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                if m.combination_key(config) not in prior | first | approved
            )
            path = location / "results/attempts" / (ident + ".json")
            path.write_text(json.dumps({"attempt_id": ident, **config,
                                        "status": "graded"}))
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m, "repo") as repo,
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(sys, "argv", self.argv(continuation=True))):
                with self.assertRaisesRegex(RuntimeError, "outside authorised next-eight"):
                    m.main()
                repo.assert_not_called()
                evaluate.assert_not_called()

    def test_manual_gate_and_master_defend_direct_dispatch(self):
        master = MASTER.read_text()
        gate = GATE.read_text()
        old = OLD_GATE.read_text()
        source = (ROOT / "scripts/matrix110/standalone.py").read_text()
        self.assertIn("v10_continuation:", master)
        self.assertIn('if [[ "$V10_CONTINUATION" == "true" ]]', master)
        self.assertIn('if [[ "$MAX_CELLS" != "8" || "$AUTO_CONTINUE" != "false" ]]', master)
        self.assertIn("flags+=(--v10-continuation-approved)", master)
        self.assertIn("args.v10_continuation_approved", source)
        self.assertIn("V10_CONTINUATION_RELEASED = True", source)
        self.assertIn("not args.dry_run and not V10_CONTINUATION_RELEASED", source)
        self.assertNotIn('"-f", "v10_continuation=true"', source)
        self.assertIn("authorise_next_eight:", gate)
        self.assertIn("default: false", gate)
        self.assertIn("V10_CONTINUATION_RELEASED = True", gate)
        self.assertIn("next-eight source release has not been merged", gate)
        self.assertIn("github.run_attempt == 1", gate)
        self.assertIn("fetch-depth: 0", gate)
        self.assertIn("group: standalone-master", gate)
        before, dispatch = gate.split("  dispatch:", 1)
        self.assertNotIn("gh workflow run", before)
        self.assertIn("--dry-run", before)
        self.assertIn("--v10-continuation-approved", before)
        self.assertIn("github.event_name == 'workflow_dispatch'", dispatch)
        self.assertIn("inputs.authorise_next_eight == true", dispatch)
        self.assertEqual(dispatch.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn("-f max_cells=8", dispatch)
        self.assertIn("-f auto_continue=false", dispatch)
        self.assertIn("-f v10_continuation=true", dispatch)
        self.assertNotIn("NVIDIA_API_KEY", gate)
        self.assertIn("-f auto_continue=false", old)
        self.assertNotIn("v10_continuation=true", old)
