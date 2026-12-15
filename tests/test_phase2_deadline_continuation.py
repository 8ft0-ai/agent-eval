"""Offline regression for verified deadline-related accounting missingness."""
import copy
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.phase2 import artifacts as a, integration as p, release as r, materialise
from scripts.matrix110 import standalone as master
from attempt_telemetry import event, encode, llm_to_event

ROOT=Path(__file__).resolve().parents[1]
fixtures=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))
frozen=runpy.run_path(str(ROOT/'tests/test_phase2_controller.py'))['frozen']
START='2026-12-10T00:00:00.000Z'
STOP='2026-12-10T00:15:00.000Z'

class DeadlineContinuation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.cfg,_=frozen()
        self.cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,'first_ordinal':17,'max_ordinal':24})
        self.grader=r.SealedEvaluator(self.forbidden,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
        self.cfg['grader_release_sha256']=p.digest(p.canonical(self.grader.manifest()))
    def forbidden(self,*_):
        self.fail('failed candidate must never reach grader')
    def failed(self, name, *, start=17, final=None, first=None, receipt_delta=None):
        cfg=copy.deepcopy(self.cfg);cfg['execution_continuation']['first_ordinal']=start
        sha=p.digest(p.canonical(cfg));cell=r.cell_at(start);identity=a.context(cfg,cell,sha)
        ledger=self.root/name
        with patch.object(a,'verify_execution_continuation'):
            self.assertTrue(a.reserve(cfg,cell,ledger,approved_digest=sha,baseline=100)[0])
        run={'id':101,'event':'workflow_dispatch','head_sha':cfg['runner_revision'],'workflow':a.WORKFLOW,'attempt':1,'repository':cfg['repository']}
        a.bind_run(cfg,cell,ledger,run,approved_digest=sha)
        a.record_terminal(cfg,cell,ledger,{'id':101,'status':'completed','head_sha':cfg['runner_revision'],'event':'workflow_dispatch','conclusion':'failure'},approved_digest=sha)
        work=materialise.materialise(cell['task'],self.root/(name+'-source'))
        receipt,_,source=fixtures['synthetic'](work,cell,cfg['runner_revision'],'101')
        route=cfg['route_identity_receipts'][cell['model']]
        common={'schema_version':'llm_request_v1','run_id':'101','source_revision':cfg['runner_revision'],'provider':'NVIDIA',
            'requested_model':route['requested_model'],'served_model':route['served_model'],'retry_ordinal':0,
            'status':200,'backoff_ms':None,'cached_tokens':None,'reasoning_tokens':None,'tool_calls':None}
        one=dict(common,logical_request=1,sequence=1,started_at='2026-12-10T00:00:01.000Z',latency_ms=1000,
            error=None,prompt_tokens=100,completion_tokens=25,total_tokens=125,finish_reason='tool_calls')
        two=dict(common,logical_request=2,sequence=2,started_at='2026-12-10T00:14:30.000Z',latency_ms=38000,
            error='transport',prompt_tokens=None,completion_tokens=None,total_tokens=None,finish_reason=None)
        one.update(first or {});two.update(final or {})
        events=[event('agent','runner_clock',START,900000,{'phase':'execution','outcome':'failed','exit_code':124}),
            llm_to_event(one),llm_to_event(two),event('agent','runner_clock',STOP,0,{'phase':'termination','outcome':'failed','termination':'agent_timeout'})]
        raw=encode(events)
        receipt.update(environment_sha256=cfg['harness_environment_receipts'][cell['agent']]['environment_sha256'],
            reported_models=[route['served_model']],provider_statuses=[200,200],upstream_requests=2,
            telemetry_event_count=len(events),clean_exit=False,agent_exit=124,agent_duration_seconds=900.0,
            termination_reason='agent_timeout',phase2_budget_reason='usage_incomplete',request_limit=128,
            transient_retries=0,local_budget_rejections=0,transport_failure_types=['OSError'],
            phase2_terminal_finish_reason=None,usage_by_request=[{'prompt_tokens':100,'completion_tokens':25,'total_tokens':125}])
        receipt.update(receipt_delta or {})
        artifact=a.candidate_artifact(receipt,raw,source,identity,'101')
        result=a.grade_cell(master,cfg,cell,ledger,fixtures['COUNTS'],self.grader,artifact=artifact,approved_digest=sha)
        return cfg,sha,ledger,identity,result
    def test_verified_timeout_continues_without_grade_or_rewrite(self):
        cfg,sha,ledger,identity,result=self.failed('positive')
        self.assertEqual((result['status'],result['reason']),('telemetry_invalid','usage_incomplete'))
        self.assertIsNone(result['telemetry_metrics']['reported_total_tokens'])
        before=a.path_for(ledger,identity).read_bytes()
        self.assertTrue(a.execution_continuation_allowed(cfg,ledger,result))
        with patch.object(a,'verify_execution_continuation'):
            self.assertFalse(a.reserve(cfg,r.cell_at(17),ledger,approved_digest=sha,baseline=101)[0])
            self.assertTrue(a.reserve(cfg,r.cell_at(18),ledger,approved_digest=sha,baseline=101)[0])
        self.assertEqual(a.path_for(ledger,identity).read_bytes(),before)
    def test_old_release_still_holds(self):
        cfg,_,ledger,_,result=self.failed('old',start=15)
        self.assertFalse(a.execution_continuation_allowed(cfg,ledger,result))
        self.assertTrue(a.verify_deadline_interruption(cfg,ledger,result))
    def test_nonterminal_or_inconsistent_usage_holds(self):
        variants=[
            {'final':{'started_at':'2026-12-10T00:10:00.000Z'}},
            {'final':{'started_at':'2026-12-10T00:15:01.000Z'}},
            {'receipt_delta':{'usage_by_request':[]}},
            {'receipt_delta':{'agent_duration_seconds':600.0}},
            {'receipt_delta':{'transport_failure_types':['TimeoutError']}},
            {'receipt_delta':{'local_budget_rejections':1}},
            {'receipt_delta':{'phase2_budget_reason':'token_cap_reached'}},
            {'first':{'prompt_tokens':None,'completion_tokens':None,'total_tokens':None}},
            {'final':{'finish_reason':'stop'}},
        ]
        for i,variant in enumerate(variants):
            with self.subTest(variant=variant):
                cfg,_,ledger,_,result=self.failed('bad-'+str(i),**variant)
                self.assertEqual((result['status'],result['reason']),('telemetry_invalid','usage_incomplete'))
                with self.assertRaises(ValueError):a.execution_continuation_allowed(cfg,ledger,result)
    def test_evidence_tamper_holds(self):
        cfg,_,ledger,identity,result=self.failed('tamper')
        (ledger/'incoming'/identity['attempt_id']/'telemetry.jsonl').write_bytes(b'tampered')
        with self.assertRaises((ValueError,RuntimeError)):
            a.execution_continuation_allowed(cfg,ledger,result)
    def test_exact_window(self):
        sha=p.digest(p.canonical(self.cfg))
        for n in (15,16,25,36):
            with self.assertRaises(ValueError):r.attempt_id(self.cfg,r.cell_at(n),approved_digest=sha)
        self.assertEqual(len({r.attempt_id(self.cfg,r.cell_at(n),approved_digest=sha) for n in range(17,25)}),8)
        for n in (14,16,18):
            cfg=copy.deepcopy(self.cfg);cfg['execution_continuation']['first_ordinal']=n
            with self.assertRaises(ValueError):r.validate(cfg,approved_digest=p.digest(p.canonical(cfg)))
