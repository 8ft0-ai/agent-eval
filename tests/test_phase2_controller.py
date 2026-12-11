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
