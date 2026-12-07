"""Offline v12 continuation checks using isolated synthetic copies of real receipts."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v11_registration as v11
from scripts.matrix110 import v11_continuation as shared
from scripts.matrix110 import v11_quarantine as quarantine
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts.matrix110 import v12_registration as reg
from scripts.matrix110 import v12_continuation as c

ROOT = Path(__file__).resolve().parents[1]


class V12ContinuationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.object(v11.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            cls.previous = v11.frozen_queue()
        with mock.patch.object(v11, "frozen_queue", return_value=cls.previous):
            cls.pending = c.registered_queue(m)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / "results/attempts", self.root / "results/attempts")
        for path in (self.root / "results/attempts").glob("*.json"):
            if json.loads(path.read_text()).get("configuration") == reg.CONFIGURATION:
                path.unlink()
        for folder in ("patches", "telemetry"):
            (self.root / "results" / folder).mkdir()
        path = self.root / c.QUALIFICATION_PATH
        path.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / c.QUALIFICATION_PATH, path)
        self.git("init", "-q")
        self.git("commit", "-qm", "baseline", "--allow-empty")
        self.real_git = shared.git
        for patch in (mock.patch.object(m, "ROOT", self.root),
                      mock.patch.object(v11, "frozen_queue", return_value=self.previous),
                      mock.patch.object(reg, "preflight", return_value=[]),
                      mock.patch.object(shared, "git", side_effect=self.fake_git)):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Offline test", "-c", "user.email=offline@example.invalid", *args],
            cwd=self.root, stderr=subprocess.STDOUT)

    def fake_git(self, module, *args):
        if args[0] in ("merge-base", "status"):
            return ""
        if args[0] == "diff":
            return "\n".join("A\t" + str(p.relative_to(self.root))
                for ident, _ in self.pending
                for folder, suffix in (("attempts", ".json"), ("patches", ".patch"), ("telemetry", ".jsonl"))
                if (p := self.root / "results" / folder / (ident+suffix)).exists())
        return self.real_git(module, *args)

    def receipt(self, ident):
        return self.root / "results/attempts" / (ident + ".json")

    def publish(self, ident, config, record, *, terminal=True):
        path = self.receipt(ident)
        intent = {**config, "attempt_id": ident, "status": "dispatch_intent",
                  "dispatch_baseline": record["dispatch_baseline"]}
        running = {**intent, "status": "running", "run_id": record["run_id"]}
        for snapshot in ([intent, running, record] if terminal else [intent, running]):
            path.write_text(json.dumps(snapshot))
            self.git("add", "--", str(path.relative_to(self.root)))
            self.git("commit", "-qm", "results: record " + ident)
        return running

    def copied_evidence(self, source, index, *, timeout_ms=90042):
        ident, config = self.pending[index]
        record = json.loads((ROOT / "results/attempts" / (source+".json")).read_bytes())
        record.update(config, attempt_id=ident, run_id=999999999900+index,
                      dispatch_baseline=999999999899+index)
        events = [json.loads(line) for line in
                  (ROOT / "results/telemetry" / (source+".jsonl")).read_bytes().splitlines()]
        for event in events:
            data = event["data"]
            if event["event_type"] == "llm":
                data.update(run_id=str(record["run_id"]), source_revision=reg.RUNNER)
                if data["error"] == "timeout":
                    data["latency_ms"] = timeout_ms
                    event["duration_ms"] = timeout_ms
            if event["event_type"] == "grader" and "revision" in data:
                data["revision"] = reg.RUNNER
        if record.get("grade"):
            # Same grade contract, task adapted only in synthetic fixtures.
            record["grade"]["task"] = config["task"]
            record["grade_sha256"] = sha256((json.dumps(record["grade"], indent=2, sort_keys=True)+"\n").encode()).hexdigest()
            for event in events:
                if event["event_type"] == "grader" and "receipt_sha256" in event["data"]:
                    event["data"]["receipt_sha256"] = record["grade_sha256"]
        raw = m.telemetry_encode(events)
        record.update(telemetry_sha256=sha256(raw).hexdigest(),
                      candidate_telemetry_sha256=sha256(m.telemetry_encode(
                          [e for e in events if e["event_type"] not in {"grader", "code_change"}])).hexdigest())
        (self.root / "results/telemetry" / (ident+".jsonl")).write_bytes(raw)
        source_patch = ROOT / "results/patches" / (source+".patch")
        if source_patch.exists():
            shutil.copyfile(source_patch, self.root / "results/patches" / (ident+".patch"))
        self.publish(ident, config, record)
        return ident, config, record

    def test_actual_qualification_and_frozen_queue(self):
        state = c.plan(m, max_cells=64)
        self.assertEqual((state["cursor"], len(state["used_runs"]), len(state["selected"])), (0,365,64))
        self.assertEqual(state["selected"], self.pending[:64])
        self.assertEqual(len(self.pending),75)
        self.assertTrue(all(cfg["runner_revision"] == reg.RUNNER and cfg["model"] == "minimax"
                            and cfg["configuration"] == reg.CONFIGURATION for _,cfg in self.pending))
        self.assertFalse({ident for ident,_ in self.previous} & {ident for ident,_ in self.pending})
        path = self.root / c.QUALIFICATION_PATH
        path.write_bytes(path.read_bytes()+b" ")
        with self.assertRaisesRegex(RuntimeError,"bundle digest"):
            c.plan(m)

    def test_history_changes_and_ambiguous_intents_fail_closed(self):
        for line in ("M\tresults/attempts/old.json", "A\tresults/telemetry/unregistered.jsonl"):
            with mock.patch.object(shared,"git",side_effect=["",line]):
                with self.assertRaisesRegex(RuntimeError,"historical or unregistered"):
                    c.plan(m)
        ident,config = self.pending[0]
        self.receipt(ident).write_text(json.dumps({**config,"attempt_id":ident,"status":"dispatch_intent"}))
        with self.assertRaises(RuntimeError):
            c.plan(m)
        self.receipt(ident).unlink()
        (self.root/"results/patches"/(ident+".patch")).write_bytes(b"orphan")
        with self.assertRaisesRegex(RuntimeError,"orphan"):
            c.plan(m)

    def test_graded_interruptions_keep_grade_and_90s_contract(self):
        ident,config,record = self.copied_evidence("853e38100e31c6792fdf8069",0)
        before = self.receipt(ident).read_bytes()
        result,kind = c.disposition(m,ident,config,0,{},16)
        self.assertEqual((kind,result["grade"]["score_percent"],result["agent_exit"]),
                         ("scientific_terminal",100.0,124))
        state = c.plan(m,max_cells=64)
        self.assertEqual((state["cursor"],len(state["used_runs"])),(1,366))
        self.assertEqual(state["selected"],self.pending[1:65])
        self.assertEqual(self.receipt(ident).read_bytes(),before)
        events = [json.loads(line)["data"] for line in
                  (self.root/"results/telemetry"/(ident+".jsonl")).read_bytes().splitlines()
                  if json.loads(line)["event_type"] == "llm"]
        bad = [dict(e,latency_ms=35042) if e["error"]=="timeout" else e for e in events]
        with self.assertRaises(RuntimeError):
            v10._verified_v11_interruption_sequence(record,bad,ident,record["requested_model"])
        # Identical v11 metadata still uses its original 35s contract.
        v10._verified_v11_interruption_sequence(
            {**record,"runner_revision":v11.RUNNER,"configuration":v11.CONFIGURATION},
            bad,ident,record["requested_model"])

    def test_second_quarantine_stops_and_persists(self):
        first,_,_ = self.copied_evidence("62cd6be132ba34a068488976",0)
        state = c.plan(m)
        self.assertEqual(state["quarantines"],{0:[first]})
        self.assertEqual((state["cursor"],state["scientific_count"]),(1,0))
        second,_,_ = self.copied_evidence("62cd6be132ba34a068488976",1)
        before = self.receipt(second).read_bytes()
        for _ in range(2):
            with self.assertRaisesRegex(RuntimeError,"second operational failure"):
                c.plan(m)
        self.assertEqual(self.receipt(second).read_bytes(),before)

    def test_original_running_receipt_is_recovered_without_new_dispatch(self):
        ident,config = self.pending[0]
        running = self.publish(ident,config,{"dispatch_baseline":999999999800,
            "run_id":999999999801},terminal=False)
        state = c.plan(m)
        self.assertEqual((state["cursor"],state["recovery"]),(0,running))
        self.assertEqual(len(state["used_runs"]),365)
        self.assertEqual(state["selected"][0],(ident,config))

    def test_authority_and_dry_run(self):
        args = dict(v12_reviewed_batch=True,v11_reviewed_batch=False,
            configuration=reg.CONFIGURATION,repeats=1,max_cells=64,auto_continue=False,
            exclude_v7_completed=False,exclude_prior_105_completed=False,
            v10_continuation_approved=False,v10_third_eight_approved=False,
            v10_fourth_eight_approved=False,v10_reviewed_batch=False,v10_standing_batch=False,
            v10_recovery_seven=False,v10_batch_chunk=0,agents=",".join(m.AGENTS),
            models="minimax",tasks=",".join(m.TASKS),dry_run=True,publish=False)
        with (mock.patch.object(m,"REF",reg.TAG),mock.patch.object(m,"evaluate") as evaluate,
              mock.patch.object(m,"gh") as gh,mock.patch.dict("os.environ",{},clear=True),
              redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO())):
            c.execute(m,SimpleNamespace(**args),argparse.ArgumentParser())
            for change in ({"v12_reviewed_batch":False},{"v11_reviewed_batch":True},
                           {"models":"ultra"},{"auto_continue":True},{"max_cells":32},
                           {"configuration":v11.CONFIGURATION},{"dry_run":False,"publish":True}):
                with self.assertRaises(SystemExit):
                    c.execute(m,SimpleNamespace(**{**args,**change}),argparse.ArgumentParser())
            evaluate.assert_not_called()
            gh.assert_not_called()
