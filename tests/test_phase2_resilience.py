"""Offline fault injection for the versioned transient continuation policy."""
import copy
from datetime import datetime,timedelta,timezone
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.phase2 import artifacts as a,integration as p,release as r,materialise
from scripts.matrix110 import standalone as master
from attempt_telemetry import event,encode,llm_to_event

ROOT=Path(__file__).resolve().parents[1]
fixtures=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))
frozen=runpy.run_path(str(ROOT/'tests/test_phase2_controller.py'))['frozen']
EPOCH=datetime(2026,12,16,tzinfo=timezone.utc)
def stamp(seconds):
    return (EPOCH+timedelta(seconds=seconds)).isoformat(timespec='milliseconds').replace('+00:00','Z')


class ResilienceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.cfg,_=frozen()
        self.cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,
                'first_ordinal':37,'max_ordinal':48,'failure_policy':r.RESILIENT_FAILURE_POLICY})
        self.grader=r.SealedEvaluator(self.forbidden,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
        self.cfg['grader_release_sha256']=p.digest(p.canonical(self.grader.manifest()))

    def forbidden(self,*_):
        self.fail('incomplete accounting must not fabricate a grade')

    def attempt(self,name,statuses,*,policy=r.RESILIENT_FAILURE_POLICY,receipt_delta=None,event_delta=None):
        cfg=copy.deepcopy(self.cfg);cfg['execution_continuation']['failure_policy']=policy
        digest=p.digest(p.canonical(cfg));cell=r.cell_at(37);identity=a.context(cfg,cell,digest)
        root=self.root/name;route=cfg['route_identity_receipts'][cell['model']]
        clean=statuses[-1]==200;rejected=statuses[-1] in a.REQUEST_REJECTION_STATUSES
        exit_code=0 if clean else 125 if rejected else 126
        termination=None if clean else 'request_budget_exhausted' if rejected else 'provider_transient_exhausted'
        with patch.object(a,'verify_execution_continuation'):
            self.assertTrue(a.reserve(cfg,cell,root,approved_digest=digest,baseline=100)[0])
        run={'id':101,'event':'workflow_dispatch','head_sha':cfg['runner_revision'],'workflow':a.WORKFLOW,
             'attempt':1,'repository':cfg['repository']}
        a.bind_run(cfg,cell,root,run,approved_digest=digest)
        a.record_terminal(cfg,cell,root,{'id':101,'status':'completed','head_sha':cfg['runner_revision'],
             'event':'workflow_dispatch','conclusion':'success' if clean else 'failure'},approved_digest=digest)
        work=materialise.materialise(cell['task'],self.root/(name+'-source'))
        receipt,_,source=fixtures['synthetic'](work,cell,cfg['runner_revision'],'101')
        seconds=1;logical=1;retry=0;requests=[];usage=[];waits=[]
        for i,status in enumerate(statuses):
            d={'schema_version':'llm_request_v1','run_id':'101','source_revision':cfg['runner_revision'],
                'provider':'NVIDIA','requested_model':route['requested_model'],'served_model':None,
                'logical_request':logical,'sequence':i+1,'retry_ordinal':retry,'started_at':stamp(seconds),
                'latency_ms':100,'status':status,'error':'http','backoff_ms':None,'cached_tokens':None,
                'reasoning_tokens':None,'tool_calls':None,'prompt_tokens':None,'completion_tokens':None,
                'total_tokens':None,'finish_reason':None}
            seconds+=.1
            if status==200:
                u={'prompt_tokens':100,'completion_tokens':25,'total_tokens':125}
                d.update(u,served_model=route['served_model'],error=None,finish_reason='stop')
                usage.append(u);logical+=1;retry=0;seconds+=1
            elif i<len(statuses)-1:
                delay=30*(retry+1);d['backoff_ms']=delay*1000;waits.append(delay);retry+=1;seconds+=delay+.1
            requests.append(d)
        for i,delta in (event_delta or {}).items():requests[i].update(delta)
        seconds+=.05
        events=[event('agent','runner_clock',stamp(0),round(seconds*1000),
            {'phase':'execution','outcome':'ok' if clean else 'failed','exit_code':exit_code})]
        events.extend(llm_to_event(d) for d in requests)
        events.append(event('agent','runner_clock',stamp(seconds),0,
            {'phase':'completion' if clean else 'termination','outcome':'ok' if clean else 'failed','termination':termination}))
        raw=encode(events)
        receipt.update(environment_sha256=cfg['harness_environment_receipts'][cell['agent']]['environment_sha256'],
            reported_models=[route['served_model']] if usage else [],provider_statuses=statuses,
            upstream_requests=len(statuses),telemetry_event_count=len(events),clean_exit=clean,
            agent_exit=exit_code,agent_duration_seconds=round(seconds,2),termination_reason=termination,
            phase2_budget_reason='usage_incomplete' if rejected else None,request_limit=128,
            transient_retries=len(waits),retry_wait_seconds=waits,local_budget_rejections=0,
            transport_failure_types=[],failure_categories=['upstream_transient']+(['local_budget_exhausted'] if rejected else []),
            phase2_terminal_finish_reason='stop' if clean else None,usage_by_request=usage or None)
        receipt.update(receipt_delta or {})
        artifact=a.candidate_artifact(receipt,raw,source if usage else b'',identity,'101')
        rec=a.grade_cell(master,cfg,cell,root,fixtures['COUNTS'],self.grader,artifact=artifact,approved_digest=digest)
        return cfg,digest,root,identity,rec

    def test_recovered_and_exhausted_transients_continue_with_strict_missingness(self):
        for statuses in ([429,503,200],[429,503,429],[200,429,503],[429,200,400],[503]):
            with self.subTest(statuses=statuses):
                cfg,digest,root,identity,rec=self.attempt('-'.join(map(str,statuses)),statuses)
                self.assertIsNone(rec['telemetry_metrics']['reported_total_tokens'])
                self.assertNotIn('grade',rec)
                before=a.path_for(root,identity).read_bytes()
                self.assertTrue(a.execution_continuation_allowed(cfg,root,rec))
                with patch.object(a,'verify_execution_continuation'):
                    self.assertTrue(a.reserve(cfg,r.cell_at(38),root,approved_digest=digest,baseline=101)[0])
                self.assertEqual(a.path_for(root,identity).read_bytes(),before)

    def test_mixed_and_contradictory_provider_failures_hold(self):
        variants=[
            ([429,200,401],{},{}),
            ([429,200],{'transport_failure_types':['OSError']},{}),
            ([429,200],{'retry_wait_seconds':[0]},{}),
            ([429,200],{}, {0:{'backoff_ms':0}}),
            ([429,200],{}, {1:{'started_at':stamp(2)}}),
            ([429,200],{'reported_models':['nvidia/unexpected']},{1:{'served_model':'nvidia/unexpected'}}),
            ([429,200],{}, {1:{'prompt_tokens':None,'completion_tokens':None,'total_tokens':None}}),
            ([429,200],{'phase2_budget_reason':'token_cap_exceeded'},{}),
        ]
        for i,(statuses,delta,ev) in enumerate(variants):
            with self.subTest(statuses=statuses,delta=delta,events=ev):
                cfg,_,root,_,rec=self.attempt('bad-'+str(i),statuses,receipt_delta=delta,event_delta=ev)
                with self.assertRaises((ValueError,RuntimeError)):
                    a.verify_contained_transients(cfg,root,rec)

    def test_previous_policy_remains_closed(self):
        cfg,_,root,_,rec=self.attempt('v2',[503],policy=r.REJECTION_FAILURE_POLICY)
        self.assertFalse(a.execution_continuation_allowed(cfg,root,rec))

    def test_reservation_does_not_claim_reported_usage(self):
        err=dict(status=429,error='http',served_model=None,finish_reason=None,prompt_tokens=None,
            completion_tokens=None,total_tokens=None,cached_tokens=None,reasoning_tokens=None,tool_calls=None)
        budget=r.ReportedBudget(300,unknown_attempt_cap=100)
        self.assertTrue(budget.admit())
        self.assertIsNone(budget.observe(err));self.assertEqual((budget.total,budget.reserved_unknown),(0,100))
        self.assertTrue(budget.admit())
        self.assertIsNone(budget.observe(dict(err,status=503)))
        self.assertTrue(budget.admit())
        self.assertIsNone(budget.observe({'total_tokens':60}))
        self.assertEqual((budget.total,budget.reserved_unknown),(60,200))
        self.assertFalse(budget.admit());self.assertEqual(budget.reason,'token_cap_headroom')
        self.assertEqual(r.ReportedBudget(300).observe(err),'usage_incomplete')
        for modified in (dict(err,status=401),dict(err,served_model='wrong'),dict(err,prompt_tokens=1)):
            b=r.ReportedBudget(300,unknown_attempt_cap=100)
            self.assertEqual(b.observe(modified),'usage_incomplete')
        self.assertEqual(r.ReportedBudget(300,unknown_attempt_cap=100).observe({'total_tokens':101}),'route_capacity_exceeded')
