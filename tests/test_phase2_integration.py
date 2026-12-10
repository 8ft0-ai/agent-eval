"""Offline Phase 2 controller, source-only and synthetic receipt regression."""
import copy
import json
from pathlib import Path
import subprocess
import runpy
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.matrix110 import standalone as master
from scripts.phase2 import integration as p, materialise, scoring
from attempt_telemetry import event, encode, llm_to_event, hash_bytes

STAMP = "2026-12-10T00:00:00.000Z"
RUNNER = "1"*40
HOLDOUT = "2"*64
GRADER = "3"*40
COUNTS = {k:2 for k in scoring.GROUPS}

def synthetic(work, cell, runner, ident, *, missing_usage=False, wrong_model=False):
    source = next(x for x in work.glob("*.py") if p.source_name(x.name))
    source.write_text(source.read_text()+"\n# synthetic change\n")
    model = p.ROUTES[cell["model"]]
    served = "nvidia/unexpected" if wrong_model else model
    llm = {"schema_version":"llm_request_v1","run_id":ident,
           "source_revision":runner,"provider":"NVIDIA","requested_model":model,
           "served_model":served,"logical_request":1,"sequence":1,"retry_ordinal":0,
           "started_at":STAMP,"latency_ms":250,"status":200,"error":None,"backoff_ms":None,
           "prompt_tokens":None if missing_usage else 100,
           "completion_tokens":None if missing_usage else 25,
           "total_tokens":None if missing_usage else 125,"cached_tokens":None,
           "reasoning_tokens":None,"finish_reason":"stop","tool_calls":None}
    events = [event("agent","runner_clock",STAMP,1000,{"phase":"execution","outcome":"ok",
                                                       "exit_code":0}),
              llm_to_event(llm),
              event("agent","runner_clock",STAMP,0,{"phase":"completion","outcome":"ok"})]
    raw = encode(events)
    receipt = {"scope":"offline_synthetic_v1","agent":cell["agent"],"task":cell["task"],
               "model_profile":cell["model"],"source_revision":runner,"provider":"NVIDIA",
               "requested_model":model,"reported_models":[served],
               "model_identity_policy":"provider_route_alias_v1","version":p.VERSIONS[cell["agent"]],
               "attempt_id":ident,"run_id":ident,"upstream_requests":1,"provider_statuses":[200],
               "telemetry_schema_version":"agent_eval_v2","telemetry_sha256":hash_bytes(raw),
               "telemetry_event_count":len(events),"clean_exit":True,"agent_exit":0,
               "agent_duration_seconds":1.0}
    # Exercise the existing runner's prospective Phase 2 collection helper.
    runner_module = runpy.run_path(str(ROOT/"scripts/hosted-screen.py"))
    patch = runner_module["phase2_candidate_patch"](cell["task"], work)
    receipt["patch_sha256"] = p.digest(patch)
    return receipt,raw,patch

def full(binding, source):
    assert source.name == "external-source"
    return {"protocol":scoring.PROTOCOL,"binding":binding,"status":"graded","failure":None,
            "groups":{k:{"passed":n,"failed":0} for k,n in COUNTS.items()}}

class OfflineIntegration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.cell=p.plan()[0]
    def tearDown(self):
        self.temp.cleanup()
    def run_cell(self, executor=synthetic, grader=full):
        return master.phase2_offline_cell(self.cell,runner_revision=RUNNER,
                    holdout_sha256=HOLDOUT,grader_revision=GRADER,expected_counts=COUNTS,
                    executor=executor,grader=grader,ledger=self.root/"receipts")
    def test_plan_and_master_gate(self):
        cells=p.plan()
        self.assertEqual(len(cells),96)
        self.assertEqual(len({(c["agent"],c["model"],c["task"]) for c in cells}),96)
        cmd=[sys.executable,str(ROOT/"scripts/matrix110/standalone.py"),
             "--configuration",p.CONFIG,"--max-cells","12"]
        r=subprocess.run(cmd+["--dry-run"],capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(len(r.stdout.splitlines()),12)
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
        self.assertNotEqual(r.returncode,0)
        self.assertIn("HOLD",r.stderr)
    def test_source_roundtrip_and_empty(self):
        w=materialise.materialise(self.cell["task"],self.root/"candidate")
        self.assertEqual(p.collect_patch(self.cell["task"],w),b"")
        a=next(x for x in w.glob("*.py") if p.source_name(x.name))
        a.write_text(a.read_text()+"\n# change\n")
        (w/"helper.py").write_text("def f(): return 1\n")
        raw=p.collect_patch(self.cell["task"],w)
        target=p.apply_patch(self.cell["task"],raw,self.root/"external")
        self.assertEqual(p.inventory(self.cell["task"],w),p.inventory(self.cell["task"],target))
    def test_protected_file_rejected(self):
        w=materialise.materialise(self.cell["task"],self.root/"candidate")
        (w/"test_smoke.py").write_text("# changed")
        with self.assertRaises(ValueError):
            p.collect_patch(self.cell["task"],w)
    def test_non_source_file_rejected(self):
        w=materialise.materialise(self.cell["task"],self.root/"candidate")
        (w/"notes.txt").write_text("synthetic")
        with self.assertRaises(ValueError):
            p.collect_patch(self.cell["task"],w)
    def test_link_rejected(self):
        w=materialise.materialise(self.cell["task"],self.root/"candidate")
        (w/"link.py").symlink_to(w/"test_smoke.py")
        with self.assertRaises(ValueError):
            p.collect_patch(self.cell["task"],w)
    def test_external_grade_and_resume(self):
        record=self.run_cell()
        self.assertEqual(record["status"],"graded")
        self.assertEqual(record["grade"]["score"],100)
        self.assertTrue(record["combined_success"])
        self.assertEqual(record["telemetry_metrics"]["reported_total_tokens"],125)
        def forbidden(*args):self.fail("terminal cell redispatched")
        self.assertEqual(self.run_cell(forbidden,forbidden),record)
        self.assertEqual(len(list((self.root/"receipts").glob("*.json"))),1)
    def test_durable_evidence_and_tamper(self):
        r=self.run_cell()
        paths=p.evidence_paths(self.root/"receipts",r["attempt_id"])
        for key,path in paths.items():
            self.assertEqual(p.digest(path.read_bytes()),r[key])
        paths["patch_sha256"].write_bytes(b"tampered")
        with self.assertRaisesRegex(RuntimeError,"conflicting evidence"):
            self.run_cell()
    def test_interrupted_grader_retains_inputs_without_redispatch(self):
        def stopped(*args):raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.run_cell(grader=stopped)
        ledger=self.root/"receipts"
        r=json.loads(next(ledger.glob("*.json")).read_text())
        paths=p.evidence_paths(ledger,r["attempt_id"])
        self.assertTrue(all(paths[k].is_file() for k in paths if k!="observation_sha256"))
        with self.assertRaisesRegex(RuntimeError,"unresolved"):
            self.run_cell()
    def test_terminal_reconciliation_without_execution(self):
        from unittest.mock import patch
        original=p.persist
        def interrupted(path,raw,**kw):
            if kw.get("replace"):raise KeyboardInterrupt
            return original(path,raw,**kw)
        with patch.object(p,"persist",interrupted):
            with self.assertRaises(KeyboardInterrupt):self.run_cell()
        def forbidden(*args):self.fail("attempt was repeated")
        r=self.run_cell(forbidden,forbidden)
        self.assertEqual(r["status"],"graded")
        self.assertEqual(r["grade"]["score"],100)
        self.assertEqual(self.run_cell(forbidden,forbidden),r)
    def test_empty_patch_evidence(self):
        def empty(work,cell,runner,ident):
            r,raw,_=synthetic(work,cell,runner,ident)
            source=next(x for x in work.glob("*.py") if p.source_name(x.name))
            source.write_text(source.read_text().removesuffix("\n# synthetic change\n"))
            patch=p.collect_patch(cell["task"],work)
            self.assertEqual(patch,b"")
            r["patch_sha256"]=p.digest(patch)
            return r,raw,patch
        r=self.run_cell(executor=empty)
        self.assertEqual(r["status"],"graded")
        self.assertEqual(p.evidence_paths(self.root/"receipts",r["attempt_id"])["patch_sha256"].read_bytes(),b"")
    def test_receipt_identity_and_usage(self):
        for option,expected in (({"missing_usage":True},"telemetry_invalid"),
                                ({"wrong_model":True},"model_identity_unverified")):
            with self.subTest(option=option):
                self.cell=p.plan()[0 if option.get("missing_usage") else 1]
                def executor(*a):return synthetic(*a,**option)
                def forbidden(*a):self.fail("invalid candidate reached grader")
                self.assertEqual(self.run_cell(executor,forbidden)["status"],expected)
    def test_timeout_and_no_retry(self):
        def timed(*args):raise TimeoutError
        r=self.run_cell(timed)
        self.assertEqual((r["status"],r["reason"]),("execution_failed","synthetic_timeout"))
        self.assertEqual(self.run_cell(),r)
    def test_ambiguous_intent_never_redispatches(self):
        def stopped(*args):raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):self.run_cell(stopped)
        with self.assertRaisesRegex(RuntimeError,"unresolved"):self.run_cell()
    def test_untrusted_grade_mismatch(self):
        def wrong(binding,source):
            x=full(binding,source);x["binding"]=dict(binding,patch_sha256="0"*64)
            return x
        self.assertEqual(self.run_cell(grader=wrong)["reason"],"grader_failure")
    def test_independent_evidence_hold(self):
        def pending(binding,source):
            return {"protocol":scoring.PROTOCOL,"binding":binding,"status":"ungradeable",
                    "failure":"isolation_unverified","groups":None}
        r=self.run_cell(grader=pending)
        self.assertEqual(r["status"],"ungradeable")
        self.assertIsNone(r["grade"]["score"])
        self.assertFalse(r["combined_success"])
