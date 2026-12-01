"""Offline release controls for frozen third-eight v10 Lightning continuation."""
import io
import json
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / ".github/workflows/matrix-controller.yml"
GATE = ROOT / ".github/workflows/v10-third-eight-release.yml"
PREVIOUS_GATE = ROOT / ".github/workflows/v10-reviewed-continuation.yml"


class ThirdEightReleaseTests(TestCase):
    @staticmethod
    def historical():
        prior = set(m.verified_v7_completed_keys())
        for path in (m.ROOT / "results/attempts").glob("*.json"):
            rec = json.loads(path.read_text())
            if rec.get("configuration") == m.V9_REMAINING_CONFIGURATION:
                prior.add(m.combination_key(rec))
        assert len(prior) == 105
        return prior

    @staticmethod
    def argv(*, maximum="8", third=True, second=True, recursive=False, dry=False):
        args = ["standalone.py", "--agents", ",".join(m.AGENTS),
                "--models", ",".join(m.MODELS), "--tasks", ",".join(m.TASKS),
                "--repeats", "1", "--max-cells", maximum,
                "--configuration", m.V10_REMAINING_CONFIGURATION,
                "--exclude-prior-105-completed", "--publish"]
        if third:
            args.append("--v10-third-eight-approved")
        if second:
            args.append("--v10-continuation-approved")
        if recursive:
            args.append("--auto-continue")
        if dry:
            args.append("--dry-run")
        return args

    def test_frozen_exact_order_keys_and_immutable_runner(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        second = m.v10_next_eight_stage_keys(prior, first)
        third = m.v10_third_eight_stage_keys(prior, first, second)
        self.assertEqual(len(third), 8)
        self.assertFalse(prior & third)
        self.assertFalse(first & third)
        self.assertFalse(second & third)
        self.assertEqual(third, frozenset(m.V10_THIRD_EIGHT_COHORT))
        self.assertEqual([a for _, a, _, _ in m.V10_THIRD_EIGHT_COHORT],
                         ["goose", "goose", *["pi"] * 6])
        self.assertEqual([task for _, _, task, _ in m.V10_THIRD_EIGHT_COHORT],
                         [*m.TASKS[6:8], *m.TASKS[:6]])
        self.assertEqual(set(x[0] for x in third), {"lightning"})
        with self.assertRaisesRegex(RuntimeError, "third-eight Lightning cohort"):
            m.v10_third_eight_stage_keys(prior - {next(
                m.combination_key(config) for _, config in
                m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                        m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                if m.combination_key(config) in prior)}, first, second)

    def test_real_second_eight_receipts_digests_and_exact_baseline(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        second = m.v10_next_eight_stage_keys(prior, first)
        with mock.patch.object(m.subprocess, "run",
                               return_value=SimpleNamespace(returncode=0)) as git:
            self.assertEqual(m.verified_v10_second_eight_acceptance(prior, first),
                             second)
        self.assertEqual(git.call_count, 2)
        self.assertEqual(git.call_args_list[0].args[0][:4],
                         ["git", "merge-base", "--is-ancestor",
                          m.V10_SECOND_EIGHT_ACCEPTED_BASELINE])
        self.assertEqual(git.call_args_list[1].args[0][:3],
                         ["git", "diff", "--quiet"])
        self.assertEqual(len(git.call_args_list[1].args[0][6:]), 24)

    def test_modified_second_eight_receipt_or_evidence_fails(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        second = m.v10_next_eight_stage_keys(prior, first)
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            copied = []
            for ident, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                         m.V10_RUNNER_REVISION,
                                         m.V10_REMAINING_CONFIGURATION):
                if m.combination_key(config) not in second:
                    continue
                for folder, suffix in (("attempts", ".json"),
                                       ("patches", ".patch"),
                                       ("telemetry", ".jsonl")):
                    relative = Path("results") / folder / (ident + suffix)
                    target = location / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / relative, target)
                    copied.append(target)
            receipt = next(p for p in copied if p.suffix == ".json")
            record = json.loads(receipt.read_text())
            record["grade"]["score_percent"] = 100 - record["grade"]["score_percent"]
            receipt.write_text(json.dumps(record))
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0))):
                with self.assertRaisesRegex(RuntimeError, "outcome or provenance mismatch"):
                    m.verified_v10_second_eight_acceptance(prior, first)
            shutil.copyfile(ROOT / "results/attempts" / receipt.name, receipt)
            patch = next(p for p in copied if p.suffix == ".patch")
            patch.write_bytes(patch.read_bytes() + b"tampered")
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0))):
                with self.assertRaisesRegex(RuntimeError, "source or telemetry digest mismatch"):
                    m.verified_v10_second_eight_acceptance(prior, first)

    def test_second_eight_missing_or_changed_baseline_fails(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        with mock.patch.object(m.subprocess, "run",
                               return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(RuntimeError, "121-result baseline not an ancestor"):
                m.verified_v10_second_eight_acceptance(prior, first)
        with mock.patch.object(m.subprocess, "run",
                               side_effect=[SimpleNamespace(returncode=0),
                                            SimpleNamespace(returncode=1)]):
            with self.assertRaisesRegex(RuntimeError, "evidence paths changed"):
                m.verified_v10_second_eight_acceptance(prior, first)

    def test_direct_unapproved_large_or_recursive_dispatch_fail_closed(self):
        for maximum, third, second, recursive in (
                ("9", True, True, False),
                ("32", True, True, False),
                ("8", True, True, True),
                ("8", True, False, False)):
            with self.subTest(maximum=maximum, third=third, recursive=recursive):
                with (mock.patch.object(m, "REF", "standalone-public-v10"),
                      mock.patch.object(m, "repo") as repo,
                      mock.patch.object(m, "evaluate") as evaluate,
                      mock.patch.object(sys, "argv",
                                        self.argv(maximum=maximum, third=third,
                                                  second=second, recursive=recursive))):
                    with self.assertRaises(SystemExit) as error:
                        m.main()
                    self.assertNotEqual(error.exception.code, 0)
                    repo.assert_not_called()
                    evaluate.assert_not_called()


    def test_closed_source_lock_rejects_live_direct_dispatch(self):
        self.assertIs(m.V10_THIRD_EIGHT_RELEASED, True)
        with (mock.patch.object(m, "V10_THIRD_EIGHT_RELEASED", False),
              mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(sys, "argv", self.argv())):
            with self.assertRaises(SystemExit) as result:
                m.main()
            self.assertNotEqual(result.exception.code, 0)
            repo.assert_not_called()
            evaluate.assert_not_called()

    def test_third_dry_run_is_exactly_eight_not_seventeen_to_end(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        second = m.v10_next_eight_stage_keys(prior, first)
        expected = [(id, m.combination_key(c)) for id, c in
                    m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                            m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                    if m.combination_key(c) in m.V10_THIRD_EIGHT_COHORT]
        with tempfile.TemporaryDirectory() as d:
            output = io.StringIO()
            with (mock.patch.object(m, "ROOT", Path(d)),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m, "V10_THIRD_EIGHT_RELEASED", True),
                  mock.patch.object(m, "verified_v10_first_eight_acceptance",
                                    return_value=first),
                  mock.patch.object(m, "verified_v10_second_eight_acceptance",
                                    return_value=second),
                  mock.patch.object(m, "repo") as repo,
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv", self.argv(dry=True)),
                  redirect_stdout(output)):
                m.main()
            rows = [line.split() for line in output.getvalue().splitlines()
                    if len(line.split()) == 5 and line.split()[1] in ("goose", "pi")]
            self.assertEqual(len(rows), 8)
            self.assertEqual([(row[0], (row[2], row[1], row[3], int(row[4])))
                              for row in rows], expected)
            repo.assert_not_called()
            evaluate.assert_not_called()
            gh.assert_not_called()

    def test_repeated_stage_cannot_run_twenty_fifth_cell(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        second = m.v10_next_eight_stage_keys(prior, first)
        third = m.v10_third_eight_stage_keys(prior, first, second)
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            folder = location / "results/attempts"
            folder.mkdir(parents=True)
            for ident, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                         m.V10_RUNNER_REVISION,
                                         m.V10_REMAINING_CONFIGURATION):
                if m.combination_key(config) in third:
                    (folder / (ident + ".json")).write_text(json.dumps(
                        {"attempt_id": ident, **config, "status": "graded"}))
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m, "V10_THIRD_EIGHT_RELEASED", True),
                  mock.patch.object(m, "verified_v10_first_eight_acceptance",
                                    return_value=first),
                  mock.patch.object(m, "verified_v10_second_eight_acceptance",
                                    return_value=second),
                  mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
                  mock.patch.object(m, "revision", return_value=m.V10_RUNNER_REVISION),
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(m, "gh") as gh,
                  mock.patch.object(sys, "argv", self.argv())):
                m.main()
                m.main()
                evaluate.assert_not_called()
                gh.assert_not_called()
            self.assertEqual(len(list(folder.glob("*.json"))), 8)

    def test_persisted_third_stage_transport_hold_never_skips_forward(self):
        prior = self.historical()
        first = m.v10_first_stage_keys(prior)
        second = m.v10_next_eight_stage_keys(prior, first)
        third = m.v10_third_eight_stage_keys(prior, first, second)
        with tempfile.TemporaryDirectory() as d:
            location = Path(d)
            for ident, config in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                         m.V10_RUNNER_REVISION,
                                         m.V10_REMAINING_CONFIGURATION):
                if m.combination_key(config) not in first | second:
                    continue
                for folder, suffix in (("attempts", ".json"),
                                       ("patches", ".patch"),
                                       ("telemetry", ".jsonl")):
                    relative = Path("results") / folder / (ident + suffix)
                    target = location / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / relative, target)
            ident, config = next(
                (id, c) for id, c in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                                             m.V10_RUNNER_REVISION,
                                             m.V10_REMAINING_CONFIGURATION)
                if m.combination_key(c) in third)
            path = location / "results/attempts" / (ident + ".json")
            path.write_text(json.dumps({"attempt_id": ident, **config,
                                        "status": "provider_blocked"}))
            with (mock.patch.object(m, "ROOT", location),
                  mock.patch.object(m, "REF", "standalone-public-v10"),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m, "V10_THIRD_EIGHT_RELEASED", True),
                  mock.patch.object(m.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(m, "repo") as repo,
                  mock.patch.object(m, "evaluate") as evaluate,
                  mock.patch.object(sys, "argv", self.argv())):
                with self.assertRaisesRegex(RuntimeError, "unresolved prior v10"):
                    m.main()
                repo.assert_not_called()
                evaluate.assert_not_called()

    def test_workflows_keep_manual_only_separate_authority(self):
        master = MASTER.read_text()
        gate = GATE.read_text()
        previous = PREVIOUS_GATE.read_text()
        source = (ROOT / "scripts/matrix110/standalone.py").read_text()
        self.assertIn("V10_THIRD_EIGHT_RELEASED = True", source)
        self.assertIn("V10_SECOND_EIGHT_ACCEPTED_BASELINE", source)
        self.assertIn("v10_third_eight_stage_keys", source)
        self.assertIn("v10_third_eight:", master)
        self.assertIn("default: false", master)
        self.assertIn('if [[ "$V10_THIRD_EIGHT" == "true" &&', master)
        self.assertIn('flags+=(--v10-third-eight-approved)', master)
        self.assertIn("authorise_third_eight:", gate)
        self.assertIn("default: false", gate)
        self.assertIn("github.run_attempt == 1", gate)
        self.assertIn("fetch-depth: 0", gate)
        self.assertIn("group: standalone-master", gate)
        preflight, dispatch = gate.split("  dispatch:", 1)
        self.assertNotIn("gh workflow run", preflight)
        self.assertIn("--dry-run", preflight)
        self.assertIn("--v10-third-eight-approved", preflight)
        self.assertIn("github.event_name == 'workflow_dispatch'", dispatch)
        self.assertIn("inputs.authorise_third_eight == true", dispatch)
        self.assertEqual(dispatch.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn("-f max_cells=8", dispatch)
        self.assertIn("-f auto_continue=false", dispatch)
        self.assertIn("-f v10_third_eight=true", dispatch)
        self.assertNotIn("NVIDIA_API_KEY", gate)
        self.assertIn("authorise_next_eight:", previous)
        self.assertNotIn("v10_third_eight=true", previous)
