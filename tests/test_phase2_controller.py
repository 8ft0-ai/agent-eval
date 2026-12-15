"""Offline workflow/controller contract; all GitHub and provider actions mocked."""
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.phase2 import artifacts as a, controller as c, integration as p, release as r, runner, materialise
from scripts.matrix110 import standalone as master
fixture=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))

def frozen():
    cfg=r.draft(fixture['RUNNER'],fixture['HOLDOUT'],fixture['GRADER']);cfg.update(status='frozen',dispatch_authorised=True,grader_release_sha256='4'*64)
    cfg['harness_environment_receipts']={agent:{'version':p.VERSIONS[agent],'environment_sha256':'5'*64} for agent in p.AGENTS}
    cfg['route_identity_receipts']={m:{'requested_model':p.ROUTES[m],'served_model':p.ROUTES[m],
        'qualification':'provider_response_exact','evidence_sha256':'6'*64} for m in p.MODELS}
    return cfg,p.digest(p.canonical(cfg))

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.config,self.sha=frozen();self.cell=r.cell_at(1);self.identity=a.context(self.config,self.cell,self.sha)
        self.env={'PHASE2_RELEASE_JSON':p.canonical(self.config).decode(),'PHASE2_APPROVED_RELEASE_SHA256':self.sha,
                  'GITHUB_SHA':self.config['runner_revision'],'GITHUB_REPOSITORY':self.config['repository'],
                  'PHASE2_ORDINAL':'1','PHASE2_APPROVED_MAX_ORDINAL':'12','PHASE2_ATTEMPT_ID':self.identity['attempt_id'],
                  'GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'101'}
    def test_preflight_exact_activation(self):
        self.assertEqual(runner.activation(self.env),(self.config,self.cell,self.identity))
        for k,v in {'GITHUB_SHA':'0'*40,'GITHUB_REPOSITORY':'other/repo','PHASE2_APPROVED_RELEASE_SHA256':'',
                    'PHASE2_ORDINAL':'13','PHASE2_APPROVED_MAX_ORDINAL':'24','PHASE2_ATTEMPT_ID':'0'*24,
                    'GITHUB_RUN_ATTEMPT':'2'}.items():
            with self.subTest(key=k),self.assertRaises(ValueError):runner.activation(dict(self.env,**{k:v}))
    def test_controller_dispatch_and_resume(self):
        config,cell=self.config,self.cell;repo=config['repository'];rev=config['runner_revision']
        work=materialise.materialise(cell['task'],self.root/'work')
        receipt,raw,_=fixture['synthetic'](work,cell,rev,'101');receipt['environment_sha256']='5'*64
        class Fake:
            validate_telemetry=staticmethod(master.validate_telemetry);aggregate_telemetry=staticmethod(master.aggregate_telemetry)
            execution_metadata=staticmethod(master.execution_metadata);SUPER_SERVED_ALIAS=master.SUPER_SERVED_ALIAS;IDENTITY_POLICY=master.IDENTITY_POLICY
            dispatched=False
            def repo(self):return repo
            def gh(self,*args,**kw):
                if args[0]=='api':return rev
                if args[2]=='PHASE2_APPROVED_RELEASE_SHA256':return sha
                if args[2]=='PHASE2_APPROVED_MAX_ORDINAL':return '12'
                raise AssertionError(args)
            def read_gh(self,*args,**kw):
                if args[:2]==('run','list'):
                    return [{'databaseId':101,'event':'workflow_dispatch','headSha':rev,'status':'completed','conclusion':'success'}] if self.dispatched else []
                if args[0]=='api':return {'id':101,'head_sha':rev,'path':'.github/workflows/'+c.WORKFLOW_FILE,'name':a.WORKFLOW,
                        'repository':{'full_name':repo},'event':'workflow_dispatch','run_attempt':1}
                raise AssertionError(args)
            def wait(self,*args):return {'headSha':rev,'status':'completed','conclusion':'success','event':'workflow_dispatch'}
            def required_download(self,*args):return artefact
        fake=Fake()
        grader=r.SealedEvaluator(fixture['full'], {'fixture': ROOT/'tests/test_phase2_integration.py'},
                                 {**{key: config[key] for key in ('grader_revision', 'runner_revision', 'holdout_sha256')},
                                  'reviewer': 'synthetic-reviewer'}, verify_inputs=lambda: None)
        config['grader_release_sha256']=p.digest(p.canonical(grader.manifest()))
        sha=p.digest(p.canonical(config))
        identity=a.context(config,cell,sha)
        artefact=runpy.run_path(str(ROOT/'scripts/hosted-screen.py'))['phase2_candidate_artifact'](cell['task'],work,receipt,raw,identity,'101')
        def dispatch(args,**kwargs):
            self.assertEqual(args[:3],['gh','workflow','run']);self.assertFalse(fake.dispatched);fake.dispatched=True
            payload=json.loads(kwargs['input']);self.assertEqual(payload['attempt_id'],identity['attempt_id'])
        from types import SimpleNamespace
        with patch.object(c,'subprocess',SimpleNamespace(run=unittest.mock.Mock(side_effect=dispatch),TimeoutExpired=__import__('subprocess').TimeoutExpired,DEVNULL=__import__('subprocess').DEVNULL)):
            mock=c.subprocess.run
            result=c.run_cell(fake,config,cell,self.root/'ledger',fixture['COUNTS'],grader,approved_digest=sha,max_ordinal=12,ref='phase2-release-test')
            self.assertEqual(result['grade']['score'],100)
            with self.assertRaisesRegex(ValueError, 'sealed private evaluator'):
                c.run_cell(fake,config,cell,self.root/'ledger',fixture['COUNTS'],fixture['full'],approved_digest=sha,max_ordinal=12,ref='phase2-release-test')
            with patch.object(grader,'_grade',side_effect=AssertionError('graded twice')):
                result2=c.run_cell(fake,config,cell,self.root/'ledger',fixture['COUNTS'],grader,approved_digest=sha,max_ordinal=12,ref='phase2-release-test')
            self.assertEqual(result,result2);self.assertEqual(mock.call_count,1)
    def test_draft_cannot_dispatch(self):
        cfg=r.draft('1'*40,'2'*64,'3'*40)
        with patch.object(c.subprocess,'run') as dispatch:
            with self.assertRaises(ValueError):c.run_cell(None,cfg,r.cell_at(1),self.root/'ledger',{},None,approved_digest=None,max_ordinal=12,ref='phase2-release-test')
            dispatch.assert_not_called()

    def test_pre_inference_recovery_preserves_prior_records_and_order(self):
        from copy import deepcopy
        old,old_sha=frozen()
        old_ledger=self.root/'original'
        first=r.cell_at(1);second=r.cell_at(2)
        one=a.context(old,first,old_sha);two=a.context(old,second,old_sha)
        old_ledger.mkdir(mode=0o700)
        completed={'identity':one,'attempt_id':one['attempt_id'],'status':'graded',
                   'run_id':'101','workflow_conclusion':'success','grade':{'score':25}}
        for key,path in p.evidence_paths(old_ledger,one['attempt_id']).items():
            raw=key.encode();p.persist(path,raw);completed[key]=p.digest(raw)
        raw=b'synthetic original artifact'
        p.persist(old_ledger/'incoming'/one['attempt_id']/'run.json',raw)
        completed['incoming_sha256']={'run.json':p.digest(raw)}
        failed={'identity':two,'attempt_id':two['attempt_id'],'status':'running',
                'run_id':'102','workflow_conclusion':'failure'}
        for identity,record in ((one,completed),(two,failed)):
            p.persist(a.path_for(old_ledger,identity),p.canonical(record))
        hashes={x.name:p.digest(x.read_bytes()) for x in old_ledger.glob('*.json')}
        proof=p.canonical({'run_id':'102','runner_revision':old['runner_revision'],
                'reason':'pre_inference_environment_mismatch','job_log_sha256':'7'*64})
        cfg=deepcopy(old);cfg.update(runner_revision='a'*40,grader_release_sha256='b'*64,
                recovery={'previous_release_sha256':old_sha,'ledger_sha256':p.digest(p.canonical(hashes)),
                          'failure_sha256':p.digest(proof),'first_ordinal':2})
        sha=p.digest(p.canonical(cfg));prior=(old,old_ledger,proof)
        new_ledger=self.root/'recovery'
        a.verify_recovery(cfg,prior)
        with self.assertRaises(ValueError):a.reserve(cfg,first,new_ledger,approved_digest=sha,prior=prior)
        with self.assertRaises(ValueError):a.reserve(cfg,second,new_ledger,approved_digest=sha)
        with self.assertRaises(ValueError):a.reserve(cfg,second,new_ledger,approved_digest=sha,prior=(old,old_ledger,proof+b' '))
        with self.assertRaises(RuntimeError):a.reserve(cfg,r.cell_at(3),new_ledger,approved_digest=sha,prior=prior)
        self.assertTrue(a.reserve(cfg,second,new_ledger,approved_digest=sha,prior=prior)[0])
        self.assertFalse(a.reserve(cfg,second,new_ledger,approved_digest=sha,prior=prior)[0])
        self.assertEqual({x.name:p.digest(x.read_bytes()) for x in old_ledger.glob('*.json')},hashes)
        changed=deepcopy(cfg);changed['harness_environment_receipts']['pi']['environment_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'changes frozen'):
            a.verify_recovery(changed,prior)
        (old_ledger/'incoming'/one['attempt_id']/'run.json').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'artefact changed'):
            a.verify_recovery(cfg,prior)

    def test_prospective_continuation_binds_initial_ledger_and_starts_at_13(self):
        from copy import deepcopy
        old,old_sha=frozen()
        ledger=self.root/'initial';ledger.mkdir(mode=0o700)
        for ordinal in range(1,13):
            identity=a.context(old,r.cell_at(ordinal),old_sha)
            run={'id':100+ordinal,'event':'workflow_dispatch','head_sha':old['runner_revision'],
                 'workflow':a.WORKFLOW,'attempt':1,'repository':old['repository']}
            record={'identity':identity,'attempt_id':identity['attempt_id'],'status':'graded',
                    'run_id':str(run['id']),'run':run,'dispatch_baseline':run['id']-1,
                    'workflow_conclusion':'success','grade':{'score':25}}
            if ordinal==12:
                record.update(status='ungradeable',reason='observation_unverified',grade=None)
            names={'runner_receipt_sha256':'run.json','telemetry_sha256':'telemetry.jsonl',
                   'patch_sha256':'result.patch'}
            incoming={}
            for key,path in p.evidence_paths(ledger,identity['attempt_id']).items():
                if ordinal==12 and key=='observation_sha256':continue
                raw=(key+str(ordinal)).encode();p.persist(path,raw);record[key]=p.digest(raw)
                if key in names:
                    p.persist(ledger/'incoming'/identity['attempt_id']/names[key],raw)
                    incoming[names[key]]=p.digest(raw)
            record['incoming_sha256']=incoming
            p.persist(a.path_for(ledger,identity),p.canonical(record))
        hashes={x.name:p.digest(x.read_bytes()) for x in ledger.glob('*.json')}
        cfg=deepcopy(old)
        cfg.update(runner_revision='a'*40,grader_release_sha256='b'*64,
                   limits=dict(r.CONTINUATION_LIMITS),
                   continuation={'previous_release_sha256':old_sha,
                       'ledger_sha256':p.digest(p.canonical(hashes)),'first_ordinal':13})
        sha=p.digest(p.canonical(cfg));prior=(old,ledger,None)
        cell=r.cell_at(13);new_ledger=self.root/'prospective'
        a.verify_continuation(cfg,prior)
        with self.assertRaises(ValueError):
            a.reserve(cfg,r.cell_at(12),new_ledger,approved_digest=sha,prior=prior)
        with self.assertRaises(ValueError):
            a.reserve(cfg,cell,new_ledger,approved_digest=sha)
        with self.assertRaises(RuntimeError):
            a.reserve(cfg,r.cell_at(14),new_ledger,approved_digest=sha,prior=prior)
        self.assertTrue(a.reserve(cfg,cell,new_ledger,approved_digest=sha,prior=prior)[0])
        self.assertFalse(a.reserve(cfg,cell,new_ledger,approved_digest=sha,prior=prior)[0])
        self.assertEqual(hashes,{x.name:p.digest(x.read_bytes()) for x in ledger.glob('*.json')})
        self.assertGreater(cfg['limits']['reported_token_cap'],old['limits']['reported_token_cap'])
        self.assertEqual(cfg['limits']['additional_expenditure_aud'],0)
        env=dict(self.env,PHASE2_RELEASE_JSON=p.canonical(cfg).decode(),
                 PHASE2_APPROVED_RELEASE_SHA256=sha,GITHUB_SHA=cfg['runner_revision'],
                 PHASE2_APPROVED_MAX_ORDINAL='24',PHASE2_ORDINAL='13',
                 PHASE2_ATTEMPT_ID=r.attempt_id(cfg,cell,approved_digest=sha))
        self.assertEqual(runner.activation(env)[1],cell)
        with self.assertRaises(ValueError):
            runner.activation(dict(env,PHASE2_APPROVED_MAX_ORDINAL='12'))
        changed=deepcopy(cfg);changed['holdout_sha256']='0'*64
        with self.assertRaises(ValueError):
            a.verify_continuation(changed,prior)
        first=a.context(old,r.cell_at(1),old_sha)
        (ledger/'incoming'/first['attempt_id']/'run.json').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'artefact changed'):
            a.verify_continuation(cfg,prior)

    def test_recovery_preflight_cannot_repeat_completed_prefix_or_extend_window(self):
        cfg,old_sha=frozen()
        cfg['recovery']={'previous_release_sha256':'a'*64,'ledger_sha256':'b'*64,
                         'failure_sha256':'c'*64,'first_ordinal':2}
        sha=p.digest(p.canonical(cfg));cell=r.cell_at(2)
        env=dict(self.env,PHASE2_RELEASE_JSON=p.canonical(cfg).decode(),
                PHASE2_APPROVED_RELEASE_SHA256=sha,PHASE2_ORDINAL='2',
                PHASE2_ATTEMPT_ID=r.attempt_id(cfg,cell,approved_digest=sha))
        self.assertEqual(runner.activation(env)[1],cell)
        with self.assertRaises(ValueError):runner.activation(dict(env,PHASE2_ORDINAL='1'))
        with self.assertRaises(ValueError):runner.activation(dict(env,PHASE2_ORDINAL='13',PHASE2_APPROVED_MAX_ORDINAL='24'))

    def test_chained_timeout_recovery(self):
        from copy import deepcopy
        from attempt_telemetry import event, encode, llm_to_event, hash_bytes

        def retain(cfg, sha, ordinal, directory, status, evidence=None, **fields):
            identity=a.context(cfg,r.cell_at(ordinal),sha)
            record=dict(identity=identity,attempt_id=identity['attempt_id'],status=status,**fields)
            if evidence is not None:
                names={'runner_receipt_sha256':'run.json','telemetry_sha256':'telemetry.jsonl',
                       'patch_sha256':'result.patch','observation_sha256':'observation.json'}
                for key,raw in evidence.items():
                    p.persist(p.evidence_paths(directory,identity['attempt_id'])[key],raw)
                    record[key]=p.digest(raw)
                incoming={names[k]:v for k,v in evidence.items() if k!='observation_sha256'}
                for name,raw in incoming.items():
                    p.persist(directory/'incoming'/identity['attempt_id']/name,raw)
                record['incoming_sha256']={name:p.digest(raw) for name,raw in incoming.items()}
            p.persist(a.path_for(directory,identity),p.canonical(record))
            return record

        def next_release(old,sha,ledger,proof,first,revision):
            cfg=deepcopy(old)
            hashes={x.name:p.digest(x.read_bytes()) for x in ledger.glob('*.json')}
            cfg.update(runner_revision=revision,grader_release_sha256='b'*64,
                       recovery={'previous_release_sha256':sha,'ledger_sha256':p.digest(p.canonical(hashes)),
                                 'failure_sha256':p.digest(proof),'first_ordinal':first})
            return cfg,p.digest(p.canonical(cfg))

        evidence={k:k.encode() for k in p.evidence_paths(self.root,'dummy')}
        original,sha=frozen()
        original_ledger=self.root/'original';original_ledger.mkdir(mode=0o700)
        retain(original,sha,1,original_ledger,'graded',evidence,grade={'score':25})
        retain(original,sha,2,original_ledger,'running',run_id='102',workflow_conclusion='failure')
        proof=p.canonical({'run_id':'102','runner_revision':original['runner_revision'],
                           'reason':'pre_inference_environment_mismatch','job_log_sha256':'7'*64})
        old,old_sha=next_release(original,sha,original_ledger,proof,2,'a'*40)
        ancestor=(original,original_ledger,proof)
        old_ledger=self.root/'first-recovery';old_ledger.mkdir(mode=0o700)
        for ordinal in (2,3):
            retain(old,old_sha,ordinal,old_ledger,'graded',evidence,grade={'score':100})
        cell=r.cell_at(4);identity=a.context(old,cell,old_sha);model=p.ROUTES[cell['model']]
        stamp=fixture['STAMP'];run_id='104'
        llm={'schema_version':'llm_request_v1','run_id':run_id,'source_revision':old['runner_revision'],
             'provider':'NVIDIA','requested_model':model,'served_model':None,'logical_request':1,'sequence':1,
             'retry_ordinal':0,'started_at':stamp,'latency_ms':90000,'status':None,'error':'timeout',
             'backoff_ms':None,'prompt_tokens':None,'completion_tokens':None,'total_tokens':None,
             'cached_tokens':None,'reasoning_tokens':None,'finish_reason':None,'tool_calls':None}
        events=[event('agent','runner_clock',stamp,92000,{'phase':'execution','outcome':'failed','exit_code':125}),
                llm_to_event(llm),event('agent','runner_clock',stamp,0,{'phase':'termination','outcome':'failed',
                                    'termination':'request_budget_exhausted'})]
        raw=encode(events)
        receipt={'scope':identity['scope'],'attempt_id':identity['attempt_id'],'run_id':run_id,'run_attempt':'1',
                 'release_sha256':old_sha,'source_revision':old['runner_revision'],'fixture_sha256':identity['fixture_sha256'],
                 'agent':cell['agent'],'task':cell['task'],'model_profile':cell['model'],'version':p.VERSIONS[cell['agent']],
                 'provider':'NVIDIA','requested_model':model,'environment_sha256':'5'*64,'reported_models':[],
                 'provider_statuses':[None],'upstream_requests':1,'request_limit':128,'clean_exit':False,
                 'agent_exit':125,'agent_duration_seconds':92,'termination_reason':'request_budget_exhausted',
                 'phase2_budget_reason':'usage_incomplete','transport_failure_types':['TimeoutError'],
                 'transient_retries':0,'local_budget_rejections':0,'usage_by_request':None,
                 'telemetry_schema_version':'agent_eval_v2','telemetry_sha256':hash_bytes(raw),
                 'telemetry_event_count':len(events)}
        self.assertTrue(p.first_request_timeout(receipt,events,old['limits']))
        for field,value in [('reported_models',[model]),('phase2_budget_reason','token_cap_reached'),
                            ('transport_failure_types',['ConnectionError']),('agent_duration_seconds',1000),
                            ('transient_retries',1),('provider_statuses',[200]),('usage_by_request',[])]:
            self.assertFalse(p.first_request_timeout(dict(receipt,**{field:value}),events,old['limits']))
        binding={'task':cell['task'],'attempt_id':identity['attempt_id'],'fixture_sha256':identity['fixture_sha256'],
                 'patch_sha256':'0'*64,'holdout_sha256':old['holdout_sha256'],'grader_revision':old['grader_revision']}
        record={'workflow_conclusion':'failure'}
        extra={k:receipt[k] for k in ('release_sha256','fixture_sha256','run_attempt','environment_sha256')}
        paths=p.evidence_paths(self.root/'classified',identity['attempt_id'])
        def no_grade(*args):self.fail('transport failure reached grader')
        result=p._collect(master,cell,receipt,raw,b'',self.root,binding,fixture['COUNTS'],no_grade,
                          old['runner_revision'],paths,record,scope=a.PRODUCTION,run_id=run_id,
                          extra_identity=extra,limits=old['limits'],route_receipt=old['route_identity_receipts'][cell['model']])
        self.assertEqual((result['status'],result['reason'],result['termination_reason']),
                         ('execution_failed','provider_transport','upstream_timeout_usage_incomplete'))
        self.assertTrue(a.continuation_allowed(dict(record,**result)))
        self.assertNotIn('grade',result)
        self.assertFalse(a.continuation_allowed(dict(record,**dict(result,model_identity_qualification='provider_response_exact'))))
        retained={'runner_receipt_sha256':p.canonical(receipt),'telemetry_sha256':raw}
        retain(old,old_sha,4,old_ledger,'model_identity_unverified',retained,run_id=run_id,workflow_conclusion='failure',
               termination_reason='request_budget_exhausted',agent_exit=125,model_identity_qualification='model_identity_unverified',
               dispatch_baseline=103,run={'id':104,'event':'workflow_dispatch','head_sha':old['runner_revision'],
                                         'workflow':a.WORKFLOW,'attempt':1,'repository':old['repository']})
        timeout=p.canonical({'run_id':run_id,'runner_revision':old['runner_revision'],'reason':'terminal_provider_timeout',
                             'runner_receipt_sha256':p.digest(p.canonical(receipt)),'telemetry_sha256':p.digest(raw)})
        cfg,new_sha=next_release(old,old_sha,old_ledger,timeout,5,'c'*40)
        prior=(old,old_ledger,timeout,ancestor)
        before={x.name:p.digest(x.read_bytes()) for x in old_ledger.glob('*.json')}
        a.verify_recovery(cfg,prior)
        with self.assertRaises(ValueError):a.verify_recovery(cfg,prior[:3])
        with self.assertRaises(ValueError):a.reserve(cfg,r.cell_at(4),self.root/'second-recovery',approved_digest=new_sha,prior=prior)
        self.assertTrue(a.reserve(cfg,r.cell_at(5),self.root/'second-recovery',approved_digest=new_sha,prior=prior)[0])
        self.assertEqual({x.name:p.digest(x.read_bytes()) for x in old_ledger.glob('*.json')},before)
        # Exercise the real continuation verifier through the initial recovery
        # chain, including a skipped terminal provider timeout at ordinal 4.
        completed=self.root/'completed-initial';completed.mkdir(mode=0o700)
        for ordinal in range(5,13):
            run={'id':100+ordinal,'event':'workflow_dispatch','head_sha':cfg['runner_revision'],
                 'workflow':a.WORKFLOW,'attempt':1,'repository':cfg['repository']}
            fields=dict(run=run,run_id=str(run['id']),dispatch_baseline=run['id']-1,
                        workflow_conclusion='success')
            if ordinal==12:
                retain(cfg,new_sha,ordinal,completed,'ungradeable',
                       {k:v for k,v in evidence.items() if k!='observation_sha256'},
                       reason='observation_unverified',**fields)
            else:
                retain(cfg,new_sha,ordinal,completed,'graded',evidence,grade={'score':100},**fields)
        completed_hashes={x.name:p.digest(x.read_bytes()) for x in completed.glob('*.json')}
        prospective=deepcopy(cfg);prospective.pop('recovery')
        prospective.update(runner_revision='d'*40,grader_release_sha256='e'*64,
                           limits=dict(r.CONTINUATION_LIMITS),
                           continuation={'previous_release_sha256':new_sha,
                               'ledger_sha256':p.digest(p.canonical(completed_hashes)),'first_ordinal':13})
        prospective_sha=p.digest(p.canonical(prospective))
        chain=(cfg,completed,prior)
        a.verify_continuation(prospective,chain)
        with self.assertRaises(ValueError):
            a.verify_continuation(prospective,(cfg,completed,None))
        self.assertTrue(a.reserve(prospective,r.cell_at(13),self.root/'continuation',
                                 approved_digest=prospective_sha,prior=chain)[0])
        self.assertEqual(completed_hashes,{x.name:p.digest(x.read_bytes()) for x in completed.glob('*.json')})
        (old_ledger/'incoming'/identity['attempt_id']/'telemetry.jsonl').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'artefact changed'):
            a.verify_continuation(prospective,chain)
        with self.assertRaisesRegex(ValueError,'artefact changed'):a.verify_recovery(cfg,prior)


    def test_terminal_grader_recovery(self):
        self._exercise_terminal_grader_recovery()

    def test_terminal_grader_recovery_abandonment(self):
        self._exercise_terminal_grader_recovery(abandon=True)

    def test_failed_supplemental_grading_not_repeated(self):
        self._exercise_terminal_grader_recovery(fail=True)

    def _exercise_terminal_grader_recovery(self, *, abandon=False, fail=False):
        from copy import deepcopy
        import shutil
        import socket
        from scripts.phase2.transport import CleanupUnconfirmed
        def sealed(cfg, fn):
            grader=r.SealedEvaluator(fn, {'fixture':ROOT/'tests/test_phase2_integration.py'},
                {**{k:cfg[k] for k in ('runner_revision','holdout_sha256','grader_revision')},
                 'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
            cfg['grader_release_sha256']=p.digest(p.canonical(grader.manifest()))
            return grader,p.digest(p.canonical(cfg))
        old,_=frozen()
        def failed(*args):raise CleanupUnconfirmed(evaluation_timed_out=True)
        old_grader,old_sha=sealed(old,failed)
        cell=r.cell_at(1);identity=a.context(old,cell,old_sha);old_ledger=self.root/'original'
        work=materialise.materialise(cell['task'],self.root/'work')
        receipt,raw,source=fixture['synthetic'](work,cell,old['runner_revision'],'101')
        receipt['environment_sha256']='5'*64
        artifact=a.candidate_artifact(receipt,raw,source,identity,'101')
        a.reserve(old,cell,old_ledger,approved_digest=old_sha,baseline=100)
        run={'id':101,'event':'workflow_dispatch','head_sha':old['runner_revision'],'workflow':a.WORKFLOW,
             'attempt':1,'repository':old['repository']}
        a.bind_run(old,cell,old_ledger,run,approved_digest=old_sha)
        a.record_terminal(old,cell,old_ledger,{'id':101,'status':'completed','head_sha':old['runner_revision'],
                          'event':'workflow_dispatch','conclusion':'success'},approved_digest=old_sha)
        terminal=a.grade_cell(master,old,cell,old_ledger,fixture['COUNTS'],old_grader,
                              artifact=artifact,approved_digest=old_sha)
        self.assertEqual((terminal['status'],terminal['reason'],terminal['evaluation_timed_out']),
                         ('ungradeable','cleanup_unconfirmed',True))
        old_path=a.path_for(old_ledger,identity);before=old_path.read_bytes()
        original_files={str(f.relative_to(old_ledger)):p.digest(f.read_bytes())
                        for f in old_ledger.rglob('*') if f.is_file()}
        directory=a.supplemental_directory(old_ledger,identity['attempt_id'])
        ledger=directory.parent;ledger.mkdir(mode=0o700);directory.mkdir(mode=0o700)
        disposition={'schema':'phase2_grader_cleanup_v1','attempt_id':identity['attempt_id'],
            'host':'synthetic-original','confirmed':True,'evidence':'Synthetic container enumeration empty'}
        if abandon:
            disposition.update(schema='phase2_grader_abandonment_v1',confirmed=False,
                recovery_host=socket.gethostname(),evidence={
                    'runtime_isolation':'Synthetic independent local Docker runtime',
                    'retained_evidence_isolation':'Synthetic separate immutable evidence copy',
                    'dispatch_isolation':'Synthetic original worker lacks network and credentials'})
            for invalid in ({'confirmed':True},{'recovery_host':'synthetic-original'},
                            {'evidence':{'runtime_isolation':'Synthetic only'}},{'attempt_id':'0'*24}):
                with self.assertRaises(ValueError):
                    a._original_worker_disposition(dict(disposition,**invalid),identity['attempt_id'])
        cleanup=p.canonical(disposition)
        p.persist(directory/'cleanup.json',cleanup)
        proof=p.canonical({'run_id':'101','runner_revision':old['runner_revision'],'reason':'terminal_grader_failure',
                          'terminal_record_sha256':p.digest(before),'cleanup_sha256':p.digest(cleanup),
                          'recovery_directory':str(directory)})
        cfg=deepcopy(old);cfg.update(runner_revision='a'*40,grader_revision='b'*40,
              recovery={'previous_release_sha256':old_sha,'ledger_sha256':p.digest(p.canonical({old_path.name:p.digest(before)})),
                        'failure_sha256':p.digest(proof),'first_ordinal':2})
        grader,sha=sealed(cfg,fixture['full'])
        prior=(old,old_ledger,proof,None,directory)
        with self.assertRaises(ValueError):a.reserve(cfg,r.cell_at(2),ledger,approved_digest=sha,prior=prior)
        with self.assertRaises(ValueError):a.reserve(cfg,cell,ledger,approved_digest=sha,prior=prior)
        with self.assertRaises(ValueError):a.verify_recovery(cfg,prior[:4])
        with self.assertRaises(ValueError):a.recover_grade(master,cfg,prior,grader,approved_digest='0'*64)
        self.assertFalse((directory/'result.json').exists())
        (directory/'cleanup.json').write_bytes(cleanup+b' ')
        with self.assertRaises(ValueError):a.recover_grade(master,cfg,prior,grader,approved_digest=sha)
        (directory/'cleanup.json').write_bytes(cleanup)
        alternate=self.root/'alternate'/'recovered-grading'
        alternate.parent.mkdir(mode=0o700);alternate.mkdir(mode=0o700)
        p.persist(alternate/'cleanup.json',cleanup)
        alternate_prior=(old,old_ledger,proof,None,alternate)
        with patch.object(grader,'_grade',side_effect=AssertionError('alternate directory reached grader')) as grade:
            with self.assertRaisesRegex(ValueError,'invalid supplemental recovery directory'):
                a.recover_grade(master,cfg,alternate_prior,grader,approved_digest=sha)
            grade.assert_not_called()
        self.assertFalse((alternate/'result.json').exists())
        # Even a byte-identical predecessor copy cannot relocate the
        # supplemental ledger under the same approved release proof.
        copied_ledger=self.root/'copy'/'original'
        shutil.copytree(old_ledger,copied_ledger)
        copied_dir=a.supplemental_directory(copied_ledger,identity['attempt_id'])
        copied_dir.parent.mkdir(mode=0o700);copied_dir.mkdir(mode=0o700)
        p.persist(copied_dir/'cleanup.json',cleanup)
        with patch.object(grader,'_grade',side_effect=AssertionError('copied ledger reached grader')) as grade:
            with self.assertRaisesRegex(ValueError,'invalid supplemental recovery directory'):
                a.recover_grade(master,cfg,(old,copied_ledger,proof,None,copied_dir),grader,approved_digest=sha)
            grade.assert_not_called()
        self.assertFalse((copied_dir/'result.json').exists())
        if abandon:
            with patch.object(a.socket,'gethostname',return_value='different-host'):
                with self.assertRaisesRegex(ValueError,'recovery host differs'):
                    a.recover_grade(master,cfg,prior,grader,approved_digest=sha)
            self.assertFalse((directory/'result.json').exists())
        if fail:
            with patch.object(grader,'_grade',side_effect=failed):
                failure=a.recover_grade(master,cfg,prior,grader,approved_digest=sha)
            self.assertEqual(failure['status'],'ungradeable')
            with patch.object(grader,'_grade',side_effect=AssertionError('graded twice')) as grade:
                with self.assertRaises(RuntimeError):
                    a.recover_grade(master,cfg,prior,grader,approved_digest=sha)
                grade.assert_not_called()
            with self.assertRaises(ValueError):a.verify_recovery(cfg,prior)
            self.assertEqual(old_path.read_bytes(),before)
            return
        result=a.recover_grade(master,cfg,prior,grader,approved_digest=sha)
        self.assertEqual(result['recovery']['original_worker_disposition']['status'],
                         'isolated_abandonment' if abandon else 'cleanup_confirmed')
        self.assertEqual(result['grade']['score'],100)
        self.assertEqual(result['grade']['binding']['attempt_id'],identity['attempt_id'])
        self.assertEqual(result['grade']['binding']['grader_revision'],cfg['grader_revision'])
        self.assertEqual(result['run_id'],terminal['run_id'])
        self.assertEqual(result['telemetry_metrics'],terminal['telemetry_metrics'])
        self.assertEqual(old_path.read_bytes(),before)
        self.assertEqual({str(f.relative_to(old_ledger)):p.digest(f.read_bytes())
                          for f in old_ledger.rglob('*') if f.is_file()},original_files)
        with patch.object(grader,'_grade',side_effect=AssertionError('graded twice')):
            self.assertEqual(a.recover_grade(master,cfg,prior,grader,approved_digest=sha),result)
        self.assertTrue(a.reserve(cfg,r.cell_at(2),ledger,approved_digest=sha,prior=prior)[0])
        with self.assertRaises(ValueError):a.reserve(cfg,r.cell_at(3),self.root/'different',approved_digest=sha,prior=prior)
        saved=(directory/'result.json').read_bytes();tamper=json.loads(saved);tamper['grade']['score']=0
        (directory/'result.json').write_bytes(p.canonical(tamper))
        with self.assertRaises(ValueError):a.verify_recovery(cfg,prior)
        (directory/'result.json').write_bytes(saved)
        a.verify_recovery(cfg,prior)
        changed=deepcopy(cfg);changed['holdout_sha256']='d'*64
        with self.assertRaisesRegex(ValueError,'changes frozen'):a.verify_recovery(changed,prior)
        with patch.object(grader,'_grade',side_effect=AssertionError('alternate directory reached grader')) as grade:
            with self.assertRaisesRegex(ValueError,'invalid supplemental recovery directory'):
                a.recover_grade(master,cfg,alternate_prior,grader,approved_digest=sha)
            grade.assert_not_called()
        self.assertFalse((alternate/'result.json').exists())
        # A setup failure at the first ordinal of this recovered release
        # must retain the supplemental grade and require a new exact digest.
        second=r.cell_at(2)
        a.bind_run(cfg,second,ledger,{'id':102,'event':'workflow_dispatch',
            'head_sha':cfg['runner_revision'],'workflow':a.WORKFLOW,'attempt':1,
            'repository':cfg['repository']},approved_digest=sha)
        a.record_terminal(cfg,second,ledger,{'id':102,'status':'completed',
            'head_sha':cfg['runner_revision'],'event':'workflow_dispatch',
            'conclusion':'failure'},approved_digest=sha)
        prior_hashes={f.name:p.digest(f.read_bytes()) for f in ledger.glob('*.json')}
        setup={'run_id':'102','runner_revision':cfg['runner_revision'],
               'reason':'pre_inference_harness_setup_failure','job_log_sha256':'7'*64,
               'job_id':123,'artifact_count':0,'job_steps':{'preflight':'success',
               'install':'failure','candidate':'skipped','upload':'success'}}
        next_cfg=deepcopy(cfg);next_cfg.update(runner_revision='c'*40,
              grader_release_sha256='d'*64,
              recovery={'previous_release_sha256':sha,
                        'ledger_sha256':p.digest(p.canonical(prior_hashes)),
                        'failure_sha256':p.digest(p.canonical(setup)),'first_ordinal':2})
        next_sha=p.digest(p.canonical(next_cfg))
        chain=(cfg,ledger,p.canonical(setup),prior)
        a.verify_recovery(next_cfg,chain)
        with self.assertRaises(ValueError):a.verify_recovery(next_cfg,chain[:3])
        for bad in ({'job_steps':dict(setup['job_steps'],candidate='success')},
                    {'artifact_count':1},{'artifact_count':False},
                    {'job_id':0},{'run_id':'103'},{'job_log_sha256':'bad'}):
            altered=p.canonical(dict(setup,**bad))
            rejected=deepcopy(next_cfg);rejected['recovery']['failure_sha256']=p.digest(altered)
            with self.assertRaises(ValueError):
                a.verify_recovery(rejected,(cfg,ledger,altered,prior))
        with self.assertRaises(ValueError):a.reserve(next_cfg,cell,self.root/'setup-recovery',
                            approved_digest=next_sha,prior=chain)
        with self.assertRaises(RuntimeError):a.reserve(next_cfg,r.cell_at(3),self.root/'setup-recovery',
                            approved_digest=next_sha,prior=chain)
        self.assertTrue(a.reserve(next_cfg,second,self.root/'setup-recovery',
                            approved_digest=next_sha,prior=chain)[0])
        self.assertEqual({f.name:p.digest(f.read_bytes()) for f in ledger.glob('*.json')},prior_hashes)
        self.assertEqual((directory/'result.json').read_bytes(),saved)
        # Even with a newly approved digest, a copied supplemental ledger
        # is not a valid predecessor for the chained setup recovery.
        duplicate=self.root/'duplicate-ledger';shutil.copytree(ledger,duplicate)
        with self.assertRaisesRegex(ValueError,'outside original supplemental ledger'):
            a.verify_recovery(next_cfg,(cfg,duplicate,p.canonical(setup),prior))
