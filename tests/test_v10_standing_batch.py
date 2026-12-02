"""Credential-free standing continuation tests using actual frozen evidence."""
import io
import json
import shutil
import tempfile
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v10_reviewed_batch as b

ROOT = Path(__file__).resolve().parents[1]
REJECTED = "1ad484c55f7b3e91adf50598"
LOW_GRADE = "b021bf5efdfb23f6f6b970c9"


class StandingBatchTests(TestCase):
    def setUp(self):
        # Only the frozen 142 outcomes, regardless of subsequent live progress.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        prior = set(m.verified_v7_completed_keys())
        historic = []
        for path in (ROOT / "results/attempts").glob("*.json"):
            record = json.loads(path.read_text())
            if record.get("configuration") == m.V9_REMAINING_CONFIGURATION:
                prior.add(m.combination_key(record))
                historic.append(path.stem)
            elif record.get("configuration") == m.V7_COMPLETED_CONFIGURATION:
                historic.append(path.stem)
        self.ordered = [(i, c) for i, c in m.queue(
            m.AGENTS, m.MODELS, m.TASKS, 1, m.V10_RUNNER_REVISION,
            m.V10_REMAINING_CONFIGURATION) if m.combination_key(c) not in prior]
        self.pending = self.ordered[37:]
        self.configs = dict(self.ordered)
        self.assertEqual(len(historic), 105)
        for ident in historic + [i for i, _ in self.ordered[:37]]:
            for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                relative = Path("results") / folder / (ident + suffix)
                if (ROOT / relative).is_file():
                    target = self.root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / relative, target)
        patch = mock.patch.object(m, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)
        git = mock.patch.object(b.subprocess, "run",
                                return_value=SimpleNamespace(returncode=0))
        git.start()
        self.addCleanup(git.stop)

    def receipt(self, ident):
        return self.root / "results/attempts" / (ident + ".json")

    def telemetry(self, ident):
        return self.root / "results/telemetry" / (ident + ".jsonl")

    def args(self):
        return SimpleNamespace(
            configuration=m.V10_REMAINING_CONFIGURATION, repeats=1,
            exclude_prior_105_completed=True, exclude_v7_completed=False,
            auto_continue=False, v10_continuation_approved=False,
            v10_third_eight_approved=False, v10_fourth_eight_approved=False,
            v10_recovery_seven=False, v10_standing_batch=True,
            agents=",".join(m.AGENTS), models=",".join(m.MODELS),
            tasks=",".join(m.TASKS), v10_batch_chunk=0, max_cells=16,
            dry_run=False, publish=True)

    def fake_rejection(self, ident, config, run_id):
        record = json.loads(self.receipt(REJECTED).read_text())
        record.update(config, attempt_id=ident, run_id=run_id,
                      status="ungradeable", dispatch_baseline=run_id-1)
        events = [json.loads(line) for line in self.telemetry(REJECTED).read_text().splitlines()]
        for event in events:
            if event["event_type"] == "llm":
                event["data"]["run_id"] = str(run_id)
        raw = m.telemetry_encode(events)
        digest = sha256(raw).hexdigest()
        record.update(telemetry_sha256=digest, candidate_telemetry_sha256=digest)
        self.telemetry(ident).write_bytes(raw)
        self.receipt(ident).write_text(json.dumps(record))
        return record

    def test_frozen_suffix_and_exact_next_chunk(self):
        plan = b._standing_plan(m, 0, 16)
        self.assertEqual(len(plan["used_runs"]), 142)
        self.assertEqual(plan["total"], 298)
        self.assertEqual(plan["chunk_count"], 19)
        self.assertEqual(plan["selected"], self.pending[:16])
        self.assertEqual([i for i, _ in plan["selected"][:3]], [
            "f7675f169be4f860468545b4", "494c39c31ef7bbf7adea98d6",
            "caf6c8fb103e93c6f9e3db07"])
        with self.assertRaisesRegex(RuntimeError, "not the next reconciled chunk"):
            b._standing_plan(m, 1, 16)
        with self.assertRaisesRegex(RuntimeError, "chunk size"):
            b._standing_plan(m, 0, 15)
        with mock.patch.object(b, "STANDING_QUEUE_SHA256", "0"*64):
            with self.assertRaisesRegex(RuntimeError, "frozen queue mismatch"):
                b._standing_plan(m, 0, 16)

    def test_two_historical_rejections_and_low_grade_remain_scientific(self):
        for ident in (b.RECOVERY_STOPPED_ID, REJECTED):
            record = b._verified_scientific_terminal(m, ident, self.configs[ident])
            self.assertEqual(record["status"], "ungradeable")
            self.assertNotIn("grade", record)
        record = b._verified_scientific_terminal(m, LOW_GRADE, self.configs[LOW_GRADE])
        self.assertEqual(record["grade"]["score_percent"], 20)

    def test_operational_or_ambiguous_rejection_is_hold(self):
        path = self.receipt(REJECTED)
        original = path.read_bytes()
        record = json.loads(original)
        for changes in (
            {"status": "provider_blocked"},
            {"status": "running"},
            {"reason": "no_public_grade"},
            {"failure_categories": ["source_rejected", "upstream_transport"]},
            {"model_identity_qualification": "model_identity_unverified"},
            {"provider_statuses": [429]*record["requests"]},
            {"requested_model": "unexpected"},
            {"agent_exit": 1},
            {"non_source_paths": ["src/foo.py", "review/PR-17.md"]},
            {"non_source_change_count": 3},
            {"grade": {"score_percent": 0}},
            {"telemetry_sha256": "0"*64},
        ):
            with self.subTest(changes=changes):
                path.write_text(json.dumps({**record, **changes}))
                with self.assertRaises((RuntimeError, ValueError)):
                    b._verified_scientific_terminal(m, REJECTED, self.configs[REJECTED])
        path.write_bytes(original)
        telemetry = self.telemetry(REJECTED)
        telemetry.write_bytes(telemetry.read_bytes()+b"\n")
        with self.assertRaisesRegex(RuntimeError, "altered terminal telemetry"):
            b._verified_scientific_terminal(m, REJECTED, self.configs[REJECTED])

    def test_orphan_noncontiguous_and_duplicate_run_hold(self):
        ident, config = self.pending[1]
        self.fake_rejection(ident, config, 90000000001)
        with self.assertRaisesRegex(RuntimeError, "noncontiguous"):
            b._standing_plan(m, 0, 16)
        self.receipt(ident).unlink()
        with self.assertRaisesRegex(RuntimeError, "orphan evidence"):
            b._standing_plan(m, 0, 16)
        self.telemetry(ident).unlink()
        ident, config = self.pending[0]
        old_run = json.loads(self.receipt(REJECTED).read_text())["run_id"]
        self.fake_rejection(ident, config, old_run)
        with self.assertRaisesRegex(RuntimeError, "reused first-pass candidate run ID"):
            b._standing_plan(m, 0, 16)

    def test_scientific_rejections_continue_across_chunk_without_inference(self):
        count = 0
        def evaluate(repo, ident, record, sha, path, publish):
            nonlocal count
            count += 1
            record.update(self.fake_rejection(ident, record, 91000000000+count))
            self.assertTrue(publish)
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
              mock.patch.object(m, "revision", return_value=m.V10_RUNNER_REVISION),
              mock.patch.object(m, "evaluate", side_effect=evaluate) as run,
              mock.patch.object(m, "gh") as gh,
              redirect_stdout(io.StringIO())):
            b.execute(m, self.args(), SimpleNamespace(error=self.fail))
            self.assertEqual(run.call_count, 16)
            # A repeated completed chunk is a no-op, not a replay.
            b.execute(m, self.args(), SimpleNamespace(error=self.fail))
            self.assertEqual(run.call_count, 16)
            gh.assert_not_called()
        self.assertEqual(b._standing_plan(m, 1, 16)["selected"], self.pending[16:32])

    def test_actual_recovered_grade_and_resume_without_replay(self):
        # Actual committed five-cell prefix, including the exact two recovered
        # 429s that stopped the first standing invocation. Never edit originals.
        for ident, _ in self.pending[:5]:
            for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                relative = Path("results") / folder / (ident + suffix)
                shutil.copyfile(ROOT / relative, self.root / relative)
        ident, config = self.pending[4]
        self.assertEqual(ident, "a653d56eb542d2432a9b9b22")
        original = self.receipt(ident).read_bytes()
        record = b._verified_scientific_terminal(m, ident, config)
        self.assertEqual(record["status"], "graded")
        self.assertEqual(record["grade"]["score_percent"], 100)
        self.assertEqual(record["requests"], 45)
        self.assertEqual(record["provider_statuses"].count(429), 2)
        self.assertEqual(record["failure_categories"], ["upstream_transient"])
        # Historical receipt verifier remains strict.
        with self.assertRaisesRegex(RuntimeError, "invalid or unresolved"):
            b._verified_receipt(m, ident, config)
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(m, "gh") as gh,
              redirect_stdout(io.StringIO()) as output):
            args = self.args()
            args.dry_run = True
            b.execute(m, args, SimpleNamespace(error=self.fail))
        selected = [line.split()[0] for line in output.getvalue().splitlines()
                    if len(line.split()) == 5 and len(line.split()[0]) == 24]
        self.assertEqual(selected, [i for i, _ in self.pending[5:16]])
        self.assertEqual(self.receipt(ident).read_bytes(), original)
        repo.assert_not_called()
        evaluate.assert_not_called()
        gh.assert_not_called()

    def test_transient_recovery_requires_same_logical_request_and_no_transport(self):
        model = "nvidia/nemotron-3.5-lightning-30b-a3b"

        def event(logical, retry, status):
            return {"logical_request": logical, "retry_ordinal": retry,
                    "status": status, "served_model": model if status == 200 else None,
                    "error": None if status == 200 else "http"}

        def verify(events, categories=None):
            statuses = [e["status"] for e in events]
            return b._verified_provider_recovery({
                "status": "graded", "provider_statuses": statuses,
                "reported_models": [model],
                "failure_categories": (["upstream_transient"] if categories is None
                                       else categories),
            }, events, "synthetic")

        recovered = [event(1, 0, 429), event(1, 1, 503), event(1, 2, 200),
                     event(2, 0, 200)]
        self.assertEqual(verify(recovered), [429, 503, 200, 200])
        for invalid in (
            [event(1, 0, 429), event(2, 0, 200)],
            [event(1, 0, 200), event(2, 0, 429)],
            [event(1, 0, 200), event(1, 1, 200)],
            [event(1, 0, 429), event(1, 2, 200)],
            [event(1, 0, 500), event(1, 1, 200)],
            [{**event(1, 0, 429), "error": "transport"}, event(1, 1, 200)],
            [event(1, 0, 429), {**event(1, 1, 200), "served_model": "wrong"}],
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(RuntimeError, "HOLD"):
                    verify(invalid)
        for categories in ([], ["upstream_transient", "upstream_transport"],
                           ["upstream_transient", "harness_error"]):
            with self.subTest(categories=categories):
                with self.assertRaisesRegex(RuntimeError, "HOLD"):
                    verify(recovered, categories)

    def test_actual_nonzero_exit_grade_and_exact_ten_cell_resume(self):
        # Actual six-cell prefix; the sixth is independently graded despite
        # Continue's exit 1. Copy to a temporary fixture, never rewrite results.
        for ident, _ in self.pending[:6]:
            for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                relative = Path("results") / folder / (ident + suffix)
                shutil.copyfile(ROOT / relative, self.root / relative)
        ident, config = self.pending[5]
        self.assertEqual(ident, "ec0b5f73ec2b6981f4cc7fd9")
        original = self.receipt(ident).read_bytes()
        record = b._verified_scientific_terminal(m, ident, config)
        self.assertEqual(record["status"], "graded")
        self.assertEqual(record["grade"]["score_percent"], 100)
        self.assertEqual(record["agent_exit"], 1)
        self.assertIs(record["clean_exit"], False)
        self.assertEqual(record["failure_categories"], ["agent_nonzero_exit"])
        with self.assertRaisesRegex(RuntimeError, "invalid or unresolved"):
            b._verified_receipt(m, ident, config)
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(m, "gh") as gh,
              redirect_stdout(io.StringIO()) as output):
            args = self.args()
            args.dry_run = True
            b.execute(m, args, SimpleNamespace(error=self.fail))
        selected = [line.split()[0] for line in output.getvalue().splitlines()
                    if len(line.split()) == 5 and len(line.split()[0]) == 24]
        self.assertEqual(selected, [i for i, _ in self.pending[6:16]])
        self.assertEqual(self.receipt(ident).read_bytes(), original)
        repo.assert_not_called()
        evaluate.assert_not_called()
        gh.assert_not_called()

    def test_attested_exit_and_budget_are_independent_of_grade(self):
        ident, config = self.pending[5]
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            relative = Path("results") / folder / (ident + suffix)
            shutil.copyfile(ROOT / relative, self.root / relative)
        original = json.loads(self.receipt(ident).read_text())
        original_events = [json.loads(line) for line in
                           self.telemetry(ident).read_text().splitlines()]

        def fixture(exit_code, termination, categories):
            # Synthetic variants of a valid, independently graded source patch.
            record = {**original, "agent_exit": exit_code, "clean_exit": False,
                      "termination_reason": termination, "failure_categories": categories}
            events = json.loads(json.dumps(original_events))
            for event in events:
                if event["event_type"] == "agent":
                    data = event["data"]
                    if data["phase"] == "execution":
                        data["exit_code"] = exit_code
                    elif data["phase"] == "termination":
                        data["termination"] = termination
            raw = m.telemetry_encode(events)
            record["telemetry_sha256"] = sha256(raw).hexdigest()
            self.telemetry(ident).write_bytes(raw)
            self.receipt(ident).write_text(json.dumps(record))
            return record

        for code, reason, categories in (
            (2, None, ["agent_nonzero_exit"]),
            (-9, None, ["agent_nonzero_exit"]),
            (124, "agent_timeout", ["agent_nonzero_exit"]),
            (125, "request_budget_exhausted", ["local_budget_exhausted"]),
        ):
            with self.subTest(code=code, reason=reason):
                fixture(code, reason, categories)
                verified = b._verified_scientific_terminal(m, ident, config)
                self.assertEqual(verified["grade"]["score_percent"], 100)
                self.assertEqual(verified["agent_exit"], code)

        for code, reason, categories in (
            (1, None, ["harness_error"]),
            (1, None, ["upstream_transport"]),
            (1, None, []),
            (1, "agent_timeout", ["agent_nonzero_exit"]),
            (125, "unknown_limit", ["local_budget_exhausted"]),
        ):
            with self.subTest(code=code, reason=reason, categories=categories):
                fixture(code, reason, categories)
                with self.assertRaises(RuntimeError):
                    b._verified_scientific_terminal(m, ident, config)
        record = fixture(1, None, ["agent_nonzero_exit"])
        for changes in (
            {"agent_exit": 2},  # disagrees with attested lifecycle
            {"clean_exit": True},
            {"workflow_conclusion": "success"},
            {"grade": {**record["grade"], "score_percent": 0}},
            {"grade_sha256": "0"*64},
            {"grade": None},
            {"status": "ungradeable"},
        ):
            with self.subTest(changes=changes):
                self.receipt(ident).write_text(json.dumps({**record, **changes}))
                with self.assertRaises(RuntimeError):
                    b._verified_scientific_terminal(m, ident, config)
        self.receipt(ident).write_text(json.dumps(record))
        patch = self.root / "results/patches" / (ident + ".patch")
        patch.write_bytes(patch.read_bytes()+b"altered")
        with self.assertRaisesRegex(RuntimeError, "patch evidence"):
            b._verified_scientific_terminal(m, ident, config)

    def test_operational_failure_stops_before_next_cell(self):
        count = 0
        def evaluate(repo, ident, record, sha, path, publish):
            nonlocal count
            count += 1
            if count == 1:
                record.update(self.fake_rejection(ident, record, 92000000001))
            else:
                record.update(status="telemetry_invalid", run_id=92000000002,
                              reason="telemetry_missing")
                path.write_text(json.dumps(record))
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo", return_value="8ft0-ai/agent-eval"),
              mock.patch.object(m, "revision", return_value=m.V10_RUNNER_REVISION),
              mock.patch.object(m, "evaluate", side_effect=evaluate) as run,
              mock.patch.object(m, "gh") as gh,
              redirect_stdout(io.StringIO())):
            with self.assertRaisesRegex(RuntimeError, "HOLD"):
                b.execute(m, self.args(), SimpleNamespace(error=self.fail))
            self.assertEqual(run.call_count, 2)
            gh.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "HOLD"):
            b._standing_plan(m, 0, 16)
        self.assertFalse(self.receipt(self.pending[2][0]).exists())
