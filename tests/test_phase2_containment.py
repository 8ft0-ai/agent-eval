"""Offline fault injection for the orthogonal containment proof."""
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


class ContainmentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.cfg,_=frozen()
        self.cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,
                'first_ordinal':37,'max_ordinal':48,'failure_policy':r.CONTAINMENT_POLICY})
        self.grader=r.SealedEvaluator(self.forbidden,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
        self.cfg['grader_release_sha256']=p.digest(p.canonical(self.grader.manifest()))

    def forbidden(self,*_):
        self.fail('incomplete accounting must not fabricate a grade')

    def attempt(self,name,statuses,*,policy=r.CONTAINMENT_POLICY,receipt_delta=None,event_delta=None,source_code=None,legacy_source=False,legacy_accounting_stop=False):
        cfg=copy.deepcopy(self.cfg);cfg['execution_continuation']['failure_policy']=policy
        digest=p.digest(p.canonical(cfg));cell=r.cell_at(37);identity=a.context(cfg,cell,digest)
        root=self.root/name;route=cfg['route_identity_receipts'][cell['model']]
        clean=statuses[-1]==200;rejected=statuses[-1] in a.REQUEST_REJECTION_STATUSES or legacy_accounting_stop
        withheld=source_code is not None or legacy_source
        exit_code=0 if clean else 125 if rejected else 126
        termination=None if clean else 'request_budget_exhausted' if rejected else 'provider_transient_exhausted'
        with patch.object(a,'verify_execution_continuation'):
            self.assertTrue(a.reserve(cfg,cell,root,approved_digest=digest,baseline=100)[0])
        run={'id':101,'event':'workflow_dispatch','head_sha':cfg['runner_revision'],'workflow':a.WORKFLOW,
             'attempt':1,'repository':cfg['repository']}
        a.bind_run(cfg,cell,root,run,approved_digest=digest)
        a.record_terminal(cfg,cell,root,{'id':101,'status':'completed','head_sha':cfg['runner_revision'],
             'event':'workflow_dispatch','conclusion':'success' if clean and not withheld else 'failure'},approved_digest=digest)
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
            transport_failure_types=[],failure_categories=(['upstream_transient'] if any(st in (r.SERVICE_TRANSIENT_STATUSES if policy==r.CONTAINMENT_POLICY else r.TRANSIENT_STATUSES) for st in statuses) else [])+(['local_budget_exhausted'] if rejected else [])+(['source_rejected'] if withheld else []),
            phase2_terminal_finish_reason='stop' if clean else None,usage_by_request=usage or None)
        if withheld:receipt['patch_withheld']='phase2_source_rejected'
        if source_code is not None:receipt['source_rejection_code']=source_code
        receipt['passed']=clean and not withheld
        receipt.update(receipt_delta or {})
        artifact=a.candidate_artifact(receipt,raw,source if usage else b'',identity,'101')
        if withheld:
            artifact.pop('result.patch');rr=__import__('json').loads(artifact['run.json']);rr.pop('patch_sha256');artifact['run.json']=p.canonical(rr)
        rec=a.grade_cell(master,cfg,cell,root,fixtures['COUNTS'],self.grader,artifact=artifact,approved_digest=digest)
        return cfg,digest,root,identity,rec

    def test_combined_fault_matrix(self):
        # Cross product: same verifier checks provider and source domains,
        # including recovery after multiple different service responses.
        for i,statuses in enumerate(([200,502],[429,502,200],[503,500,504],
                                     [502,200,400],[413],[200])):
            for j,source in enumerate((None,'workspace_boundary','non_source','invalid_diff')):
                if statuses==[200] and source is None:continue
                with self.subTest(statuses=statuses,source=source):
                    cfg,digest,root,identity,rec=self.attempt(f'combo-{i}-{j}',statuses,source_code=source)
                    before=a.path_for(root,identity).read_bytes()
                    self.assertNotIn('grade',rec)
                    self.assertTrue(a.execution_continuation_allowed(cfg,root,rec))
                    self.assertEqual(a.path_for(root,identity).read_bytes(),before)
                    with patch.object(a,'verify_execution_continuation'):
                        self.assertTrue(a.reserve(cfg,r.cell_at(38),root,approved_digest=digest,baseline=101)[0])
    def test_legacy_withheld_only_at_exact_successor_boundary(self):
        old,sha,root,identity,rec=self.attempt('legacy',[200,502],policy=r.RESILIENT_FAILURE_POLICY,
                legacy_source=True,legacy_accounting_stop=True)
        before=a.path_for(root,identity).read_bytes()
        with self.assertRaises(ValueError):a.execution_continuation_allowed(old,root,rec)
        with self.assertRaisesRegex(ValueError,'source rejection cause unresolved'):
            a.verify_contained_outcome(old,root,rec)
        self.assertTrue(a.verify_contained_outcome(old,root,rec,legacy_boundary=True))
        cfg=copy.deepcopy(old);cfg.update(runner_revision='d'*40,grader_release_sha256='e'*64,
            execution_continuation={'first_ordinal':38,'max_ordinal':48,'previous_release_sha256':sha,
                'ledger_sha256':p.digest(p.canonical({a.path_for(root,identity).name:p.digest(before)})),
                'failure_policy':r.CONTAINMENT_POLICY})
        with patch.object(a,'verify_recovery'):
            a.verify_execution_continuation(cfg,(old,root,None))
        self.assertEqual(a.path_for(root,identity).read_bytes(),before)
        with self.assertRaises(ValueError):r.attempt_id(cfg,r.cell_at(37),approved_digest=p.digest(p.canonical(cfg)))
    def test_hard_stops_across_domains(self):
        variants=[
            ([200,401],{'source_code':'non_source'}),
            ([200,402],{}),([200,403],{}),([200,404],{}),([200,501],{}),
            ([200,502],{'source_code':'credential_marker'}),
            ([200,502],{'source_code':'collector_unavailable'}),
            ([200,502],{'legacy_source':True}),
            ([200,502],{'receipt_delta':{'harness_error':'OSError'}}),
            ([200,502],{'receipt_delta':{'actual_cost':1}}),
            ([200,502],{'receipt_delta':{'phase2_budget_reason':'token_cap_exceeded'}}),
            ([200,502],{'receipt_delta':{'transport_failure_types':['OSError']}}),
            ([200,502],{'receipt_delta':{'failure_categories':['upstream_transient','harness_error']}}),
            ([200,502],{'event_delta':{0:{'served_model':'nvidia/wrong'}},'receipt_delta':{'reported_models':['nvidia/wrong']}}),
            ([200,502],{'event_delta':{1:{'prompt_tokens':1}}}),
            ([502,200],{'event_delta':{1:{'started_at':stamp(2)}}}),
            ([502,200],{'receipt_delta':{'retry_wait_seconds':[1]}}),
        ]
        for i,(statuses,kw) in enumerate(variants):
            with self.subTest(statuses=statuses,kw=kw):
                cfg,_,root,_,rec=self.attempt('bad-'+str(i),statuses,**kw)
                with self.assertRaises((ValueError,RuntimeError)):a.verify_contained_outcome(cfg,root,rec)
    def test_replay_does_not_accept_evidence_tampering(self):
        cfg,_,root,identity,rec=self.attempt('tamper',[200,502],source_code='non_source')
        (root/'incoming'/identity['attempt_id']/'result.patch').write_bytes(b'')
        with self.assertRaises(ValueError):a.verify_contained_outcome(cfg,root,rec)
    def test_content_free_source_codes(self):
        for msg,code in [('unsafe workspace entry','workspace_boundary'),('protected file changed','protected_file'),
                         ('non-source workspace entry','non_source'),('output_validation','credential_marker'),
                         ('secret-value-not-for-logs','unknown_validation')]:
            self.assertEqual(p.source_rejection_code(ValueError(msg)),code)
        self.assertEqual(p.source_rejection_code(OSError('private-path')),'collector_unavailable')
    def test_service_reservation_without_fabricated_usage(self):
        for status in r.SERVICE_TRANSIENT_STATUSES:
            d=dict(status=status,error='http',served_model=None,finish_reason=None,prompt_tokens=None,
                completion_tokens=None,total_tokens=None,cached_tokens=None,reasoning_tokens=None,tool_calls=None)
            budget=r.ReportedBudget(300,unknown_attempt_cap=100,transient_statuses=r.SERVICE_TRANSIENT_STATUSES)
            self.assertIsNone(budget.observe(d));self.assertEqual((budget.total,budget.reserved_unknown),(0,100))
        for status in (401,402,403,404,501,505):
            b=r.ReportedBudget(300,unknown_attempt_cap=100,transient_statuses=r.SERVICE_TRANSIENT_STATUSES)
            self.assertEqual(b.observe(dict(d,status=status)),'usage_incomplete')
