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
