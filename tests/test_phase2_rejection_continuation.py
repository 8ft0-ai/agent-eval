"""Offline first-pass continuation after a verified request-specific rejection."""
import copy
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


class RejectionContinuation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.cfg,_=frozen()
        self.cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,
                'first_ordinal':37,'max_ordinal':48,'failure_policy':r.REJECTION_FAILURE_POLICY})
        self.grader=r.SealedEvaluator(self.forbidden,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
        self.cfg['grader_release_sha256']=p.digest(p.canonical(self.grader.manifest()))

    def forbidden(self,*_):
        self.fail('rejected candidate must never reach grader')

    def rejected(self,name,*,status=400,prefix=False,policy=r.REJECTION_FAILURE_POLICY,
                 final=None,first=None,receipt_delta=None,source=None,stop='2026-12-16T12:07:00.401Z'):
        cfg=copy.deepcopy(self.cfg);cfg['execution_continuation']['failure_policy']=policy
        sha=p.digest(p.canonical(cfg));cell=r.cell_at(37);identity=a.context(cfg,cell,sha)
        ledger=self.root/name
        with patch.object(a,'verify_execution_continuation'):
            self.assertTrue(a.reserve(cfg,cell,ledger,approved_digest=sha,baseline=100)[0])
        run={'id':101,'event':'workflow_dispatch','head_sha':cfg['runner_revision'],'workflow':a.WORKFLOW,'attempt':1,'repository':cfg['repository']}
        a.bind_run(cfg,cell,ledger,run,approved_digest=sha)
        a.record_terminal(cfg,cell,ledger,{'id':101,'status':'completed','head_sha':cfg['runner_revision'],
            'event':'workflow_dispatch','conclusion':'failure'},approved_digest=sha)
        work=materialise.materialise(cell['task'],self.root/(name+'-source'))
        receipt,_,candidate=fixtures['synthetic'](work,cell,cfg['runner_revision'],'101')
        route=cfg['route_identity_receipts'][cell['model']]
        common={'schema_version':'llm_request_v1','run_id':'101','source_revision':cfg['runner_revision'],
            'provider':'NVIDIA','requested_model':route['requested_model'],'retry_ordinal':0,'backoff_ms':None,
            'cached_tokens':None,'reasoning_tokens':None,'tool_calls':None}
        prior=dict(common,logical_request=1,sequence=1,started_at='2026-12-16T12:06:59.000Z',latency_ms=250,
            status=200,error=None,served_model=route['served_model'],prompt_tokens=100,completion_tokens=25,
            total_tokens=125,finish_reason='tool_calls')
        last=dict(common,logical_request=2 if prefix else 1,sequence=2 if prefix else 1,
            started_at='2026-12-16T12:07:00.276Z',latency_ms=108,status=status,error='http',
            served_model=None,prompt_tokens=None,completion_tokens=None,total_tokens=None,finish_reason=None)
        prior.update(first or {});last.update(final or {})
        events=[event('agent','runner_clock','2026-12-16T12:06:58.890Z',0,{'phase':'setup','outcome':'ok'}),
            event('agent','runner_clock','2026-12-16T12:06:58.900Z',1500,{'phase':'execution','outcome':'failed','exit_code':125})]
        if prefix:events.append(llm_to_event(prior))
        events.extend((llm_to_event(last),event('agent','runner_clock',stop,0,{'phase':'termination','outcome':'failed','termination':'request_budget_exhausted'})))
        raw=encode(events)
        receipt.update(environment_sha256=cfg['harness_environment_receipts'][cell['agent']]['environment_sha256'],
            reported_models=[route['served_model']] if prefix else [],provider_statuses=[200,status] if prefix else [status],
            upstream_requests=2 if prefix else 1,telemetry_event_count=len(events),clean_exit=False,
            agent_exit=125,agent_duration_seconds=1.5,termination_reason='request_budget_exhausted',
            phase2_budget_reason='usage_incomplete',request_limit=128,transient_retries=0,local_budget_rejections=1,
            transport_failure_types=[],failure_categories=['local_budget_exhausted'],phase2_terminal_finish_reason=None,
            usage_by_request=[{'prompt_tokens':100,'completion_tokens':25,'total_tokens':125}] if prefix else None)
        receipt.update(receipt_delta or {})
        artifact=a.candidate_artifact(receipt,raw,candidate if source is True or prefix and source is None else (b'' if source is None else source),identity,'101')
        result=a.grade_cell(master,cfg,cell,ledger,fixtures['COUNTS'],self.grader,artifact=artifact,approved_digest=sha)
        return cfg,sha,ledger,identity,result

    def test_request_specific_statuses_with_or_without_accounted_prefix(self):
        for status in (400,413,422):
            for prefix in (False,True):
                with self.subTest(status=status,prefix=prefix):
                    cfg,sha,ledger,identity,rec=self.rejected(f'{status}-{prefix}',status=status,prefix=prefix)
                    self.assertEqual(rec['status'],'telemetry_invalid' if prefix else 'model_identity_unverified')
                    self.assertIsNone(rec['telemetry_metrics']['reported_total_tokens'])
                    self.assertNotIn('grade',rec)
                    before=a.path_for(ledger,identity).read_bytes()
                    self.assertTrue(a.execution_continuation_allowed(cfg,ledger,rec))
                    with patch.object(a,'verify_execution_continuation'):
                        self.assertFalse(a.reserve(cfg,r.cell_at(37),ledger,approved_digest=sha,baseline=101)[0])
                        self.assertTrue(a.reserve(cfg,r.cell_at(38),ledger,approved_digest=sha,baseline=101)[0])
                    self.assertEqual(a.path_for(ledger,identity).read_bytes(),before)

    def test_v1_hold_and_explicit_v2_successor(self):
        old,sha,ledger,identity,rec=self.rejected('historical',policy=r.CONTAINED_FAILURE_POLICY)
        before=a.path_for(ledger,identity).read_bytes()
        self.assertFalse(a.execution_continuation_allowed(old,ledger,rec))
        cfg=copy.deepcopy(old);cfg.update(runner_revision='d'*40,grader_release_sha256='e'*64,
            execution_continuation={'first_ordinal':38,'max_ordinal':48,'previous_release_sha256':sha,
                'ledger_sha256':p.digest(p.canonical({a.path_for(ledger,identity).name:p.digest(before)})),
                'failure_policy':r.REJECTION_FAILURE_POLICY})
        with patch.object(a,'verify_recovery'):
            a.verify_execution_continuation(cfg,(old,ledger,None))
            bad=copy.deepcopy(cfg);bad['execution_continuation']['failure_policy']=r.CONTAINED_FAILURE_POLICY
            with self.assertRaises(ValueError):a.verify_execution_continuation(bad,(old,ledger,None))
        self.assertEqual(a.path_for(ledger,identity).read_bytes(),before)
        with self.assertRaises(ValueError):r.attempt_id(cfg,r.cell_at(37),approved_digest=p.digest(p.canonical(cfg)))

    def test_v2_policy_cannot_downgrade(self):
        old,sha,ledger,identity,rec=self.rejected('downgrade')
        cfg=copy.deepcopy(old);cfg.update(runner_revision='d'*40,grader_release_sha256='e'*64,
            execution_continuation={'first_ordinal':38,'max_ordinal':48,'previous_release_sha256':sha,
                'ledger_sha256':p.digest(p.canonical({a.path_for(ledger,identity).name:p.digest(a.path_for(ledger,identity).read_bytes())})),
                'failure_policy':r.CONTAINED_FAILURE_POLICY})
        with patch.object(a,'verify_recovery'),self.assertRaisesRegex(ValueError,'policy removed'):
            a.verify_execution_continuation(cfg,(old,ledger,None))

    def test_systemic_and_ambiguous_statuses_hold(self):
        for status in (401,402,403,404,408,409,429,500,502,503,504):
            with self.subTest(status=status):
                cfg,_,ledger,_,rec=self.rejected(str(status),status=status)
                self.assertFalse(a.execution_continuation_allowed(cfg,ledger,rec))
                with self.assertRaises(ValueError):a.verify_contained_rejection(cfg,ledger,rec)

    def test_negative_evidence(self):
        variants=[
            {'final':{'error':'transport'}},
            {'final':{'finish_reason':'stop'}},
            {'final':{'served_model':'nvidia/unexpected'},'receipt_delta':{'reported_models':['nvidia/unexpected']}},
            {'final':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}},
            {'receipt_delta':{'local_budget_rejections':129}},
            {'receipt_delta':{'transport_failure_types':['OSError']}},
            {'receipt_delta':{'phase2_budget_reason':'token_cap_exceeded'}},
            {'receipt_delta':{'failure_categories':['local_budget_exhausted','harness_error']}},
            {'receipt_delta':{'agent_error':'model_configuration'}},
            {'receipt_delta':{'request_limit':129}},
            {'stop':'2026-12-16T12:07:10.000Z'},
            {'prefix':True,'first':{'prompt_tokens':None,'completion_tokens':None,'total_tokens':None}},
            {'prefix':True,'first':{'served_model':'nvidia/unexpected'},'receipt_delta':{'reported_models':['nvidia/unexpected']}},
            {'prefix':True,'receipt_delta':{'usage_by_request':None}},
        ]
        for i,kw in enumerate(variants):
            with self.subTest(variant=kw):
                cfg,_,ledger,_,rec=self.rejected('negative-'+str(i),**kw)
                with self.assertRaises((ValueError,RuntimeError)):a.verify_contained_rejection(cfg,ledger,rec)

    def test_tamper_and_first_request_patch_hold(self):
        cfg,_,ledger,identity,rec=self.rejected('tampered')
        (ledger/'incoming'/identity['attempt_id']/'telemetry.jsonl').write_bytes(b'tampered')
        with self.assertRaises((ValueError,RuntimeError)):a.execution_continuation_allowed(cfg,ledger,rec)
        cfg,_,ledger,identity,rec=self.rejected('patch',source=True)
        with self.assertRaises(ValueError):a.verify_contained_rejection(cfg,ledger,rec)
