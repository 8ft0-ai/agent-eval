"""Credential-free restart and grader-defer fault matrix."""
import copy
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from scripts.phase2 import artifacts as a,controller as c,integration as p,release as r,materialise,transport
from scripts.matrix110 import standalone as master

ROOT=Path(__file__).resolve().parents[1]
fixtures=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))
frozen=runpy.run_path(str(ROOT/'tests/test_phase2_controller.py'))['frozen']


class RestartTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.ledger=self.root/'ledger'
        self.cfg,_=frozen();self.cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,
                'first_ordinal':37,'max_ordinal':48,'failure_policy':r.RESILIENT_FAILURE_POLICY})
        self.repo=self.cfg['repository'];self.rev=self.cfg['runner_revision'];self.runs=[]
        self.fake=Mock();self.fake.read_gh.side_effect=self.read
        self.fake.repo.return_value=self.repo
        self.fake.gh.side_effect=self.gh
        self.refresh()

    def refresh(self):
        self.digest=p.digest(p.canonical(self.cfg));self.cell=r.cell_at(37)
        self.identity=a.context(self.cfg,self.cell,self.digest)
    def gh(self,*args):
        if args[0]=='api':return self.rev
        if args[2]=='PHASE2_APPROVED_RELEASE_SHA256':return self.digest
        if args[2]=='PHASE2_APPROVED_MAX_ORDINAL':return '48'
        raise AssertionError(args)
    def read(self,*args,**kwargs):
        if args[:2]==('run','list'):return self.runs
        if args[0]=='api':
            run_id=int(args[1].split('/')[-1]);x=next(x for x in self.runs if x['databaseId']==run_id)
            return {'id':run_id,'head_sha':x['headSha'],'event':'workflow_dispatch','run_attempt':x.get('attempt',1),
                    'path':'.github/workflows/'+c.WORKFLOW_FILE,'name':a.WORKFLOW,'repository':{'full_name':self.repo}}
        raise AssertionError(args)
    def reserve(self):
        with patch.object(a,'verify_execution_continuation'):
            return a.reserve(self.cfg,self.cell,self.ledger,approved_digest=self.digest,baseline=100)
    def live(self,run_id=101,status='completed',head=None,attempt=1):
        x={'databaseId':run_id,'headSha':head or self.rev,'event':'workflow_dispatch',
           'status':status,'conclusion':'success' if status=='completed' else '', 'attempt':attempt}
        self.runs.append(x)
        return x
    def bind(self,run_id=101):
        run=c.run_provenance(self.fake,self.repo,run_id,self.rev)
        a.bind_run(self.cfg,self.cell,self.ledger,run,approved_digest=self.digest)
    def inspect(self,prior=()):
        return c.resume_inventory(self.fake,self.cfg,self.ledger,set(prior),approved_digest=self.digest,
                                  max_ordinal=48,ref='phase2-release-test')

    def test_activation_read_recovery_is_bounded_and_mismatch_not_retried(self):
        self.fake.repo.side_effect=[RuntimeError('temporary read'),self.repo]
        with patch.object(c.time,'sleep') as sleep:
            self.assertEqual(self.inspect(),37)
            sleep.assert_called_once_with(2)
        self.fake.repo.side_effect=RuntimeError('offline')
        with patch.object(c.time,'sleep') as sleep,self.assertRaises(c.RecoverableActivationRead):
            self.inspect()
            self.fail('unreachable')
        self.assertEqual(sleep.call_count,2)
        self.fake.repo.reset_mock();self.fake.repo.side_effect=None;self.fake.repo.return_value='wrong/repo'
        with patch.object(c.time,'sleep') as sleep,self.assertRaisesRegex(ValueError,'repository mismatch'):
            self.inspect()
        sleep.assert_not_called();self.fake.repo.assert_called_once()

    def test_fresh_and_known_prior(self):
        self.assertEqual(self.inspect(),37)
        self.live(99)
        self.assertEqual(self.inspect([99]),37)
        with self.assertRaisesRegex(ValueError,'unexpected scored dispatch'):self.inspect()
    def test_unbound_intent_never_redispatches(self):
        self.reserve()
        with self.assertRaisesRegex(ValueError,'ambiguous dispatch intent'):self.inspect()
        self.live(status='in_progress')
        self.assertEqual(self.inspect(),37)
        self.live(102)
        with self.assertRaisesRegex(ValueError,'ambiguous dispatch intent'):self.inspect()
    def test_bound_intake_can_resume(self):
        self.reserve();x=self.live(status='in_progress');self.bind()
        self.assertEqual(self.inspect(),37)
        x.update(status='completed',conclusion='success')
        self.assertEqual(self.inspect(),37)
        a.record_terminal(self.cfg,self.cell,self.ledger,{'id':101,'status':'completed','head_sha':self.rev,
            'event':'workflow_dispatch','conclusion':'success'},approved_digest=self.digest)
        self.assertEqual(self.inspect(),37)
        x['conclusion']='failure'
        with self.assertRaisesRegex(ValueError,'terminal evidence differs'):self.inspect()
    def test_completed_record_skipped_only_after_proof(self):
        self.reserve();self.live();self.bind()
        a.record_terminal(self.cfg,self.cell,self.ledger,{'id':101,'status':'completed','head_sha':self.rev,
            'event':'workflow_dispatch','conclusion':'success'},approved_digest=self.digest)
        path,rec=a.load_record(self.ledger,self.identity)
        rec.update(status='grading_pending',review_pending_verified=True)
        p.persist(path,p.canonical(rec),replace=True)
        with patch.object(a,'execution_continuation_allowed',return_value=True):
            self.assertEqual(self.inspect(),38)
        with patch.object(a,'execution_continuation_allowed',return_value=False),self.assertRaisesRegex(ValueError,'unresolved terminal'):
            self.inspect()
    def test_wrong_attempt_unrelated_run_and_orphan_evidence_hold(self):
        self.reserve();x=self.live(attempt=2)
        with self.assertRaises(ValueError):self.inspect()
        x['attempt']=1;self.bind();self.live(98,status='in_progress',head='b'*40)
        with self.assertRaisesRegex(ValueError,'unrelated unfinished'):self.inspect()
        self.runs.pop()
        folder=self.ledger/'incoming';folder.mkdir()
        (folder/'orphan').mkdir()
        with self.assertRaisesRegex(ValueError,'orphan'):self.inspect()
    def test_reconcile_existing_intent_without_new_dispatch(self):
        def forbidden(*_):self.fail('grader invoked unexpectedly')
        grader=r.SealedEvaluator(forbidden,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic'},verify_inputs=lambda:None)
        self.cfg['grader_release_sha256']=p.digest(p.canonical(grader.manifest()));self.refresh()
        self.reserve();self.live();self.assertEqual(self.inspect(),37)
        self.fake.wait.return_value={'status':'completed','headSha':self.rev,'event':'workflow_dispatch','conclusion':'success'}
        self.fake.required_download.return_value={'run.json':b'not graded in this test'}
        with patch.object(a,'verify_execution_continuation'),patch.object(c.subprocess,'run') as dispatch,patch.object(a,'grade_cell',return_value={'status':'grading_pending'}):
            c.run_cell(self.fake,self.cfg,self.cell,self.ledger,fixtures['COUNTS'],grader,
                approved_digest=self.digest,max_ordinal=48,ref='phase2-release-test')
            dispatch.assert_not_called()
        _,rec=a.load_record(self.ledger,self.identity)
        self.assertEqual(rec['run_id'],'101');self.assertEqual(rec['workflow_conclusion'],'success')


class GraderDeferTests(unittest.TestCase):
    def scenario(self,root,exc,cleanup):
        cfg,_=frozen();cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,
                'first_ordinal':37,'max_ordinal':48,'failure_policy':r.RESILIENT_FAILURE_POLICY})
        def evaluate(*_):raise exc
        grader=r.SealedEvaluator(evaluate,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic'},verify_inputs=lambda:None)
        cfg['grader_release_sha256']=p.digest(p.canonical(grader.manifest()))
        digest=p.digest(p.canonical(cfg));cell=r.cell_at(37);identity=a.context(cfg,cell,digest)
        ledger=root/'ledger'
        with patch.object(a,'verify_execution_continuation'):
            a.reserve(cfg,cell,ledger,approved_digest=digest,baseline=100)
        run={'id':101,'event':'workflow_dispatch','head_sha':cfg['runner_revision'],'workflow':a.WORKFLOW,'attempt':1,'repository':cfg['repository']}
        a.bind_run(cfg,cell,ledger,run,approved_digest=digest)
        a.record_terminal(cfg,cell,ledger,{'id':101,'status':'completed','head_sha':cfg['runner_revision'],
            'event':'workflow_dispatch','conclusion':'success'},approved_digest=digest)
        work=materialise.materialise(cell['task'],root/'source')
        receipt,raw,source=fixtures['synthetic'](work,cell,cfg['runner_revision'],'101')
        receipt['environment_sha256']=cfg['harness_environment_receipts'][cell['agent']]['environment_sha256']
        artifact=a.candidate_artifact(receipt,raw,source,identity,'101')
        return cfg,ledger,identity,lambda:a.grade_cell(master,cfg,cell,ledger,fixtures['COUNTS'],grader,
            artifact=artifact,approved_digest=digest,verify_cleanup=cleanup)

    def test_typed_timeout_deferred_only_with_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            cfg,ledger,identity,run=self.scenario(Path(td),TimeoutError('synthetic'),lambda:True)
            rec=run();self.assertEqual(rec['reason'],'timeout')
            self.assertTrue(rec['grader_cleanup_verified'])
            self.assertTrue(a.execution_continuation_allowed(cfg,ledger,rec))
            self.assertNotIn('grade',rec)
        with tempfile.TemporaryDirectory() as td:
            cfg,ledger,identity,run=self.scenario(Path(td),TimeoutError('synthetic'),lambda:False)
            with self.assertRaisesRegex(RuntimeError,'cleanup not confirmed'):run()
            _,rec=a.load_record(ledger,identity)
            self.assertEqual(rec['reason'],'timeout');self.assertFalse(a.execution_continuation_allowed(cfg,ledger,rec))

    def test_integrity_or_cleanup_exceptions_remain_holds(self):
        for exc in (ValueError('binding failure'),transport.CleanupUnconfirmed(evaluation_timed_out=True)):
            with tempfile.TemporaryDirectory() as td:
                cleanup=Mock(return_value=True)
                cfg,ledger,identity,run=self.scenario(Path(td),exc,cleanup)
                rec=run();cleanup.assert_not_called()
                self.assertFalse(a.execution_continuation_allowed(cfg,ledger,rec))
