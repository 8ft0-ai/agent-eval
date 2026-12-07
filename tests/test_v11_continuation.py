"""Credential-free v11 continuation acceptance tests."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest import TestCase, mock
from contextlib import redirect_stdout

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v11_continuation as c
from scripts.matrix110 import v11_quarantine as q
from scripts.matrix110 import v11_nochange as nc
from scripts.matrix110 import v11_patch_rejection as pr
from scripts.matrix110 import v11_collection as collection
from scripts.matrix110 import v11_workspace as ws
from scripts.matrix110 import v10_reviewed_batch as v10

ROOT = Path(__file__).resolve().parents[1]


class ContinuationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        # CI checkout can be shallow. Full-history preflight is additionally
        # executed in a fresh full clone with unmocked git operations.
        with mock.patch.object(reg.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            cls.pending = reg.frozen_queue()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / "results/attempts", self.root / "results/attempts")
        # Synthetic first-batch tests use the frozen pre-v11 census, not the
        # ever-growing live v11 results in the current checkout.
        for path in (self.root / "results/attempts").glob("*.json"):
            if json.loads(path.read_text()).get("configuration") == reg.CONFIGURATION:
                path.unlink()
        for folder in ("patches", "telemetry"):
            (self.root / "results" / folder).mkdir()
        path = self.root / c.QUALIFICATION_PATH
        path.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / c.QUALIFICATION_PATH, path)
        for patch in (mock.patch.object(m, "ROOT", self.root),
                      mock.patch.object(reg, "frozen_queue", return_value=self.pending),
                      mock.patch.object(c, "git", return_value="")):
            patch.start()
            self.addCleanup(patch.stop)

    def receipt(self, ident):
        return self.root / "results/attempts" / (ident + ".json")

    def history_git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Offline test", "-c",
             "user.email=offline@example.invalid", *args], cwd=self.root,
            stderr=subprocess.STDOUT)

    def publish_test_receipt(self, ident, config, record, terminal_raw=None):
        # Real disposable Git history, matching the three controller saves.
        if not (self.root / ".git").exists():
            self.history_git("init", "-q")
            self.history_git("commit", "-qm", "baseline", "--allow-empty")
        path = self.receipt(ident)
        intent = {**config, "attempt_id": ident, "status": "dispatch_intent",
                  "dispatch_baseline": record["dispatch_baseline"]}
        running = {**intent, "status": "running", "run_id": record["run_id"]}
        for snapshot in (intent, running, record):
            if snapshot is record and terminal_raw is not None:
                path.write_bytes(terminal_raw)
            else:
                path.write_text(json.dumps(snapshot))
            self.history_git("add", "--", str(path.relative_to(self.root)))
            self.history_git("commit", "-qm", "results: record " + ident)

    def synthetic_grade(self):
        ident, config = self.pending[0]
        # Use the genuine historical refactor grade format and patch; only
        # synthetic fixture copies are modified, never repository evidence.
        old = "caf6c8fb103e93c6f9e3db07"
        record = json.loads((ROOT / "results/attempts" / (old + ".json")).read_text())
        record.update(config, attempt_id=ident, run_id=999999999999,
                      dispatch_baseline=999999999998, relay_pacing_policy="scored_nvidia_paced_v2")
        patch = (ROOT / "results/patches" / (old + ".patch")).read_bytes()
        (self.root / "results/patches" / (ident + ".patch")).write_bytes(patch)
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (old + ".jsonl")).read_text().splitlines()]
        for event in events:
            data = event["data"]
            if event["event_type"] == "llm":
                data["run_id"] = str(record["run_id"])
                data["source_revision"] = reg.RUNNER
            if event["event_type"] == "grader" and "revision" in data:
                data["revision"] = reg.RUNNER
        raw = m.telemetry_encode(events)
        record["telemetry_sha256"] = sha256(raw).hexdigest()
        (self.root / "results/telemetry" / (ident + ".jsonl")).write_bytes(raw)
        self.receipt(ident).write_text(json.dumps(record))
        return ident, config, record

    def args(self, **changes):
        values = dict(v11_reviewed_batch=True, configuration=reg.CONFIGURATION,
                      repeats=1, max_cells=16, auto_continue=False,
                      exclude_v7_completed=False, exclude_prior_105_completed=False,
                      v10_continuation_approved=False, v10_third_eight_approved=False,
                      v10_fourth_eight_approved=False, v10_reviewed_batch=False,
                      v10_standing_batch=False, v10_recovery_seven=False, v10_batch_chunk=0,
                      agents=",".join(m.AGENTS), models=",".join(m.MODELS),
                      tasks=",".join(m.TASKS), dry_run=True, publish=False)
        return SimpleNamespace(**{**values, **changes})

    def test_actual_qualification_bundle_and_first_batch(self):
        c.verify_qualification(m)
        state = c.plan(m)
        self.assertEqual(state["cursor"], 0)
        self.assertEqual(state["selected"], self.pending[:16])
        self.assertEqual(len(state["used_runs"]), 152)
        evidence = self.root / c.QUALIFICATION_PATH
        evidence.write_bytes(evidence.read_bytes() + b" ")
        with self.assertRaisesRegex(RuntimeError, "bundle digest"):
            c.plan(m)

    def test_verified_grade_advances_without_replay(self):
        ident, config, record = self.synthetic_grade()
        original = self.receipt(ident).read_bytes()
        self.assertEqual(v10._verified_scientific_terminal(
            m, ident, config, runner_ref=reg.TAG)["grade"]["score_percent"], 100)
        state = c.plan(m)
        self.assertEqual(state["cursor"], 1)
        self.assertEqual(state["selected"], self.pending[1:16])
        self.assertEqual(self.receipt(ident).read_bytes(), original)

    def test_provider_hold_with_valid_grade_blocks_without_mutation(self):
        ident, _, record = self.synthetic_grade()
        record.update(clean_exit=False, agent_exit=126,
                      termination_reason="provider_transient_exhausted",
                      failure_categories=["upstream_transient"], workflow_conclusion="failure")
        self.receipt(ident).write_text(json.dumps(record))
        before = self.receipt(ident).read_bytes()
        with self.assertRaises(RuntimeError):
            c.plan(m)
        self.assertEqual(self.receipt(ident).read_bytes(), before)

    def test_missing_pacing_attestation_blocks_grade(self):
        ident, _, record = self.synthetic_grade()
        record.pop("relay_pacing_policy")
        self.receipt(ident).write_text(json.dumps(record))
        with self.assertRaisesRegex(RuntimeError, "operational or provenance"):
            c.plan(m)

    def test_ambiguous_intent_and_orphans_fail_closed(self):
        ident, config = self.pending[0]
        self.receipt(ident).write_text(json.dumps({"attempt_id": ident, **config,
                                                  "status": "dispatch_intent"}))
        with self.assertRaises(RuntimeError):
            c.plan(m)
        self.receipt(ident).unlink()
        (self.root / "results/patches" / (ident + ".patch")).write_bytes(b"orphan")
        with self.assertRaisesRegex(RuntimeError, "orphan"):
            c.plan(m)

    def test_historical_and_unregistered_evidence_changes_block(self):
        for change in ("M\tresults/attempts/old.json\n",
                       "A\tresults/telemetry/not-registered.jsonl\n"):
            with mock.patch.object(c, "git", return_value=change):
                with self.assertRaisesRegex(RuntimeError, "historical or unregistered"):
                    c.plan(m)

    def test_authority_and_dry_run_never_dispatch(self):
        parser = argparse.ArgumentParser()
        with (mock.patch.object(m, "REF", reg.TAG),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(m, "gh") as gh,
              mock.patch.dict("os.environ", {}, clear=True),
              redirect_stdout(io.StringIO()) as out):
            c.execute(m, self.args(), parser)
            self.assertIn(self.pending[0][0], out.getvalue())
            for changes in ({"v11_reviewed_batch": False}, {"auto_continue": True},
                            {"max_cells": 32}, {"configuration": "default"},
                            {"v10_reviewed_batch": True}, {"agents": "continue"},
                            {"dry_run": False, "publish": True}):
                with self.subTest(changes=changes):
                    with self.assertRaises(SystemExit):
                        c.execute(m, self.args(**changes), parser)
            repo.assert_not_called()
            evaluate.assert_not_called()
            gh.assert_not_called()

    def test_exact_collection_adjudication_and_tamper_rejection(self):
        ident = "732d785664b9f8c84bd592e1"
        config = dict(self.pending)[ident]
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            path = Path("results") / folder / (ident + suffix)
            shutil.copyfile(ROOT / path, self.root / path)
        original = self.receipt(ident).read_bytes()
        record = v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)
        self.assertEqual(record["status"], "ungradeable")
        self.assertEqual(record["reason"], "test_integrity_failure")
        self.assertEqual(self.receipt(ident).read_bytes(), original)
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            path = self.root / "results" / folder / (ident + suffix)
            before = path.read_bytes()
            path.write_bytes(before + b" ")
            with self.subTest(folder=folder), self.assertRaises(RuntimeError):
                v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)
            path.write_bytes(before)

    def test_adjudicated_status_substitution_rejected_before_grading(self):
        ident = "732d785664b9f8c84bd592e1"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_text())
        record.update(status="graded", grade={"status": "graded",
                      "visible_passed": 4, "visible_total": 4, "score_percent": 100},
                      clean_exit=True, agent_exit=0, failure_categories=[])
        self.receipt(ident).write_text(json.dumps(record))
        with mock.patch.object(m, "verified_public_grade") as grade:
            with self.assertRaisesRegex(RuntimeError, "adjudicated collection status changed"):
                v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)
            grade.assert_not_called()

    def test_unknown_integrity_failure_not_adjudicated(self):
        ident, config, record = self.synthetic_grade()
        record.update(status="ungradeable", reason="test_integrity_failure")
        self.receipt(ident).write_text(json.dumps(record))
        with self.assertRaises(RuntimeError):
            v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)

    def copy_genuine_prefix(self):
        # Fixed incident prefix; do not depend on subsequently executed cells.
        for ident, _ in self.pending[:19]:
            for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                path = Path("results") / folder / (ident + suffix)
                if (ROOT / path).is_file():
                    shutil.copyfile(ROOT / path, self.root / path)

    def synthetic_timeout(self, index=19):
        ident, config = self.pending[index]
        record = json.loads((ROOT / "results/attempts" /
                             (q.KNOWN_TIMEOUT + ".json")).read_text())
        record.update(config, attempt_id=ident, run_id=999999999999,
                      dispatch_baseline=999999999998)
        model = v10.STANDING_MODELS[config["model"]]
        record.update(requested_model=model, reported_models=[model])
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" /
                   (q.KNOWN_TIMEOUT + ".jsonl")).read_text().splitlines()]
        for event in events:
            if event["event_type"] == "llm":
                data = event["data"]
                data.update(run_id=str(record["run_id"]), requested_model=model)
                if data["status"] == 200:
                    data["served_model"] = model
        raw = m.telemetry_encode(events)
        record.update(telemetry_sha256=sha256(raw).hexdigest(),
                      candidate_telemetry_sha256=sha256(raw).hexdigest())
        path = self.root / "results/telemetry" / (ident + ".jsonl")
        path.write_bytes(raw)
        if index >= nc.FIRST_FUTURE_INDEX:
            self.publish_test_receipt(ident, config, record)
        else:
            self.receipt(ident).write_text(json.dumps(record))
        return ident, config, record, path

    def test_actual_quarantine_reconciles_without_scientific_resolution(self):
        self.copy_genuine_prefix()
        before = self.receipt(q.KNOWN_TIMEOUT).read_bytes()
        state = c.plan(m)
        self.assertEqual(state["cursor"], 19)
        self.assertEqual(state["scientific_count"], 18)
        self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
        self.assertEqual(state["selected"], self.pending[19:32])
        self.assertEqual(self.receipt(q.KNOWN_TIMEOUT).read_bytes(), before)
        self.assertNotIn("grade", json.loads(before))

    def test_known_timeout_receipt_and_telemetry_are_pinned(self):
        self.copy_genuine_prefix()
        for folder, suffix in (("attempts", ".json"), ("telemetry", ".jsonl")):
            path = self.root / "results" / folder / (q.KNOWN_TIMEOUT + suffix)
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.subTest(folder=folder), self.assertRaises(RuntimeError):
                c.plan(m)
            path.write_bytes(raw)

    def test_second_timeout_in_same_chunk_holds_on_restart(self):
        self.copy_known_nochange()
        ident, _, _, _ = self.synthetic_timeout(index=20)
        before = self.receipt(ident).read_bytes()
        with self.assertRaisesRegex(RuntimeError, "second operational failure"):
            c.plan(m)
        self.assertEqual(self.receipt(ident).read_bytes(), before)
        # Repeated invocations cannot reset the allowance.
        with self.assertRaisesRegex(RuntimeError, "second operational failure"):
            c.plan(m)

    def test_second_timeout_during_execution_stops_before_next_dispatch(self):
        self.copy_known_nochange()
        ident = self.pending[20][0]
        def evaluate(repository, attempt, record, runner, path, publish):
            self.assertEqual(attempt, ident)
            self.synthetic_timeout(index=20)
        env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
               "V11_REVIEWED_AUTHORISED": "true"}
        with (mock.patch.object(m, "REF", reg.TAG),
              mock.patch.object(m, "repo", return_value=c.REPOSITORY),
              mock.patch.object(m, "revision", return_value=reg.RUNNER),
              mock.patch.object(m, "evaluate", side_effect=evaluate) as run,
              mock.patch.dict("os.environ", env, clear=True)):
            with self.assertRaisesRegex(RuntimeError, "second operational failure"):
                c.execute(m, self.args(dry_run=False, publish=True), argparse.ArgumentParser())
            self.assertEqual(run.call_count, 1)
        self.assertTrue(self.receipt(ident).exists())

    def test_first_timeout_in_new_chunk_has_separate_allowance(self):
        ident, config, _, _ = self.synthetic_timeout(index=32)
        quarantines = {1: [q.KNOWN_TIMEOUT]}
        _, kind = q.disposition(m, ident, config, 32, quarantines, 16)
        self.assertEqual(kind, "operational_quarantine")
        self.assertEqual(quarantines, {1: [q.KNOWN_TIMEOUT], 2: [ident]})

    def test_timeout_rejects_ambiguous_or_scientifically_graded_receipts(self):
        ident, config, record, telemetry = self.synthetic_timeout()
        changes = [
            {"status": "graded", "grade": {"score_percent": 100}},
            {"grade_sha256": "0" * 64},
            {"patch_sha256": "0" * 64},
            {"reason": "test_integrity_failure"},
            {"failure_categories": ["upstream_transport", "source_rejected"]},
            {"provider_statuses": [200] * 7 + [429, None]},
            {"provider_statuses": [200] * 9},
            {"requests": 1, "provider_statuses": [None]},
            {"reported_models": ["other"]},
            {"model_identity_qualification": "model_identity_unverified"},
            {"runner_revision": "0" * 40},
            {"relay_pacing_policy": "legacy"},
            {"workflow_conclusion": "success"},
            {"clean_exit": True},
            {"termination_reason": "agent_timeout"},
            {"candidate_telemetry_sha256": "0" * 64},
            {"non_source_change_count": 1},
            {"score_percent": 0},
            {"run_id": record["dispatch_baseline"]},
        ]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                q.verify_timeout(m, ident, config, {**record, **change})
        patch = self.root / "results/patches" / (ident + ".patch")
        patch.write_bytes(b"unexpected")
        with self.assertRaises(RuntimeError):
            q.verify_timeout(m, ident, config, record)
        patch.unlink()
        telemetry.write_bytes(telemetry.read_bytes() + b" ")
        with self.assertRaises(RuntimeError):
            q.verify_timeout(m, ident, config, record)

    def test_timeout_requires_final_timeout_and_clean_success_prefix(self):
        ident, config, record, path = self.synthetic_timeout()
        original = [json.loads(line) for line in path.read_text().splitlines()]
        for logical, change in (
            (9, {"error": "transport"}), (9, {"latency_ms": 10}),
            (9, {"retry_ordinal": 1}), (8, {"error": "stream_incomplete"}),
        ):
            events = json.loads(json.dumps(original))
            next(e["data"] for e in events if e["event_type"] == "llm"
                 and e["data"]["logical_request"] == logical).update(change)
            raw = m.telemetry_encode(events)
            path.write_bytes(raw)
            changed = {**record, "telemetry_sha256": sha256(raw).hexdigest(),
                       "candidate_telemetry_sha256": sha256(raw).hexdigest()}
            with self.subTest(change=change), self.assertRaises((RuntimeError, ValueError)):
                q.verify_timeout(m, ident, config, changed)

    def test_timed_out_quarantine_preserves_persistent_circuit_breaker(self):
        ident = "62cd6be132ba34a068488976"
        prior = "69bb94fa8beeb1d7e49bbf7d"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        raw = (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes()
        self.publish_test_receipt(ident, config, record)
        path = self.root / "results/telemetry" / (ident + ".jsonl")
        path.write_bytes(raw)
        self.assertEqual((record["agent_exit"], record["termination_reason"]), (124, "agent_timeout"))
        self.assertEqual(q.verify_timeout(m, ident, config, record), record)
        self.assertEqual(q.disposition(m, ident, config, 212, {}, 16)[1], "operational_quarantine")
        for _ in range(2):
            quarantines = {13: [prior]}
            with self.assertRaisesRegex(RuntimeError, "second operational failure"):
                q.disposition(m, ident, config, 212, quarantines, 16)
            self.assertEqual(quarantines, {13: [prior]})
        for change in (
            {"agent_exit": 1}, {"termination_reason": None},
            {"agent_exit": 126, "termination_reason": "provider_transient_exhausted"},
            {"agent_exit": 125, "termination_reason": "request_budget_exhausted",
             "failure_categories": record["failure_categories"]+["local_budget_exhausted"]},
            {"grade": {"score_percent": 100}}, {"patch_sha256": "0"*64},
        ):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                q.verify_timeout(m, ident, config, {**record, **change})
        events = [json.loads(line) for line in raw.splitlines()]
        for phase, change in (("termination", {"termination": None}),
                              ("execution", {"exit_code": 1}),
                              ("execution", {"interventions": 1})):
            altered = json.loads(json.dumps(events))
            next(e["data"] for e in altered if e["data"].get("phase") == phase).update(change)
            encoded = m.telemetry_encode(altered)
            path.write_bytes(encoded)
            changed = {**record, "telemetry_sha256": sha256(encoded).hexdigest(),
                       "candidate_telemetry_sha256": sha256(encoded).hexdigest()}
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                q.verify_timeout(m, ident, config, changed)
        path.write_bytes(raw)

    def test_mixed_operational_quarantine(self):
        ident = "9b77ae2c2fe1281f8536548e"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        raw = (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes()
        path = self.root / "results/telemetry" / (ident + ".jsonl")
        path.write_bytes(raw)
        self.publish_test_receipt(ident, config, record)
        quarantines = {1: [q.KNOWN_TIMEOUT]}
        result, kind = q.disposition(m, ident, config, 203, quarantines, 16)
        self.assertEqual(kind, "operational_quarantine")
        self.assertEqual(result, record)
        self.assertEqual(quarantines, {1: [q.KNOWN_TIMEOUT], 12: [ident]})
        self.assertNotIn("grade", result)
        with self.assertRaisesRegex(RuntimeError, "second operational failure"):
            q.disposition(m, ident, config, 203, {12: ["previous"]}, 16)
        for change in (
            {"grade": {"score_percent": 0}}, {"patch_sha256": "0"*64},
            {"failure_categories": ["upstream_transport"]},
            {"termination_reason": "provider_transient_exhausted"},
            {"reported_models": ["wrong"]}, {"status": "graded"},
            {"reason": "test_integrity_failure"}, {"requests": 129},
        ):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                q.verify_timeout(m, ident, config, {**record, **change})
        llm = [e["data"] for e in map(json.loads, raw.splitlines()) if e["event_type"] == "llm"]
        q.verify_operational_sequence(ident, config["model"], record["requested_model"], llm)
        for index, change in (
            (0, {"served_model": "wrong"}), (3, {"error": "transport"}),
            (3, {"latency_ms": 1}), (3, {"completion_tokens": 1}),
            (12, {"backoff_ms": 1}), (13, {"retry_ordinal": 0}),
            (13, {"logical_request": 14, "retry_ordinal": 0}),
            (14, {"status": 429}), (14, {"retry_ordinal": 1}),
        ):
            modified = json.loads(json.dumps(llm))
            modified[index].update(change)
            with self.subTest(index=index, change=change), self.assertRaises(RuntimeError):
                q.verify_operational_sequence(ident, config["model"], record["requested_model"], modified)
        path.write_bytes(raw + b" ")
        with self.assertRaises(RuntimeError):
            q.verify_timeout(m, ident, config, record)

    def copy_known_nochange(self):
        self.copy_genuine_prefix()
        ident = nc.KNOWN
        for folder, suffix in (("attempts", ".json"), ("telemetry", ".jsonl")):
            path = Path("results") / folder / (ident + suffix)
            shutil.copyfile(ROOT / path, self.root / path)
        path = self.root / nc.INCIDENT
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / nc.INCIDENT, path)

    def synthetic_nochange(self, index=20, capture=True, exit_one=False, alias=False):
        ident, config = self.pending[index]
        original = json.loads((ROOT / nc.INCIDENT).read_bytes())
        record = json.loads((ROOT / "results/attempts" / (nc.KNOWN + ".json")).read_bytes())
        record.update(config, attempt_id=ident, run_id=999999999997,
                      dispatch_baseline=999999999996)
        model = v10.STANDING_MODELS[config["model"]]
        record.update(requested_model=model, reported_models=[model])
        original.update(run_id=str(record["run_id"]), agent=config["agent"],
                        model_profile=config["model"], task=config["task"],
                        requested_model=model, reported_models=[model])
        served = model
        if alias:
            assert config["model"] == "super"
            served = m.SUPER_SERVED_ALIAS
            record.update(reported_models=[served],
                          model_identity_qualification="provider_route_alias_checkpoint_unverified")
            original.update(reported_models=[served])
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (nc.KNOWN + ".jsonl")).read_text().splitlines()]
        for event in events:
            if event["event_type"] == "llm":
                event["data"].update(run_id=str(record["run_id"]),
                                     requested_model=model, served_model=served)
        if exit_one:
            for item in (record, original):
                item.update(agent_exit=1, clean_exit=False,
                            failure_categories=["agent_nonzero_exit"])
            for event in events:
                data = event["data"]
                if event["event_type"] == "agent":
                    if data["phase"] == "execution":
                        data.update(exit_code=1, outcome="failed")
                    elif data["phase"] == "completion":
                        data.update(phase="termination", outcome="failed", termination=None)
        raw = m.telemetry_encode(events)
        sha = sha256(raw).hexdigest()
        original["telemetry_sha256"] = sha
        record.update(telemetry_sha256=sha, candidate_telemetry_sha256=sha)
        candidate = {"run.json": json.dumps(original).encode(), "telemetry.jsonl": raw}
        if capture:
            nc.capture(record, original, candidate, None)
        (self.root / "results/telemetry" / (ident + ".jsonl")).write_bytes(raw)
        self.publish_test_receipt(ident, config, record)
        return ident, config, record, original, candidate

    def test_original_route_alias_nochange(self):
        ident, config = next((i, cfg) for i, cfg in self.pending if i == nc.KNOWN_ALIAS)
        path = Path("results/attempts") / (ident + ".json")
        raw = (ROOT / path).read_bytes()
        record = json.loads(raw)
        telemetry = Path("results/telemetry") / (ident + ".jsonl")
        shutil.copyfile(ROOT / telemetry, self.root / telemetry)
        incident = self.root / nc.ALIAS_INCIDENT
        incident.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / nc.ALIAS_INCIDENT, incident)
        self.publish_test_receipt(ident, config, record, terminal_raw=raw)
        self.assertEqual(nc.verify(m, ident, config, record), record)
        terminal, kind = q.disposition(m, ident, config, 171, {}, 16)
        self.assertEqual(kind, "scientific_no_change")
        self.assertEqual(terminal, record)
        self.assertNotIn("grade", record)
        self.assertEqual(self.receipt(ident).read_bytes(), raw)
        incident.write_bytes(incident.read_bytes() + b" ")
        with self.assertRaisesRegex(RuntimeError, "pinned alias incident changed"):
            nc.verify(m, ident, config, record)

    def test_future_alias_capture_and_verification(self):
        index = next(i for i, (ident, cfg) in enumerate(self.pending)
                     if cfg["model"] == "super" and ident != nc.KNOWN_ALIAS)
        ident, config, record, original, candidate = self.synthetic_nochange(index=index, alias=True)
        self.assertEqual(record[nc.FIELD]["schema"], "v11_no_change_route_alias_v1")
        self.assertEqual(record[nc.FIELD]["reported_models"], [m.SUPER_SERVED_ALIAS])
        self.assertEqual(nc.verify(m, ident, config, record), record)
        for change in (
            {"reported_models": ["private/other"]},
            {"reported_models": [m.SUPER_SERVED_ALIAS, m.SUPER_REQUESTED]},
            {"model_identity_qualification": "provider_response_exact"},
            {"model_identity_policy": "other"},
            {"model": "bolt"},
        ):
            copy = {**record, **change}
            copy.pop(nc.FIELD)
            nc.capture(copy, original, candidate, None)
            self.assertNotIn(nc.FIELD, copy, change)
        changed = {**original, "reported_models": [m.SUPER_REQUESTED]}
        copy = dict(record)
        copy.pop(nc.FIELD)
        nc.capture(copy, changed, {**candidate, "run.json": json.dumps(changed).encode()}, None)
        self.assertNotIn(nc.FIELD, copy)
        with self.assertRaises(RuntimeError):
            nc.verify(m, ident, config, {**record, nc.FIELD: {
                **record[nc.FIELD], "model_identity_qualification": "provider_response_exact"}})

    def test_nochange_actual_prefix_preserves_original_dispositions(self):
        self.copy_known_nochange()
        before = self.receipt(nc.KNOWN).read_bytes()
        state = c.plan(m)
        self.assertEqual(state["cursor"],20)
        self.assertEqual(state["scientific_count"],19)
        self.assertEqual(state["no_changes"],[nc.KNOWN])
        self.assertEqual(state["quarantines"],{1:[q.KNOWN_TIMEOUT]})
        self.assertEqual(state["selected"],self.pending[20:32])
        self.assertEqual(self.receipt(nc.KNOWN).read_bytes(),before)
        self.assertNotIn("grade",json.loads(before))

    def test_known_nochange_pinned_artifact_and_receipt(self):
        self.copy_known_nochange()
        for path in (self.root / nc.INCIDENT,self.receipt(nc.KNOWN)):
            raw = path.read_bytes()
            path.write_bytes(raw+b" ")
            with self.assertRaisesRegex(RuntimeError,"pinned incident changed"):
                c.plan(m)
            path.write_bytes(raw)

    def test_future_capture_and_restart(self):
        self.copy_known_nochange()
        ident, config, record, _, _ = self.synthetic_nochange()
        self.assertIn(nc.FIELD,record)
        state = c.plan(m)
        self.assertEqual(state["cursor"],21)
        self.assertEqual(state["scientific_count"],20)
        self.assertEqual(state["no_changes"],[nc.KNOWN,ident])
        self.assertEqual(state["quarantines"],{1:[q.KNOWN_TIMEOUT]})
        self.assertEqual(state["selected"],self.pending[21:32])

    def test_future_missing_attestation_remains_hold(self):
        self.copy_known_nochange()
        ident, _, record, _, _ = self.synthetic_nochange(capture=False)
        self.assertNotIn(nc.FIELD,record)
        with self.assertRaises(RuntimeError):
            c.plan(m)

    def test_capture_rejects_ambiguous_originals(self):
        ident, config, record, original, candidate = self.synthetic_nochange(capture=False)
        for change in (
            {"candidate":True},{"candidate":0},{"candidate":None},
            {"patch_withheld":"output_validation"},{"harness_error":"OSError"},
            {"telemetry_error":"ValueError"},{"agent_error":"unknown_option"},
            {"check_exit_codes":{"unit":0,"visible":0}},
            {"check_exit_codes":{"unit":125,"visible":1}},
            {"check_exit_codes":{"unit":True,"visible":1}},
            {"check_exit_codes":{"unit":1}},
            {"transport_failure_types":["TimeoutError"]},{"failure_categories":["upstream_transport"]},
            {"agent_exit":1},{"clean_exit":False},{"passed":True},
            {"run_attempt":"2"},{"run_id":"1"},{"source_revision":"wrong"},
            {"provider":"other"},{"task":"other"},{"reported_models":["other"]},
            {"telemetry_sha256":"0"*64},{"transient_retries":1},
            {"provider_statuses":[200.0]*4},{"telemetry_event_count":8.0},
            {"upstream_requests":4.0},
        ):
            changed = {**original,**change}
            copy = dict(record)
            nc.capture(copy,changed,{**candidate,"run.json":json.dumps(changed).encode()},None)
            self.assertNotIn(nc.FIELD,copy,change)
        for files, grade in (({**candidate,"result.patch":b"x"},None),
                             (candidate,{"grade.json":b"{}"})):
            copy=dict(record)
            nc.capture(copy,original,files,grade)
            self.assertNotIn(nc.FIELD,copy)

    def test_future_verifier_rejects_substitution(self):
        ident, config, record, _, _ = self.synthetic_nochange()
        att = record[nc.FIELD]
        for change in ({"candidate":True},{"candidate":0},
                       {"run_id":"1"},{"task":"other"},{"schema":"wrong"},
                       {"check_exit_codes":{"unit":0,"visible":0}},
                       {"check_exit_codes":{"unit":0,"visible":1}},
                       {"original_receipt_sha256":"0"*64},
                       {"telemetry_sha256":"0"*64}):
            with self.assertRaises(RuntimeError):
                nc.verify(m,ident,config,{**record,nc.FIELD:{**att,**change}})
        for change in ({"status":"graded"},{"grade":{"score_percent":100}},
                       {"failure_categories":["upstream_transport"]},
                       {"provider_statuses":[200,200,200,None]},
                       {"provider_statuses":[200.0]*4},
                       {"telemetry_event_count":8.0},
                       {"clean_exit":False},{"requested_model":"other"}):
            with self.assertRaises(RuntimeError):
                nc.verify(m,ident,config,{**record,**change})
        patch=self.root/"results/patches"/(ident+".patch")
        patch.write_bytes(b"unexpected")
        with self.assertRaises(RuntimeError):
            nc.verify(m,ident,config,record)
        patch.unlink()
        telemetry=self.root/"results/telemetry"/(ident+".jsonl")
        telemetry.write_bytes(telemetry.read_bytes()+b" ")
        with self.assertRaises(RuntimeError):
            nc.verify(m,ident,config,record)

    def test_capture_rejects_malformed_published_numeric_fields(self):
        _, _, record, original, candidate = self.synthetic_nochange(capture=False)
        for change in ({"provider_statuses":[200.0]*4},
                       {"telemetry_event_count":8.0},{"requests":4.0}):
            copy = {**record,**change}
            nc.capture(copy,original,candidate,None)
            self.assertNotIn(nc.FIELD,copy)

    def test_terminal_publication_rejects_later_committed_substitution(self):
        self.copy_known_nochange()
        ident, config, record, _, _ = self.synthetic_nochange()
        self.assertEqual(c.plan(m)["cursor"],21)
        path = self.receipt(ident)
        head = self.history_git("rev-parse","HEAD").decode().strip()
        for change in ({"original_receipt_sha256":"0"*64},
                       {"check_exit_codes":{"unit":0,"visible":1}}):
            changed = {**record,nc.FIELD:{**record[nc.FIELD],**change}}
            path.write_text(json.dumps(changed))
            self.history_git("add","--",str(path.relative_to(self.root)))
            self.history_git("commit","-qm","substitution after publication")
            with self.assertRaisesRegex(RuntimeError,"terminal publication history changed"):
                c.plan(m)
            self.history_git("reset","--hard",head)
        changed = dict(record)
        changed.pop(nc.FIELD)
        changed.update(status="graded",grade={"score_percent":100})
        path.write_text(json.dumps(changed))
        self.history_git("add","--",str(path.relative_to(self.root)))
        self.history_git("commit","-qm","classification substitution")
        with self.assertRaisesRegex(RuntimeError,"terminal publication history changed"):
            c.plan(m)
        # A later restoration of the original bytes is not a valid history.
        path.write_text(json.dumps(record))
        self.history_git("add","--",str(path.relative_to(self.root)))
        self.history_git("commit","-qm","restore original bytes")
        with self.assertRaisesRegex(RuntimeError,"terminal publication history changed"):
            c.plan(m)

    def test_terminal_publication_rejects_uncommitted_and_missing_history(self):
        ident, config, record, _, _ = self.synthetic_nochange()
        path = self.receipt(ident)
        raw = path.read_bytes()
        path.write_bytes(raw+b" ")
        with self.assertRaisesRegex(RuntimeError,"terminal publication receipt changed"):
            nc.verify(m,ident,config,record)
        path.write_bytes(raw)
        self.history_git("reset","--soft","HEAD~1")
        with self.assertRaisesRegex(RuntimeError,"terminal publication history changed"):
            nc.verify(m,ident,config,record)

    def test_future_capture_survives_controller_execution(self):
        self.copy_known_nochange()
        ident = self.pending[20][0]
        env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
               "V11_REVIEWED_AUTHORISED": "true"}
        def evaluate(repository, attempt, record, runner, path, publish):
            self.assertEqual(attempt,ident)
            self.synthetic_nochange()
        # Stop on the time bound after exactly one new attempt, then reconcile.
        with (mock.patch.object(m,"REF",reg.TAG),
              mock.patch.object(m,"repo",return_value=c.REPOSITORY),
              mock.patch.object(m,"revision",return_value=reg.RUNNER),
              mock.patch.object(m,"evaluate",side_effect=evaluate) as run,
              mock.patch.object(c.time,"monotonic",side_effect=[0,0,c.START_LIMIT_SECONDS]),
              mock.patch.dict("os.environ",env,clear=True)):
            c.execute(m,self.args(dry_run=False,publish=True),argparse.ArgumentParser())
            self.assertEqual(run.call_count,1)
        self.assertEqual(c.plan(m)["no_changes"],[nc.KNOWN,ident])

    def copy_patch_rejection_prefix(self, end=22):
        self.copy_known_nochange()
        for ident, config in self.pending[20:end]:
            for folder, suffix in (("patches", ".patch"), ("telemetry", ".jsonl")):
                path = Path("results") / folder / (ident + suffix)
                if (ROOT / path).is_file():
                    shutil.copyfile(ROOT / path, self.root / path)
            record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
            self.publish_test_receipt(ident, config, record)
            # Genuine incident is byte-pinned, including canonical formatting.
            path = self.receipt(ident)
            actual = (ROOT / "results/attempts" / (ident + ".json")).read_bytes()
            # Match publication serialization, not a later receipt rewrite.
            path.write_bytes(actual)
            self.history_git("add","--",str(path.relative_to(self.root)))
            self.history_git("commit","--amend","--no-edit","-q")

    def synthetic_patch_rejection(self, index=22, raw=None, reason=None):
        ident, config = self.pending[index]
        record = json.loads((ROOT / "results/attempts" / (pr.KNOWN + ".json")).read_bytes())
        record.update(config, attempt_id=ident, run_id=999999999995,
                      dispatch_baseline=999999999994)
        model = v10.STANDING_MODELS[config["model"]]
        record.update(requested_model=model, reported_models=[model])
        if raw is None:
            raw=(ROOT / "results/patches" / (pr.KNOWN + ".patch")).read_bytes()
        record["patch_sha256"]=sha256(raw).hexdigest()
        if reason is None:
            reason=pr.prevalidation_reason(raw)
        record["reason"]=reason
        record["grade"].update(task=config["task"],reason=reason)
        record["grade_sha256"]=sha256((json.dumps(record["grade"],indent=2,sort_keys=True)+"\n").encode()).hexdigest()
        events=[json.loads(x) for x in (ROOT / "results/telemetry" / (pr.KNOWN+".jsonl")).read_bytes().splitlines()]
        for event in events:
            if event["event_type"]=="llm":
                event["data"].update(run_id=str(record["run_id"]),requested_model=model,served_model=model)
            elif event["event_type"]=="code_change":
                event["data"]=m.patch_stats(raw)
            elif event["event_type"]=="grader":
                event["data"]["receipt_sha256"]=record["grade_sha256"]
        ledger=m.telemetry_encode(events)
        record["telemetry_sha256"]=sha256(ledger).hexdigest()
        record["candidate_telemetry_sha256"]=sha256(m.telemetry_encode(
            [e for e in events if e["event_type"] not in {"grader","code_change"}])).hexdigest()
        record["telemetry_metrics"]=m.aggregate_telemetry(events)
        (self.root/"results/patches"/(ident+".patch")).write_bytes(raw)
        (self.root/"results/telemetry"/(ident+".jsonl")).write_bytes(ledger)
        self.publish_test_receipt(ident,config,record)
        return ident,config,record

    def test_actual_patch_rejection_reconciles_without_score(self):
        self.copy_patch_rejection_prefix()
        before=self.receipt(pr.KNOWN).read_bytes()
        state=c.plan(m)
        self.assertEqual(state["cursor"],22)
        self.assertEqual(state["scientific_count"],21)
        self.assertEqual(state["patch_rejections"],[pr.KNOWN])
        self.assertEqual(state["no_changes"],[nc.KNOWN])
        self.assertEqual(state["quarantines"],{1:[q.KNOWN_TIMEOUT]})
        self.assertEqual(state["selected"],self.pending[22:32])
        self.assertEqual(self.receipt(pr.KNOWN).read_bytes(),before)
        self.assertNotIn("score_percent",json.loads(before)["grade"])

    def test_future_patch_rejection_remains_hold(self):
        self.copy_patch_rejection_prefix()
        ident,config,record=self.synthetic_patch_rejection()
        with self.assertRaises(RuntimeError):
            c.plan(m)
        with self.assertRaisesRegex(RuntimeError,"attribution not independently established"):
            pr.verify(m,ident,config,record)

    def test_valid_source_parser_false_positive_remains_hold(self):
        self.copy_patch_rejection_prefix()
        raw=(b"diff --git a/src/x.py b/src/x.py\n"
             b"--- a/src/x.py\n+++ b/src/x.py\n"
             b"@@ -1,3 +1,3 @@\n text = \"\"\"\n-old\n"
             b"+++ legitimate text\n \"\"\"\n")
        self.assertEqual(pr.prevalidation_reason(raw),"mismatched_patch_file")
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            (work/"src").mkdir()
            (work/"src/x.py").write_text('text = """\nold\n"""\n')
            subprocess.run(["git","apply","--check","-"],input=raw,
                           cwd=work,check=True,capture_output=True)
        self.synthetic_patch_rejection(raw=raw)
        with self.assertRaises(RuntimeError):
            c.plan(m)

    def test_all_future_structural_rejection_reasons_hold(self):
        for index,(reason,raw) in enumerate((
            ("invalid_patch_paths",b"diff --git a/src/a b.py b/src/a b.py\n"),
            ("non_source_patch",b"diff --git a/tests/x.py b/tests/x.py\n"),
            ("unsafe_patch_operation",b"diff --git a/src/x.py b/src/x.py\nnew file mode 100755\n"),
        ),22):
            with self.subTest(reason=reason):
                self.assertEqual(pr.prevalidation_reason(raw),reason)
                self.assertEqual(reason in pr.REASONS, reason == "invalid_patch_paths")
                ident,config,_=self.synthetic_patch_rejection(index=index,raw=raw)
                with self.assertRaises(RuntimeError):
                    q.disposition(m,ident,config,index,{},16)
        self.assertEqual(pr.REASONS,{"mismatched_patch_file", "invalid_patch_paths"})

    def test_patch_rejection_grader_timestamp(self):
        self.copy_patch_rejection_prefix()
        ident=pr.KNOWN
        config=dict(self.pending)[ident]
        record=json.loads(self.receipt(ident).read_bytes())
        self.assertTrue(pr.valid_utc_timestamp(record["grade"]["grader_started_at"]))
        for bad in ("not-a-dateZ","2026-02-30T00:00:00.000Z",
                    "2026-12-03T25:00:00.000Z","2026-12-03T00:00:60.000Z",
                    "2026-12-03T00:00:00.000+00:00",None,42):
            with self.subTest(bad=bad):
                self.assertFalse(pr.valid_utc_timestamp(bad))
        # Exercise verifier with a consistently malformed receipt and grader
        # event, recomputed digests and a matching synthetic publication pin.
        # No real evidence or trust anchor is modified.
        path=self.receipt(ident)
        telemetry=self.root/"results/telemetry"/(ident+".jsonl")
        record["grade"]["grader_started_at"]="not-a-dateZ"
        record["grade_sha256"]=sha256((json.dumps(record["grade"],indent=2,sort_keys=True)+"\n").encode()).hexdigest()
        events=[json.loads(line) for line in telemetry.read_bytes().splitlines()]
        for event in events:
            if event["event_type"]=="grader":
                event["started_at"]="not-a-dateZ"
                event["data"]["receipt_sha256"]=record["grade_sha256"]
        ledger=m.telemetry_encode(events)
        record["telemetry_sha256"]=sha256(ledger).hexdigest()
        telemetry.write_bytes(ledger)
        path.write_text(json.dumps(record))
        self.history_git("add","--",str(path.relative_to(self.root)))
        self.history_git("commit","--amend","--no-edit","-q")
        with mock.patch.object(pr,"KNOWN_RECEIPT",sha256(path.read_bytes()).hexdigest()):
            with self.assertRaisesRegex(RuntimeError,"invalid scientific rejection receipt"):
                pr.verify(m,ident,config,record)

    def test_frozen_prevalidation_order_and_unsupported_reasons(self):
        prefix=b"diff --git a/src/x.py b/src/x.py\n"
        cases=[
            (b"", "invalid_patch_size_or_encoding"),
            (b"\xff","invalid_utf8"),
            (b"not a patch","invalid_patch_header"),
            (b"diff --git a/src/a b.py b/src/a b.py\n","invalid_patch_paths"),
            (b"diff --git a/tests/x.py b/tests/x.py\n","non_source_patch"),
            (prefix+b"new file mode 100755\n","unsafe_patch_operation"),
            (prefix+b"--- a/src/x.py\n+++ b/src/y.py\n","mismatched_patch_file"),
            (prefix+b"--- a/src/x.py\n+++ b/src/x.py\n",None),
        ]
        for raw,expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(pr.prevalidation_reason(raw),expected)
        self.assertNotIn("invalid_patch_header",pr.REASONS)
        self.assertNotIn("patch_does_not_apply",pr.REASONS)
        self.assertNotIn("test_integrity_failure",pr.REASONS)
        self.assertNotIn("grader_execution_error",pr.REASONS)

    def test_future_patch_rejection_reason_mismatch_holds(self):
        self.copy_patch_rejection_prefix()
        self.synthetic_patch_rejection(reason="unsafe_patch_operation")
        with self.assertRaises(RuntimeError):
            c.plan(m)

    def test_future_patch_rejection_ambiguous_grade_holds(self):
        self.copy_patch_rejection_prefix()
        self.synthetic_patch_rejection(reason="grader_execution_error")
        with self.assertRaises(RuntimeError):
            c.plan(m)

    def test_patch_rejection_pinned_receipt_and_evidence(self):
        self.copy_patch_rejection_prefix()
        for folder,suffix in (("attempts",".json"),("patches",".patch"),("telemetry",".jsonl")):
            path=self.root/"results"/folder/(pr.KNOWN+suffix)
            raw=path.read_bytes()
            path.write_bytes(raw+b" ")
            with self.assertRaises(RuntimeError):
                c.plan(m)
            path.write_bytes(raw)
        self.assertEqual(c.plan(m)["cursor"],22)

    def test_patch_rejection_future_receipt_rewrite_holds(self):
        self.copy_patch_rejection_prefix()
        ident,_,record=self.synthetic_patch_rejection()
        path=self.receipt(ident)
        record["grade"]["score_percent"]=100
        path.write_text(json.dumps(record))
        self.history_git("add","--",str(path.relative_to(self.root)))
        self.history_git("commit","-qm","substituted grade")
        with self.assertRaisesRegex(RuntimeError,"terminal publication history changed"):
            c.plan(m)

    def test_patch_rejection_noncanonical_grade_digest_holds(self):
        self.copy_patch_rejection_prefix()
        ident=pr.KNOWN
        config=dict(self.pending)[ident]
        record=json.loads(self.receipt(ident).read_bytes())
        # An internally changed first publication cannot masquerade as the
        # original grade artifact just by retaining its old digest.
        record["grade"]["grader_elapsed_ms"]+=1
        path=self.receipt(ident)
        path.write_text(json.dumps(record))
        self.history_git("add","--",str(path.relative_to(self.root)))
        self.history_git("commit","--amend","--no-edit","-q")
        with mock.patch.object(pr,"KNOWN_RECEIPT",sha256(path.read_bytes()).hexdigest()):
            with self.assertRaisesRegex(RuntimeError,"original grade digest mismatch"):
                pr.verify(m,ident,config,record)

    def test_aider_collection_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=25)
        ident = "761cd4923a36e4e8505b5715"
        original = self.receipt(ident).read_bytes()
        state = c.plan(m)
        self.assertEqual(state["cursor"], 25)
        self.assertEqual(state["scientific_count"], 24)
        self.assertEqual(state["selected"], self.pending[25:32])
        self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
        self.assertEqual(state["no_changes"], [nc.KNOWN])
        self.assertEqual(state["patch_rejections"], [pr.KNOWN])
        record = json.loads(original)
        self.assertEqual(record["status"], "ungradeable")
        self.assertNotIn("score_percent", record["grade"])
        self.assertEqual(self.receipt(ident).read_bytes(), original)

    def test_aider_collection_pins_and_status_substitution(self):
        self.copy_patch_rejection_prefix(end=25)
        ident = "761cd4923a36e4e8505b5715"
        config = dict(self.pending)[ident]
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            path = self.root / "results" / folder / (ident + suffix)
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.subTest(folder=folder), self.assertRaises(RuntimeError):
                v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)
            path.write_bytes(original)
        record = json.loads(self.receipt(ident).read_bytes())
        record.update(status="graded", grade={"status": "graded", "score_percent": 100})
        self.receipt(ident).write_text(json.dumps(record))
        with self.assertRaisesRegex(RuntimeError, "adjudicated collection status changed"):
            v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)

    def test_aider_collection_cannot_be_reclassified(self):
        self.copy_patch_rejection_prefix(end=25)
        ident = "761cd4923a36e4e8505b5715"
        config = dict(self.pending)[ident]
        path = self.receipt(ident)
        record = json.loads(path.read_bytes())
        record[nc.FIELD] = {}
        path.write_text(json.dumps(record))
        self.history_git("add", "--", str(path.relative_to(self.root)))
        self.history_git("commit", "--amend", "--no-edit", "-q")
        with self.assertRaisesRegex(RuntimeError, "adjudicated collection receipt changed"):
            q.disposition(m, ident, config, 24, {}, 16)

    def test_future_collection_rejection_remains_hold(self):
        self.copy_patch_rejection_prefix(end=25)
        ident, config, record = self.synthetic_patch_rejection(index=25, reason="test_integrity_failure")
        self.assertNotIn(ident, v10.COLLECTION_FAILURES)
        with self.assertRaises(RuntimeError):
            c.plan(m)
        with self.assertRaises(RuntimeError):
            v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)

    def test_mini_collection_and_window_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=40)
        ident = "ec3f16e7fccda8742e1d6956"
        original = self.receipt(ident).read_bytes()
        state = c.plan(m)
        self.assertEqual((state["cursor"], state["scientific_count"]), (40, 39))
        self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
        self.assertEqual(state["selected"], self.pending[40:48])
        window = c.plan(m, max_cells=64)
        self.assertEqual(window["selected"], self.pending[40:104])
        self.assertEqual(window["quarantines"], state["quarantines"])
        self.assertEqual(self.receipt(ident).read_bytes(), original)
        self.assertNotIn("score_percent", json.loads(original)["grade"])
        config = dict(self.pending)[ident]
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            path = self.root / "results" / folder / (ident + suffix)
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.subTest(folder=folder), self.assertRaises(RuntimeError):
                v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)
            path.write_bytes(raw)
        for bound in (0, 32, 65, True, "64"):
            with self.subTest(bound=bound), self.assertRaises(RuntimeError):
                c.plan(m, max_cells=bound)

    def test_deterministic_collection_current_prefix(self):
        self.copy_patch_rejection_prefix(end=41)
        ident = "f5f617600d5770ed4a5e1725"
        config = dict(self.pending)[ident]
        original = self.receipt(ident).read_bytes()
        fixture = ROOT / "tasks/engineering/security/auth_boundary_repair_001"
        files = {}
        for folder in ("repo_before/src", "repo_before/tests", "visible_tests"):
            for path in (fixture / folder).rglob("*.py"):
                relative = str(path.relative_to(fixture))
                files[relative.removeprefix("repo_before/")] = path.read_bytes()
        with mock.patch.object(collection, "frozen_fixture", return_value=files):
            state = c.plan(m, max_cells=64)
            self.assertEqual((state["cursor"], state["scientific_count"]), (41, 40))
            self.assertEqual(state["selected"], self.pending[41:105])
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
            self.assertEqual(self.receipt(ident).read_bytes(), original)
            record = json.loads(original)
            verified, witness = collection.verify(m, ident, config, record)
            self.assertEqual(witness, ("lexical_error", "src/workspace_docs/service.py", 31))
            self.assertEqual(verified, record)
            self.assertNotIn("score_percent", verified["grade"])
            for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                path = self.root / "results" / folder / (ident + suffix)
                raw = path.read_bytes()
                path.write_bytes(raw + b" ")
                with self.subTest(folder=folder), self.assertRaises(RuntimeError):
                    q.disposition(m, ident, config, 40, {}, 16)
                path.write_bytes(raw)

    def test_cline_eof_collection_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=48)
        ident = "bb27217c54d37ec4d8ff18c1"
        config = dict(self.pending)[ident]
        original = self.receipt(ident).read_bytes()
        def fixture(m_, task):
            root = ROOT / "tasks/engineering" / task.replace(".", "/")
            return {str(path.relative_to(root)).removeprefix("repo_before/"): path.read_bytes()
                    for folder in ("repo_before/src", "repo_before/tests", "visible_tests")
                    for path in (root / folder).rglob("*.py")}
        with mock.patch.object(collection, "frozen_fixture", side_effect=fixture):
            state = c.plan(m, max_cells=64)
            self.assertEqual((state["cursor"], state["scientific_count"]), (48, 47))
            self.assertEqual(state["selected"], self.pending[48:112])
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
            verified, witness = collection.verify(m, ident, config, json.loads(original))
            self.assertEqual(witness, ("lexical_error", "src/ledger/activity.py", 2))
            self.assertEqual(verified, json.loads(original))
            self.assertEqual(self.receipt(ident).read_bytes(), original)
            self.assertNotIn("score_percent", verified["grade"])
            self.assertNotIn(ident, v10.COLLECTION_FAILURES)

    def test_nonzero_nochange_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=70)
        ident = nc.KNOWN_NONZERO
        path = self.root / nc.NONZERO_INCIDENT
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / nc.NONZERO_INCIDENT, path)
        original = self.receipt(ident).read_bytes()
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), nc.KNOWN_NONZERO_ORIGINAL)
        def fixture(m_, task):
            root = ROOT / "tasks/engineering" / task.replace(".", "/")
            return {str(p.relative_to(root)).removeprefix("repo_before/"): p.read_bytes()
                    for folder in ("repo_before/src", "repo_before/tests", "visible_tests")
                    for p in (root / folder).rglob("*.py")}
        with mock.patch.object(collection, "frozen_fixture", side_effect=fixture):
            state = c.plan(m, max_cells=64)
            self.assertEqual((state["cursor"], state["scientific_count"]), (70, 69))
            self.assertEqual(state["selected"], self.pending[70:134])
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
            self.assertIn(ident, state["no_changes"])
            self.assertEqual(self.receipt(ident).read_bytes(), original)
            self.assertNotIn("grade", json.loads(original))
        config = dict(self.pending)[ident]
        for p in (path, self.receipt(ident),
                  self.root / "results/telemetry" / (ident + ".jsonl")):
            raw = p.read_bytes()
            p.write_bytes(raw + b" ")
            with self.subTest(path=p), self.assertRaises(RuntimeError):
                q.disposition(m, ident, config, 69, {}, 16)
            p.write_bytes(raw)

    def test_future_nonzero_nochange_capture_and_restart(self):
        self.copy_known_nochange()
        ident, config, record, original, candidate = self.synthetic_nochange(exit_one=True)
        self.assertEqual(record[nc.FIELD]["schema"], "v11_no_change_v2")
        self.assertEqual(record[nc.FIELD]["agent_exit"], 1)
        self.assertIs(record[nc.FIELD]["clean_exit"], False)
        state = c.plan(m)
        self.assertEqual(state["cursor"], 21)
        self.assertEqual(state["no_changes"], [nc.KNOWN, ident])
        self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
        self.assertNotIn("grade", record)
        self.assertEqual(nc.verify(m, ident, config, record), record)
        # Capture requires the actual runner receipt and original telemetry.
        for change in ({"candidate": True}, {"harness_error": "OSError"},
                       {"agent_error": "unknown_option"}, {"agent_exit": 2},
                       {"agent_exit": 125}, {"agent_exit": True},
                       {"termination_reason": "request_budget_exhausted"},
                       {"failure_categories": ["agent_nonzero_exit", "upstream_transport"]},
                       {"transport_failure_types": ["TimeoutError"]},
                       {"patch_withheld": "output_validation"},
                       {"local_budget_rejections": 1}, {"human_interventions": 1},
                       {"clean_exit": True}):
            modified = {**original, **change}
            copy = {k: v for k, v in record.items() if k != nc.FIELD}
            nc.capture(copy, modified, {**candidate, "run.json": json.dumps(modified).encode()}, None)
            self.assertNotIn(nc.FIELD, copy, change)
        for files, grade in (({**candidate, "telemetry.jsonl": b"bad"}, None),
                             ({**candidate, "result.patch": b"x"}, None),
                             (candidate, {"grade.json": b"{}"}),
                             ({**candidate, "run.json": b"{}"}, None)):
            copy = {k: v for k, v in record.items() if k != nc.FIELD}
            nc.capture(copy, original, files, grade)
            self.assertNotIn(nc.FIELD, copy)

    def test_nonzero_nochange_lifecycle_mismatch_fails_closed(self):
        ident, config, record, _, _ = self.synthetic_nochange(exit_one=True)
        telemetry = self.root / "results/telemetry" / (ident + ".jsonl")
        events = [json.loads(line) for line in telemetry.read_bytes().splitlines()]
        for event in events:
            if event["event_type"] == "agent" and event["data"]["phase"] == "execution":
                event["data"]["exit_code"] = 0
        raw = m.telemetry_encode(events)
        sha = sha256(raw).hexdigest()
        telemetry.write_bytes(raw)
        record.update(telemetry_sha256=sha, candidate_telemetry_sha256=sha)
        record[nc.FIELD]["telemetry_sha256"] = sha
        # Even a consistent initial terminal publication cannot admit a
        # mismatched lifecycle; amend only the disposable test repository.
        self.receipt(ident).write_text(json.dumps(record))
        self.history_git("add", "--", str(self.receipt(ident).relative_to(self.root)))
        self.history_git("commit", "--amend", "--no-edit", "-q")
        with self.assertRaisesRegex(RuntimeError, "invalid lifecycle"):
            nc.verify(m, ident, config, record)

    def test_nonzero_nochange_missing_attestation_fails_closed(self):
        self.copy_known_nochange()
        self.synthetic_nochange(exit_one=True, capture=False)
        with self.assertRaises(RuntimeError):
            c.plan(m)

    def copy_nonzero_incident(self):
        path = self.root / nc.NONZERO_INCIDENT
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / nc.NONZERO_INCIDENT, path)

    def test_workspace_rejection_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=92)
        self.copy_nonzero_incident()
        ident = ws.KNOWN
        path = self.root / ws.INCIDENT
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / ws.INCIDENT, path)
        before = self.receipt(ident).read_bytes()
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), ws.KNOWN_ORIGINAL)
        def fixture(m_, task):
            root = ROOT / "tasks/engineering" / task.replace(".", "/")
            return {str(p.relative_to(root)).removeprefix("repo_before/"): p.read_bytes()
                    for folder in ("repo_before/src", "repo_before/tests", "visible_tests")
                    for p in (root / folder).rglob("*.py")}
        with mock.patch.object(collection, "frozen_fixture", side_effect=fixture), \
             mock.patch.object(ws, "verify_frozen_fixture") as guard:
            state = c.plan(m, max_cells=64)
            self.assertEqual((state["cursor"], state["scientific_count"]), (92, 91))
            self.assertEqual(state["selected"], self.pending[92:156])
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
            guard.assert_called_with(m, "feature.minimal_report_format_001")
            config = dict(self.pending)[ident]
            terminal, kind = q.disposition(m, ident, config, 91, {}, 16)
            self.assertEqual(kind, "scientific_workspace_rejection")
            self.assertNotIn("grade", terminal)
            self.assertEqual(self.receipt(ident).read_bytes(), before)
            for p in (path, self.receipt(ident),
                      self.root / "results/telemetry" / (ident + ".jsonl")):
                raw = p.read_bytes()
                p.write_bytes(raw + b" ")
                with self.subTest(path=p), self.assertRaises(RuntimeError):
                    q.disposition(m, ident, config, 91, {}, 16)
                p.write_bytes(raw)

    def synthetic_workspace(self, capture=True):
        ident, config, record, original, _ = self.synthetic_nochange(capture=False)
        record.update(reason=ws.REASON, failure_categories=["source_rejected"])
        original.update(patch_withheld=ws.REASON, failure_categories=["source_rejected"])
        for k in ws.ABSENT:
            original.pop(k, None)
        path = self.root / "results/telemetry" / (ident + ".jsonl")
        events = [json.loads(line) for line in path.read_bytes().splitlines()
                  if json.loads(line)["event_type"] != "validation"]
        raw = m.telemetry_encode(events)
        digest = sha256(raw).hexdigest()
        original.update(telemetry_sha256=digest, telemetry_event_count=len(events))
        record.update(telemetry_sha256=digest, candidate_telemetry_sha256=digest,
                      telemetry_event_count=len(events), telemetry_metrics=m.aggregate_telemetry(events))
        candidate = {"run.json": json.dumps(original).encode(), "telemetry.jsonl": raw}
        if capture:
            ws.capture(record, original, candidate, None)
        path.write_bytes(raw)
        self.receipt(ident).write_text(json.dumps(record))
        self.history_git("add", "--", str(self.receipt(ident).relative_to(self.root)))
        self.history_git("commit", "--amend", "--no-edit", "-q")
        return ident, config, record, original, candidate

    def test_future_workspace_capture_and_restart(self):
        self.copy_known_nochange()
        ident, config, record, original, candidate = self.synthetic_workspace()
        self.assertEqual(record[ws.FIELD]["schema"], "v11_workspace_rejection_v1")
        with mock.patch.object(ws, "verify_frozen_fixture"):
            state = c.plan(m)
            self.assertEqual((state["cursor"], state["scientific_count"]), (21, 20))
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
            self.assertEqual(ws.verify(m, ident, config, record), record)
            self.assertNotIn("grade", record)
        for change in ({"candidate": False}, {"check_exit_codes": None},
                       {"agent_exit": 1}, {"clean_exit": False},
                       {"patch_withheld": "output_validation"}, {"passed": True},
                       {"harness_error": "OSError"}, {"agent_error": "unknown_option"},
                       {"transport_failure_types": ["TimeoutError"]},
                       {"failure_categories": ["source_rejected", "upstream_transport"]},
                       {"termination_reason": "request_budget_exhausted"},
                       {"human_interventions": 1}, {"provider_statuses": [200.0]*4}):
            changed = {**original, **change}
            copy = {k: v for k, v in record.items() if k != ws.FIELD}
            ws.capture(copy, changed, {**candidate, "run.json": json.dumps(changed).encode()}, None)
            self.assertNotIn(ws.FIELD, copy, change)
        for files, grade in (({**candidate, "telemetry.jsonl": b"bad"}, None),
                             ({**candidate, "result.patch": b"x"}, None),
                             (candidate, {"grade.json": b"{}"}),
                             ({**candidate, "run.json": b"{}"}, None)):
            copy = {k: v for k, v in record.items() if k != ws.FIELD}
            ws.capture(copy, original, files, grade)
            self.assertNotIn(ws.FIELD, copy)

    def test_workspace_missing_attestation_fails_closed(self):
        ident, config, record, _, _ = self.synthetic_workspace(capture=False)
        with self.assertRaisesRegex(RuntimeError, "missing original workspace attestation"):
            q.disposition(m, ident, config, 20, {}, 16)
        self.assertNotIn(ws.FIELD, record)

    def test_workspace_fixture_guard_rejects_unsafe_git_entries(self):
        task = "feature.minimal_report_format_001"
        root = "tasks/engineering/feature/minimal_report_format_001/"
        def entry(mode, size, path, kind="blob"):
            return f"{mode} {kind} {'a'*40} {size}\t{root}{path}\0".encode()
        baseline = entry("100644", 4, "repo_before/src/x.py") + entry(
            "100644", 8, "visible_tests/test_x.py")
        with mock.patch.object(ws.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout=baseline)):
            ws.verify_frozen_fixture(m, task)
        for extra in (entry("120000", 4, "repo_before/link"),
                      entry("160000", "-", "repo_before/module", "commit"),
                      entry("100644", 262145, "repo_before/large"),
                      entry("100644", 4, "repo_before/.git/config"),
                      entry("100644", 4, "repo_before/visible_tests/x.py"),
                      entry("100644", 4, "repo_before/src/x.py")):
            with mock.patch.object(ws.subprocess, "run", return_value=SimpleNamespace(
                    returncode=0, stdout=baseline+extra)):
                with self.assertRaises(ValueError):
                    ws.verify_frozen_fixture(m, task)

    def test_workspace_unsafe_baseline_stays_hold(self):
        ident, config, record, _, _ = self.synthetic_workspace()
        with mock.patch.object(ws, "verify_frozen_fixture", side_effect=ValueError("unsafe")):
            with self.assertRaisesRegex(RuntimeError, "unsafe or unavailable frozen fixture"):
                ws.verify(m, ident, config, record)

    def test_http502_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=108)
        self.copy_nonzero_incident()
        incident = self.root / ws.INCIDENT
        shutil.copyfile(ROOT / ws.INCIDENT, incident)
        ident = "4e6c34d0af8bbb74c264c6d6"
        original = self.receipt(ident).read_bytes()
        config = dict(self.pending)[ident]
        def fixture(m_, task):
            root = ROOT / "tasks/engineering" / task.replace(".", "/")
            return {str(p.relative_to(root)).removeprefix("repo_before/"): p.read_bytes()
                    for folder in ("repo_before/src", "repo_before/tests", "visible_tests")
                    for p in (root / folder).rglob("*.py")}
        with mock.patch.object(collection, "frozen_fixture", side_effect=fixture), \
             mock.patch.object(ws, "verify_frozen_fixture"):
            state = c.plan(m, max_cells=64)
            self.assertEqual((state["cursor"], state["scientific_count"]), (108, 107))
            self.assertEqual(state["selected"], self.pending[108:172])
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
        verified, kind = q.disposition(m, ident, config, 107, {}, 16)
        self.assertEqual(kind, "scientific_terminal")
        self.assertEqual(verified["grade"]["score_percent"], 100)
        self.assertEqual(verified["provider_statuses"], [200]*6 + [502, 200, 200])
        self.assertEqual(self.receipt(ident).read_bytes(), original)
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            path = self.root / "results" / folder / (ident + suffix)
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.subTest(folder=folder), self.assertRaises(RuntimeError):
                q.disposition(m, ident, config, 107, {}, 16)
            path.write_bytes(raw)

    def http502_evidence(self):
        ident = "4e6c34d0af8bbb74c264c6d6"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        patch = (ROOT / "results/patches" / (ident + ".patch")).read_bytes()
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes().splitlines()]
        return ident, config, record, events, patch

    def test_http502_strict_continuation_semantics(self):
        ident, config, record, events, patch = self.http502_evidence()
        # Original publication is separately challenged in the full-prefix test.
        # Here mutate copies and rehash their source ledger to exercise semantic checks.
        with mock.patch.object(nc, "verify_publication"):
            v10._verified_v11_http502_continuation(m, ident, config, record, events, patch)
            for change in ({"failure_categories": ["upstream_transport"]},
                           {"termination_reason": "provider_transient_exhausted"},
                           {"clean_exit": False}, {"workflow_conclusion": "failure"},
                           {"model_identity_qualification": "provider_route_alias_checkpoint_unverified"},
                           {"status": "ungradeable"},
                           {"provider_statuses": [502]+[200]*8},
                           {"provider_statuses": [200]*8+[502]},
                           {"provider_statuses": [200]*5+[502,502,200,200]},
                           {"provider_statuses": [200]*5+[503,502,200,200]},
                           {"candidate_telemetry_sha256": "0"*64},
                           {"grade_sha256": "0"*64}):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    v10._verified_v11_http502_continuation(
                        m, ident, config, {**record, **change}, events, patch)
            for index, change in ((8, {"error": "timeout"}), (8, {"served_model": record["requested_model"]}),
                                  (8, {"completion_tokens": 1}), (9, {"logical_request": 7}),
                                  (9, {"retry_ordinal": 1}), (9, {"backoff_ms": 30000}),
                                  (9, {"served_model": "wrong"})):
                modified = json.loads(json.dumps(events))
                modified[index]["data"].update(change)
                new = dict(record)
                new["candidate_telemetry_sha256"] = sha256(m.telemetry_encode(
                    [e for e in modified if e["event_type"] not in {"code_change", "grader"}])).hexdigest()
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    v10._verified_v11_http502_continuation(m, ident, config, new, modified, patch)
            modified = json.loads(json.dumps(events))
            modified[-1]["data"]["test_outcome"] = "failed"
            with self.assertRaisesRegex(RuntimeError, "independent grade evidence"):
                v10._verified_v11_http502_continuation(m, ident, config, record, modified, patch)
            with self.assertRaises(RuntimeError):
                v10._verified_v11_http502_continuation(m, ident, config, record, events, patch+b"x")

    def test_mixed_provider_interruption_actual_and_adversarial(self):
        ident = "f8a4c4f2325c07dfc37327c9"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        patch = (ROOT / "results/patches" / (ident + ".patch")).read_bytes()
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes().splitlines()]
        llm = [e["data"] for e in events if e["event_type"] == "llm"]
        self.assertEqual(record["provider_statuses"], [200]*9+[None,None,200,429,200,200])
        with mock.patch.object(nc, "verify_publication"):
            v10._verified_v11_http502_continuation(m, ident, config, record, events, patch)
            for change in (
                {"failure_categories": ["upstream_transient"]},
                {"failure_categories": ["upstream_transport"]},
                {"clean_exit": False}, {"agent_exit": 1},
                {"workflow_conclusion": "failure"}, {"termination_reason": "provider_transient_exhausted"},
                {"reported_models": ["unknown"]}, {"model_identity_policy": "unknown"},
                {"status": "ungradeable"}, {"grade_sha256": "0"*64},
            ):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    v10._verified_v11_http502_continuation(m, ident, config, {**record, **change}, events, patch)
        for index, change in (
            (0, {"error": "timeout"}),
            (9, {"error": "connection"}),
            (9, {"latency_ms": 1}),
            (9, {"completion_tokens": 1}),
            (9, {"served_model": record["requested_model"]}),
            (9, {"retry_ordinal": 1}),
            (9, {"backoff_ms": 30000}),
            (12, {"backoff_ms": 1}),
            (13, {"logical_request": 14, "retry_ordinal": 0}),
            (13, {"served_model": "wrong"}),
            (14, {"error": "timeout"}),
        ):
            modified = json.loads(json.dumps(llm))
            modified[index].update(change)
            with self.subTest(index=index, change=change), self.assertRaises(RuntimeError):
                v10._verified_v11_interruption_sequence(record, modified, ident, record["requested_model"])
        # A verified timeout remains an operational failure even if it is
        # the last request of a separately verified graded task. An abandoned
        # same-logical relay retry remains a protocol violation.
        simple = json.loads(json.dumps(llm[:12]))
        simple_record = {**record, "provider_statuses": [e["status"] for e in simple],
                         "failure_categories": ["upstream_transport"]}
        v10._verified_v11_interruption_sequence(simple_record, simple, ident, record["requested_model"])
        trailing = simple[:-1]
        v10._verified_v11_interruption_sequence(
            {**simple_record, "provider_statuses": [e["status"] for e in trailing]},
            trailing, ident, record["requested_model"])
        for seq in (llm[:13], llm[:13] + [dict(llm[-1], logical_request=14)]):
            altered = {**record, "provider_statuses": [e["status"] for e in seq],
                       "failure_categories": ["upstream_transport"] if not any(e["status"] == 429 for e in seq) else ["upstream_transient","upstream_transport"]}
            with self.assertRaises(RuntimeError):
                v10._verified_v11_interruption_sequence(altered, seq, ident, record["requested_model"])

    def test_graded_provider_interruption_no_incident_specific_cap(self):
        ident = "1e0111b596593212914b27ec"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        patch = (ROOT / "results/patches" / (ident + ".patch")).read_bytes()
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes().splitlines()]
        llm = [e["data"] for e in events if e["event_type"] == "llm"]
        self.assertEqual(record["provider_statuses"][:10], [None]*10)
        with mock.patch.object(nc, "verify_publication"):
            v10._verified_v11_http502_continuation(m, ident, config, record, events, patch)
        def verify(seq):
            seq = [dict(e, logical_request=i, retry_ordinal=0) for i,e in enumerate(seq,1)]
            statuses = [e["status"] for e in seq]
            categories = ["upstream_transport"] if None in statuses else []
            v10._verified_v11_interruption_sequence(
                {**record, "provider_statuses": statuses, "failure_categories": categories},
                seq, ident, record["requested_model"])
        timeout, success = llm[0], llm[10]
        http502 = dict(timeout, status=502, error="http")
        verify([timeout]*127 + [success])
        verify([timeout, success] + [timeout]*126)
        verify([http502]*7 + [success] + [http502]*9)
        # Both orderings of a recognised interruption and an authenticated
        # success satisfy the scientific predicate within the frozen budget.
        for seq in ([timeout, success], [success, timeout],
                    [http502, success], [success, http502]):
            with self.subTest(two_request_statuses=[e["status"] for e in seq]):
                verify(seq)
        for seq in ([timeout]*10, [http502]*10, [timeout]*128+[success],
                    [timeout, dict(success, served_model="wrong"), timeout]):
            with self.subTest(seq_length=len(seq)), self.assertRaises(RuntimeError):
                verify(seq)

    def test_response_body_transport_interruption(self):
        ident = "94b15fd7200bbf4a033501fe"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        patch = (ROOT / "results/patches" / (ident + ".patch")).read_bytes()
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes().splitlines()]
        llm = [e["data"] for e in events if e["event_type"] == "llm"]
        model = record["requested_model"]
        self.assertEqual((llm[16]["status"], llm[16]["error"]), (200, "timeout"))
        self.assertEqual(record["telemetry_metrics"]["successful_responses"], 18)
        with mock.patch.object(nc, "verify_publication"):
            v10._verified_v11_http502_continuation(m, ident, config, record, events, patch)
            for change in (
                {"failure_categories": ["upstream_transient"]},
                {"grade_sha256": "0"*64}, {"candidate_telemetry_sha256": "0"*64},
                {"termination_reason": "provider_transient_exhausted"}, {"status": "ungradeable"},
            ):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    v10._verified_v11_http502_continuation(
                        m, ident, config, {**record, **change}, events, patch)
        def verify(seq):
            v10._verified_v11_interruption_sequence(
                {**record, "provider_statuses": [e["status"] for e in seq],
                 "failure_categories": (["upstream_transient"] if any(
                     e["status"] in (429,503) for e in seq) else []) + ["upstream_transport"]},
                seq, ident, model)
        failure, success = llm[16], llm[0]
        for error in ("timeout", "transport"):
            for partial in ({}, {"served_model": model, "prompt_tokens": 100}):
                broken = dict(failure, error=error, **partial)
                for seq in ([broken, success], [success, broken]):
                    verify([dict(e, logical_request=i, retry_ordinal=0)
                            for i,e in enumerate(seq,1)])
        # A legitimate paced retry can itself fail while receiving the body.
        verify([success, dict(llm[13], logical_request=2),
                dict(failure, logical_request=2, retry_ordinal=1),
                dict(success, logical_request=3)])
        for change in (
            {"served_model": "wrong"}, {"error": "budget"},
            {"error": "stream_incomplete"}, {"latency_ms": 1},
            {"backoff_ms": 30000}, {"retry_ordinal": 1},
        ):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                verify([success, {**failure, "logical_request": 2, **change}])
        for seq in (
            [dict(failure, logical_request=1), dict(failure, logical_request=2)],
            [success, dict(llm[13], logical_request=2), dict(failure, logical_request=3)],
            [dict(success, logical_request=i) for i in range(1,129)]
                + [dict(failure, logical_request=129)],
        ):
            with self.assertRaises(RuntimeError):
                verify(seq)
        # Legacy recovery must not treat a failed HTTP 200 as a recovery.
        with self.assertRaises(RuntimeError):
            v10._verified_provider_recovery(record, llm, ident)

    def test_interruption_grade_independent_of_execution_outcome(self):
        ident = "853e38100e31c6792fdf8069"
        config = dict(self.pending)[ident]
        record = json.loads((ROOT / "results/attempts" / (ident + ".json")).read_bytes())
        patch = (ROOT / "results/patches" / (ident + ".patch")).read_bytes()
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (ident + ".jsonl")).read_bytes().splitlines()]
        llm = [e["data"] for e in events if e["event_type"] == "llm"]
        self.assertEqual((record["agent_exit"], record["termination_reason"]), (124, "agent_timeout"))
        self.assertEqual(record["grade"]["score_percent"], 100)
        self.assertEqual(record["telemetry_metrics"]["successful_responses"], 8)
        self.assertEqual((llm[11]["logical_request"], llm[11]["retry_ordinal"],
                          llm[11]["status"], llm[11]["error"]), (11, 1, None, "timeout"))

        def verify(rec, ledger):
            v10._verified_v11_http502_continuation(m, ident, config, rec, ledger, patch)

        def rehash(rec, ledger):
            return {**rec, "candidate_telemetry_sha256": sha256(m.telemetry_encode(
                [e for e in ledger if e["event_type"] not in {"code_change", "grader"}])).hexdigest()}

        with mock.patch.object(nc, "verify_publication"):
            verify(record, events)
            for change in (
                {"agent_exit": 0}, {"clean_exit": True}, {"workflow_conclusion": "success"},
                {"termination_reason": "provider_transient_exhausted", "agent_exit": 126},
                {"termination_reason": "request_budget_exhausted", "agent_exit": 125},
                {"termination_reason": "unknown"}, {"grade_sha256": "0"*64},
                {"candidate_telemetry_sha256": "0"*64}, {"status": "ungradeable"},
                {"failure_categories": ["upstream_transport"]},
            ):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    verify({**record, **change}, events)

            # Ordinary nonzero exits, not just timeout 124, can have valid grades.
            altered = json.loads(json.dumps(events))
            agent = [e["data"] for e in altered if e["event_type"] == "agent"]
            agent[1]["exit_code"] = 1
            agent[2]["termination"] = None
            verify(rehash({**record, "agent_exit": 1, "termination_reason": None}, altered), altered)

            # A budget termination requires the full frozen request allowance.
            altered = json.loads(json.dumps(events))
            agent = [e["data"] for e in altered if e["event_type"] == "agent"]
            agent[1]["exit_code"] = 125
            agent[2]["termination"] = "request_budget_exhausted"
            budget = {**record, "agent_exit": 125, "termination_reason": "request_budget_exhausted",
                      "failure_categories": record["failure_categories"] + ["local_budget_exhausted"]}
            with self.assertRaises(RuntimeError):
                verify(rehash(budget, altered), altered)
            source_llm = [e for e in altered if e["event_type"] == "llm"]
            success = next(e for e in source_llm if e["data"]["status"] == 200
                           and e["data"]["error"] is None)
            extra = []
            for logical in range(21,128):
                event = json.loads(json.dumps(success))
                event["data"].update(logical_request=logical, retry_ordinal=0)
                extra.append(event)
            at = max(i for i,e in enumerate(altered) if e["event_type"] == "llm")+1
            altered[at:at] = extra
            budget.update(requests=128, provider_statuses=record["provider_statuses"]+[200]*107)
            verify(rehash(budget, altered), altered)

            # Rehashed but contradictory execution/validation evidence stays HOLD.
            for phase, change in (
                ("setup", {"outcome": "failed"}),
                ("execution", {"exit_code": 0}),
                ("execution", {"interventions": 1}),
                ("termination", {"termination": None}),
                ("termination", {"phase": "completion"}),
                ("public_checks", {"outcome": "ok"}),
            ):
                altered = json.loads(json.dumps(events))
                next(e["data"] for e in altered if e["data"].get("phase") == phase).update(change)
                with self.subTest(phase=phase, change=change), self.assertRaises(RuntimeError):
                    verify(rehash(record, altered), altered)

        def sequence(seq, cats):
            v10._verified_v11_interruption_sequence(
                {**record, "provider_statuses": [e["status"] for e in seq],
                 "failure_categories": cats}, seq, ident, record["requested_model"])
        success = dict(llm[4], logical_request=1)
        throttle = dict(llm[10], logical_request=2)
        timeout = dict(llm[11], logical_request=2)
        cats = ["upstream_transient", "upstream_transport"]
        for ordinal in (1,2):
            prefix = [success, throttle]
            if ordinal == 2:
                prefix.append(dict(throttle, retry_ordinal=1, backoff_ms=60000))
            sequence(prefix+[dict(timeout, retry_ordinal=ordinal)], cats)
            sequence(prefix+[dict(timeout, retry_ordinal=ordinal, status=502, error="http")],
                     ["upstream_transient"])
        for bad in (
            [success, throttle, dict(timeout, logical_request=3, retry_ordinal=0)],
            [success, throttle, dict(timeout, retry_ordinal=2)],
            [success, throttle, dict(throttle, retry_ordinal=1, backoff_ms=60000),
             dict(timeout, retry_ordinal=3)],
            [success, throttle, dict(throttle, retry_ordinal=1, backoff_ms=60000),
             dict(throttle, retry_ordinal=2, backoff_ms=None)],
        ):
            with self.assertRaises(RuntimeError):
                sequence(bad, cats)

    def test_http502_not_relay_retry_or_legacy_admission(self):
        ident, config, record, events, _ = self.http502_evidence()
        llm = [e["data"] for e in events if e["event_type"] == "llm"]
        with self.assertRaises(RuntimeError):
            v10._verified_provider_recovery(record, llm, ident)
        # An ungraded 502 must never enter the graded-only exception.
        record.update(status="ungradeable", reason="no_public_grade")
        self.receipt(ident).write_text(json.dumps(record))
        with self.assertRaisesRegex(RuntimeError, "operational or provenance"):
            v10._verified_scientific_terminal(m, ident, config, runner_ref=reg.TAG)

    def test_misplaced_module_actual_prefix(self):
        self.copy_patch_rejection_prefix(end=112)
        self.copy_nonzero_incident()
        shutil.copyfile(ROOT / ws.INCIDENT, self.root / ws.INCIDENT)
        ident = "132dcc48b20f729cd515c174"
        before = self.receipt(ident).read_bytes()
        config = dict(self.pending)[ident]
        def fixture(m_, task):
            root = ROOT / "tasks/engineering" / task.replace(".", "/")
            return {str(p.relative_to(root)).removeprefix("repo_before/"): p.read_bytes()
                    for folder in ("repo_before/src", "repo_before/tests", "visible_tests")
                    for p in (root / folder).rglob("*.py")}
        with mock.patch.object(collection, "frozen_fixture", side_effect=fixture), \
             mock.patch.object(ws, "verify_frozen_fixture"):
            state = c.plan(m, max_cells=64)
            self.assertEqual((state["cursor"], state["scientific_count"]), (112, 111))
            self.assertEqual(state["selected"], self.pending[112:176])
            self.assertEqual(state["quarantines"], {1: [q.KNOWN_TIMEOUT]})
            record, witness = collection.verify(m, ident, config, json.loads(before))
            self.assertEqual(witness, ("misplaced_module", "src/ledger/activity.py", 0))
            self.assertEqual(record["status"], "ungradeable")
            self.assertNotIn("score_percent", record["grade"])
            self.assertEqual(self.receipt(ident).read_bytes(), before)

    def test_invalid_package_initialiser_alias_receipt(self):
        ident = "af536e71b6d3760ee4cc86bb"
        config = dict(self.pending)[ident]
        path = ROOT / "results/attempts" / (ident + ".json")
        before = path.read_bytes()
        record = json.loads(before)
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            source = ROOT / "results" / folder / (ident + suffix)
            dest = self.root / "results" / folder / (ident + suffix)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        def fixture(m_, task):
            root = ROOT / "tasks/engineering" / task.replace(".", "/")
            return {str(p.relative_to(root)).removeprefix("repo_before/"): p.read_bytes()
                    for folder in ("repo_before/src", "repo_before/tests", "visible_tests")
                    for p in (root / folder).rglob("*.py")}
        with mock.patch.object(collection, "frozen_fixture", side_effect=fixture), \
             mock.patch.object(nc, "verify_publication"):
            verified, witness = collection.verify(m, ident, config, record)
            self.assertEqual(witness, ("invalid_package_initialiser", "src/recovery/__init__.py", 1))
            self.assertEqual(verified["status"], "ungradeable")
            self.assertNotIn("score_percent", verified["grade"])
            for change in (
                {"model_identity_qualification": "provider_response_exact"},
                {"reported_models": ["unknown"]},
                {"reported_models": [record["requested_model"], record["reported_models"][0]]},
                {"reported_models": [record["requested_model"]],
                 "model_identity_qualification": "provider_response_exact"},
                {"model_identity_policy": "unknown"},
            ):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    collection.verify(m, ident, config, {**record, **change})
            self.assertEqual(self.receipt(ident).read_bytes(), before)

    def test_future_proven_artifact_rejection_and_alias(self):
        ident = "4350ffd7cf8b4468126d7b4f"
        config = dict(self.pending)[ident]
        path = ROOT / "results/attempts" / (ident + ".json")
        before = path.read_bytes()
        record = json.loads(before)
        for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                               ("telemetry", ".jsonl")):
            source = ROOT / "results" / folder / (ident + suffix)
            dest = self.root / "results" / folder / (ident + suffix)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        task = config["task"]
        root = ROOT / "tasks/engineering" / task.replace(".", "/")
        instruction = (root / "instruction.md").read_text()
        existing = {str(p.relative_to(root / "repo_before"))
                    for p in (root / "repo_before/src").rglob("*") if p.is_file()}
        raw = (self.root / "results/patches" / (ident + ".patch")).read_bytes()
        with mock.patch.object(pr, "frozen_contract", return_value=(instruction, existing)), \
             mock.patch.object(nc, "verify_publication"):
            verified, kind = q.disposition(m, ident, config, 197, {}, 16)
            self.assertEqual(kind, "scientific_patch_rejection")
            self.assertEqual(verified["status"], "ungradeable")
            self.assertNotIn("score_percent", verified["grade"])
            for change in (
                {"model_identity_qualification": "provider_response_exact"},
                {"reported_models": ["unknown"]},
                {"reported_models": [record["requested_model"], record["reported_models"][0]]},
                {"reported_models": [record["requested_model"]],
                 "model_identity_qualification": "provider_response_exact"},
                {"model_identity_policy": "unknown"},
                {"reason": "invalid_patch_paths"},
                {"status": "graded"},
            ):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    pr.verify(m, ident, config, {**record, **change})
            for field in ("model_identity_policy", "model_identity_qualification", "reported_models"):
                missing = dict(record)
                del missing[field]
                with self.subTest(missing=field), self.assertRaises(RuntimeError):
                    pr.verify(m, ident, config, missing)
            self.assertEqual(self.receipt(ident).read_bytes(), before)
        self.assertTrue(pr.artifact_witness(raw, task, instruction, existing))
        # A second configuration with a different prose filename and only
        # the unwanted transcript also has independent contract evidence.
        section = raw[:raw.index(b"diff --git ", 1)]
        alternate = section.replace(
            b"Running \x60python scripts/reproduce_ci.py\x60 would print", b"Copied reproduction output")
        self.assertEqual(pr.prevalidation_reason(alternate), "invalid_patch_paths")
        self.assertTrue(pr.artifact_witness(alternate, task, instruction, existing))
        name = "src/ci_probe/Copied reproduction output"
        for candidate, contract, paths in (
            (alternate, "", existing),
            (alternate, instruction, set()),
            (alternate.replace(b"Copied reproduction output", b"Copied output "), instruction, existing),
            (alternate.replace(b"Copied reproduction output", b" Copied output"), instruction, existing),
            (alternate, instruction, existing | {name}),
            (alternate, instruction, existing | {name + "/child.py"}),
            (alternate + alternate, instruction, existing),
            (alternate.replace(b"9273c47", b"abcdef0"), instruction, existing),
            (alternate.replace(b"+1,3", b"+1,2"), instruction, existing),
            (alternate.replace(b"Copied reproduction output", b"../Copied output"), instruction, existing),
            (alternate.replace(b"Copied reproduction output", b"Copied output.sh"), instruction, existing),
            (alternate.replace(b"Copied reproduction output", b"Copied output/run.sh"), instruction, existing),
            (raw.replace(b"FAIL: CI selected", b"PASS: CI selected"), instruction, existing),
            (raw[raw.index(b"diff --git ", 1):], instruction, existing),
        ):
            with self.subTest(candidate=candidate):
                self.assertFalse(pr.artifact_witness(candidate, task, contract, paths))

    def test_read_only_poll_retry_is_bounded(self):
        with mock.patch.object(m, "gh", side_effect=[RuntimeError("read"), {"status": "completed"}]) as gh, \
             mock.patch.object(m.time, "sleep") as sleep:
            self.assertEqual(m.wait(c.REPOSITORY, 42), {"status": "completed"})
            self.assertEqual(gh.call_count, 2)
            sleep.assert_called_once_with(2)
        with mock.patch.object(m, "gh", side_effect=RuntimeError("read")) as gh, \
             mock.patch.object(m.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "4 bounded attempts"):
                m.wait(c.REPOSITORY, 42)
            self.assertEqual(gh.call_count, 4)
        with mock.patch.object(m, "gh") as gh:
            with self.assertRaises(ValueError):
                m.read_gh("workflow", "run", "candidate")
            gh.assert_not_called()
        with mock.patch.object(m, "download", side_effect=[None, {"run.json": b"{}"}]) as download, \
             mock.patch.object(m.time, "sleep"):
            self.assertEqual(m.required_download(c.REPOSITORY, 42, "candidate", "run.json"), {"run.json": b"{}"})
            self.assertEqual(download.call_count, 2)
        with mock.patch.object(m, "download", return_value=None) as download, \
             mock.patch.object(m.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "retain running receipt"):
                m.required_download(c.REPOSITORY, 42, "grade", "grade.json")
            self.assertEqual(download.call_count, 4)

    def test_running_recovery_pinned_history_and_no_dispatch(self):
        ident, config = self.pending[0]
        path = self.receipt(ident)
        intent = {"attempt_id": ident, **config, "status": "dispatch_intent", "dispatch_baseline": 999999999998}
        running = {**intent, "status": "running", "run_id": 999999999999}
        self.history_git("init", "-q")
        for record in (intent, running):
            path.write_text(json.dumps(record))
            self.history_git("add", str(path.relative_to(self.root)))
            self.history_git("commit", "-qm", record["status"])
        def real_git(m_, *args):
            return self.history_git(*args).decode()
        with mock.patch.object(c, "git", side_effect=lambda m_, *args:
                "" if args[0] in ("diff", "status") else real_git(m_, *args)):
            state = c.plan(m, max_cells=64)
            self.assertEqual(state["cursor"], 0)
            self.assertEqual(state["recovery"], running)
            self.assertEqual(len(state["used_runs"]), 152)
            self.assertEqual(state["selected"][0], (ident, config))
            for change in ({"run_id": 12}, {"status": "dispatch_intent"}, {"score": 100}):
                with self.subTest(change=change), self.assertRaises(RuntimeError):
                    c.verify_running(m, ident, config, {**running, **change})
            orphan = self.root / "results/patches" / (ident + ".patch")
            orphan.write_bytes(b"x")
            with self.assertRaisesRegex(RuntimeError, "partially published"):
                c.plan(m)
            orphan.unlink()
            # The same run ID goes directly to the existing evaluator.
            # Stop after recovery to prove no second dispatch is attempted.
            env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
                   "V11_REVIEWED_AUTHORISED": "true"}
            metadata = {"id": running["run_id"], "run_attempt": 1, "head_sha": reg.RUNNER,
                        "event": "workflow_dispatch", "path": ".github/workflows/" + m.WORKFLOW,
                        "head_repository": {"full_name": c.REPOSITORY}}
            with mock.patch.object(m, "REF", reg.TAG), mock.patch.object(m, "repo", return_value=c.REPOSITORY), \
                 mock.patch.object(m, "revision", return_value=reg.RUNNER), \
                 mock.patch.object(m, "read_gh", return_value=metadata), \
                 mock.patch.object(m, "evaluate", side_effect=RuntimeError("stop after recovery")) as evaluate, \
                 mock.patch.dict("os.environ", env, clear=True):
                with self.assertRaisesRegex(RuntimeError, "stop after recovery"):
                    c.execute(m, self.args(max_cells=64, dry_run=False, publish=True), argparse.ArgumentParser())
                evaluate.assert_called_once_with(c.REPOSITORY, ident, running, reg.RUNNER, path, True)
            # Actual collector with a known run ID must not invoke a dispatch.
            with mock.patch.object(m, "wait", side_effect=RuntimeError("poll")), \
                 mock.patch.object(m, "gh") as gh:
                with self.assertRaisesRegex(RuntimeError, "poll"):
                    m.evaluate(c.REPOSITORY, ident, running, reg.RUNNER, path, True)
                gh.assert_not_called()
            self.assertEqual(json.loads(path.read_text()), running)
            path.write_text(json.dumps(running) + " ")
            with self.assertRaisesRegex(RuntimeError, "receipt changed"):
                c.plan(m)

    def test_window_dry_run_has_no_dispatch(self):
        with (mock.patch.object(m, "REF", reg.TAG),
              mock.patch.object(m, "evaluate") as run,
              mock.patch.object(m, "repo") as repo,
              redirect_stdout(io.StringIO()) as out):
            c.execute(m, self.args(max_cells=64), argparse.ArgumentParser())
            self.assertIn(self.pending[63][0], out.getvalue())
            self.assertNotIn(self.pending[64][0], out.getvalue())
            run.assert_not_called()
            repo.assert_not_called()

    def exercise_window(self, start=40, corrupt_checkpoint=None, stop_after=None,
                        second_quarantine=False):
        # Mock dispatch and durable census only: exercise the actual serial
        # window loop, fixed chunk boundaries, elapsed-time and stop gates.
        cursor = start
        run_ids = set(range(1, reg.ATTEMPTED + start + 1))
        dispatched = []
        replans = []
        quarantines = {}
        def plan(m_, *, max_cells=16):
            replans.append(cursor)
            end = min(((cursor // 16) + 1) * 16 if max_cells == 16
                      else cursor + 64, len(self.pending))
            return {"cursor": cursor + (1 if cursor == corrupt_checkpoint else 0),
                    "selected": self.pending[cursor:end], "used_runs": set(run_ids),
                    "quarantines": {k: list(v) for k, v in quarantines.items()},
                    "no_changes": [], "patch_rejections": [],
                    "scientific_count": cursor - sum(map(len, quarantines.values()))}
        def evaluate(repository, ident, record, runner, path, publish):
            nonlocal cursor
            self.assertEqual(ident, self.pending[cursor][0])
            self.assertTrue(publish)
            self.assertEqual(runner, reg.RUNNER)
            dispatched.append(ident)
            cursor += 1
            run_ids.add(reg.ATTEMPTED + cursor)
        def disposition(m_, ident, config, index, buckets, chunk_size):
            self.assertEqual(chunk_size, 16)
            self.assertEqual(index, cursor - 1)
            if second_quarantine and index in (start, start + 1):
                bucket = buckets.setdefault(index // chunk_size, [])
                if bucket:
                    raise RuntimeError("HOLD: second operational failure")
                bucket.append(ident)
                quarantines[index // chunk_size] = list(bucket)
            return {"run_id": reg.ATTEMPTED + cursor, "status": "graded"}, "scientific_terminal"
        env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
               "V11_REVIEWED_AUTHORISED": "true"}
        def clock():
            return c.START_LIMIT_SECONDS if stop_after is not None and len(dispatched) >= stop_after else 0
        with (mock.patch.object(c, "plan", side_effect=plan),
              mock.patch.object(q, "disposition", side_effect=disposition),
              mock.patch.object(m, "REF", reg.TAG),
              mock.patch.object(m, "repo", return_value=c.REPOSITORY),
              mock.patch.object(m, "revision", return_value=reg.RUNNER),
              mock.patch.object(m, "evaluate", side_effect=evaluate),
              mock.patch.object(c.time, "monotonic", side_effect=clock),
              mock.patch.dict("os.environ", env, clear=True),
              redirect_stdout(io.StringIO())):
            if corrupt_checkpoint is not None or second_quarantine:
                with self.assertRaisesRegex(RuntimeError, "checkpoint reconciliation mismatch|second operational failure"):
                    c.execute(m, self.args(max_cells=64, dry_run=False, publish=True),
                              argparse.ArgumentParser())
            else:
                c.execute(m, self.args(max_cells=64, dry_run=False, publish=True),
                          argparse.ArgumentParser())
        return dispatched, replans

    def test_window_serial_64_and_global_checkpoints(self):
        attempted, replans = self.exercise_window()
        self.assertEqual(attempted, [ident for ident, _ in self.pending[40:104]])
        self.assertEqual(replans, [40, 48, 64, 80, 96, 104])

    def test_window_checkpoint_mismatch_stops(self):
        attempted, replans = self.exercise_window(corrupt_checkpoint=48)
        self.assertEqual(len(attempted), 8)
        self.assertEqual(replans, [40, 48])

    def test_window_time_limit_is_not_reset(self):
        attempted, replans = self.exercise_window(stop_after=10)
        self.assertEqual(len(attempted), 10)
        self.assertEqual(replans, [40, 48, 50])

    def test_window_second_quarantine_stops(self):
        attempted, replans = self.exercise_window(second_quarantine=True)
        self.assertEqual(len(attempted), 2)
        self.assertEqual(replans, [40])

    def test_window_final_partial_at_queue_end(self):
        attempted, replans = self.exercise_window(start=280)
        self.assertEqual(attempted, [ident for ident, _ in self.pending[280:288]])
        self.assertEqual(replans, [280, 288])

    def test_wrong_runner_ref_fails_closed(self):
        with mock.patch.object(m, "REF", "standalone-public-v10"):
            with self.assertRaises(SystemExit):
                c.execute(m, self.args(), argparse.ArgumentParser())
