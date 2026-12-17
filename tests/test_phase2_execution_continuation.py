"""Regression tests for the opt-in execution-only continuation contract."""
import copy
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.phase2 import artifacts as a, controller as c, integration as p, release as r, runner, scoring, materialise, source_review
from scripts.matrix110 import standalone as master

ROOT=Path(__file__).resolve().parents[1]
fixtures=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))
frozen=runpy.run_path(str(ROOT/'tests/test_phase2_controller.py'))['frozen']

class ExecutionContinuation(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.cfg,_=frozen()
        self.cfg.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,'first_ordinal':15,'max_ordinal':24})
        def pending(*_):raise scoring.ReviewPending
        self.grader=r.SealedEvaluator(pending,{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.cfg[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
        self.cfg['grader_release_sha256']=p.digest(p.canonical(self.grader.manifest()))
        self.sha=p.digest(p.canonical(self.cfg)); self.ledger=self.root/'ledger'
        self.cell=r.cell_at(15);self.identity=a.context(self.cfg,self.cell,self.sha)
        self.run={'id':101,'event':'workflow_dispatch','head_sha':self.cfg['runner_revision'],'workflow':a.WORKFLOW,'attempt':1,'repository':self.cfg['repository']}
    def pending(self):
        with patch.object(a,'verify_execution_continuation'):
            self.assertTrue(a.reserve(self.cfg,self.cell,self.ledger,approved_digest=self.sha,baseline=100)[0])
        a.bind_run(self.cfg,self.cell,self.ledger,self.run,approved_digest=self.sha)
        a.record_terminal(self.cfg,self.cell,self.ledger,{'id':101,'status':'completed','head_sha':self.cfg['runner_revision'],'event':'workflow_dispatch','conclusion':'success'},approved_digest=self.sha)
        work=materialise.materialise(self.cell['task'],self.root/'source')
        receipt,raw,_=fixtures['synthetic'](work,self.cell,self.cfg['runner_revision'],'101')
        receipt['environment_sha256']='5'*64
        artifact=a.candidate_artifact(receipt,raw,p.collect_patch(self.cell['task'],work),self.identity,'101')
        result=a.grade_cell(master,self.cfg,self.cell,self.ledger,fixtures['COUNTS'],self.grader,artifact=artifact,approved_digest=self.sha)
        self.assertEqual(result['status'],'grading_pending')
        self.assertIs(result['review_pending_verified'],True)
        return result
    def test_window_exact_and_preflight(self):
        for ordinal in (13,14,25,36):
            with self.assertRaises(ValueError):r.attempt_id(self.cfg,r.cell_at(ordinal),approved_digest=self.sha)
        env={'PHASE2_RELEASE_JSON':p.canonical(self.cfg).decode(),'PHASE2_APPROVED_RELEASE_SHA256':self.sha,
            'GITHUB_SHA':self.cfg['runner_revision'],'GITHUB_REPOSITORY':self.cfg['repository'],'PHASE2_ORDINAL':'15',
            'PHASE2_APPROVED_MAX_ORDINAL':'24','PHASE2_ATTEMPT_ID':self.identity['attempt_id'],'GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'101'}
        self.assertEqual(runner.activation(env)[1],self.cell)
        for maximum in ('12','36','96'):
            with self.assertRaises(ValueError):runner.activation(dict(env,PHASE2_APPROVED_MAX_ORDINAL=maximum))
        for field,value in [('first_ordinal',14),('max_ordinal',36),('first_ordinal',True)]:
            bad=copy.deepcopy(self.cfg);bad['execution_continuation'][field]=value
            with self.assertRaises(ValueError):r.validate(bad,approved_digest=p.digest(p.canonical(bad)))
    def test_pending_continues_without_grade_or_redispatch(self):
        record=self.pending(); path=a.path_for(self.ledger,self.identity); before=path.read_bytes()
        self.assertTrue(a.execution_continuation_allowed(self.cfg,self.ledger,record))
        self.assertFalse(a.continuation_allowed(record))
        with patch.object(a,'verify_execution_continuation'):
            self.assertFalse(a.reserve(self.cfg,self.cell,self.ledger,approved_digest=self.sha,baseline=100)[0])
            with self.assertRaisesRegex(RuntimeError,'ordering'):a.reserve(self.cfg,r.cell_at(17),self.ledger,approved_digest=self.sha,baseline=101)
            self.assertTrue(a.reserve(self.cfg,r.cell_at(16),self.ledger,approved_digest=self.sha,baseline=101)[0])
        self.assertEqual(path.read_bytes(),before)
    def test_missing_grade_safety(self):
        record=self.pending();path=a.path_for(self.ledger,self.identity)
        for delta in ({'review_pending_verified':False},{'workflow_conclusion':'failure'},
                {'grade':{'score':0}},{'reason':'identity_mismatch'},{'observation_sha256':'f'*64},
                {'incoming_sha256':{}},{'run_id':'102'},{'status':'running'},
                {'status':'ungradeable','reason':'cleanup_unconfirmed'}):
            bad=dict(record,**delta);p.persist(path,p.canonical(bad),replace=True)
            with self.subTest(delta=delta),patch.object(a,'verify_execution_continuation'):
                with self.assertRaises((ValueError,RuntimeError)):
                    a.reserve(self.cfg,r.cell_at(16),self.ledger,approved_digest=self.sha,baseline=101)
        p.persist(path,p.canonical(record),replace=True)
        f=self.ledger/'incoming'/self.identity['attempt_id']/'result.patch';f.write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'evidence changed'):a.execution_continuation_allowed(self.cfg,self.ledger,record)
    def test_hash_consistent_wrong_identity_still_rejected(self):
        record=self.pending();path=a.path_for(self.ledger,self.identity)
        receipt_path=self.ledger/'incoming'/self.identity['attempt_id']/'run.json'
        receipt=json.loads(receipt_path.read_bytes());receipt['reported_models']=['nvidia/unexpected']
        raw=p.canonical(receipt);receipt_path.write_bytes(raw)
        p.evidence_paths(self.ledger,self.identity['attempt_id'])['runner_receipt_sha256'].write_bytes(raw)
        record['incoming_sha256']['run.json']=record['runner_receipt_sha256']=p.digest(raw)
        p.persist(path,p.canonical(record),replace=True)
        with self.assertRaisesRegex(ValueError,'frozen intake failed'):a.execution_continuation_allowed(self.cfg,self.ledger,record)
    def test_negative_callback_is_missing_not_score(self):
        record=self.pending();path=a.path_for(self.ledger,self.identity)
        # The exact sealed callable remains in use; synthetic outcome models
        # the existing grader's ObservationUnverified exception.
        def unknown(*_):raise source_review.ObservationUnverified('synthetic')
        with patch.object(self.grader,'_grade',unknown):
            outcome=a.grade_cell(master,self.cfg,self.cell,self.ledger,fixtures['COUNTS'],self.grader,approved_digest=self.sha)
        self.assertEqual((outcome['status'],outcome['reason']),('ungradeable','observation_unverified'))
        self.assertIsNone(outcome.get('grade'))
        self.assertNotIn('review_pending_verified',outcome)
        self.assertTrue(a.execution_continuation_allowed(self.cfg,self.ledger,outcome))
    def test_midwindow_predecessor_required(self):
        with self.assertRaisesRegex(ValueError,'predecessor required'):a.verify_execution_continuation(self.cfg,None)
        old,oldsha=frozen()
        cfg=copy.deepcopy(self.cfg);cfg['execution_continuation']['previous_release_sha256']=oldsha
        with self.assertRaisesRegex(ValueError,'invalid execution continuation predecessor'):
            a.verify_execution_continuation(cfg,(old,self.ledger,None))
