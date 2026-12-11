import sys
import unittest
import tempfile
import runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.phase2 import artifacts as a, integration as p, release as r, scoring, materialise, source_review, transport
from scripts.matrix110 import standalone as master
fixture=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))

class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
        self.config=r.draft(fixture['RUNNER'],fixture['HOLDOUT'],fixture['GRADER']);self.cell=p.plan()[0]
        self.identity=a.context(self.config,self.cell,None);self.ledger=self.root/'ledger';self.counts=fixture['COUNTS']
        self.run={'id':101,'event':'offline_synthetic','head_sha':self.config['runner_revision'],
                  'workflow':a.WORKFLOW,'attempt':1,'repository':'8ft0-ai/agent-eval'}
    def setup_artifact(self):
        self.assertTrue(a.reserve(self.config,self.cell,self.ledger,baseline=100)[0])
        self.assertFalse(a.reserve(self.config,self.cell,self.ledger,baseline=100)[0])
        a.bind_run(self.config,self.cell,self.ledger,self.run)
        work=materialise.materialise(self.cell['task'],self.root/'work')
        receipt,raw,_=fixture['synthetic'](work,self.cell,self.config['runner_revision'],'101')
        runner=runpy.run_path(str(ROOT/'scripts/hosted-screen.py'))
        return runner['phase2_candidate_artifact'](self.cell['task'],work,receipt,raw,self.identity,'101')
    def grade(self,grader,artifact=None):
        return a.grade_cell(master,self.config,self.cell,self.ledger,self.counts,grader,artifact=artifact)
    def test_independent_review_pending_then_complete(self):
        artifact=self.setup_artifact()
        case, rubric = 'a'*64, 'b'*64
        evidence = b"synthetic corroboration fixture"
        store = source_review.Store(self.root/'reviews', reviewer='synthetic-reviewer', rubric_sha256=rubric)
        calls = []
        def grade(binding, source):
            calls.append(binding)
            source_review.require_observation_reviews(store, binding, [case])
            return fixture['full'](binding, source)
        first=self.grade(grade,artifact)
        self.assertEqual(first['status'],'grading_pending')
        self.assertTrue(all(first.get(k) for k in ('patch_sha256','telemetry_sha256','runner_receipt_sha256')))
        binding = calls[0]
        receipt = {'schema': source_review.SCHEMA, 'binding': binding, 'case_sha256': case,
                   'rubric_sha256': rubric, 'reviewer': 'synthetic-reviewer',
                   'evidence_sha256': p.digest(evidence), 'passed': True}
        store.retain(receipt, evidence, binding, case)
        result=self.grade(grade)
        self.assertEqual(calls, [binding, binding])
        self.assertEqual(result['status'],'graded')
        self.assertEqual(result['grade']['score'],100)
        def forbidden(*args):self.fail('already graded')
        self.assertEqual(self.grade(forbidden),result)

    def test_cleanup_uncertainty_retains_timeout(self):
        artifact = self.setup_artifact()
        def grade(*args):
            raise transport.CleanupUnconfirmed(evaluation_timed_out=True)
        result = self.grade(grade, artifact)
        self.assertEqual((result['status'],result['reason']), ('ungradeable','cleanup_unconfirmed'))
        self.assertIs(result['evaluation_timed_out'],True)

    def test_bound_run_no_duplicate(self):
        self.setup_artifact()
        with self.assertRaises(RuntimeError):a.bind_run(self.config,self.cell,self.ledger,dict(self.run,id=102))
        with self.assertRaises(RuntimeError):a.reserve(self.config,p.plan()[1],self.ledger)
    def test_wrong_receipt_run_id(self):
        artifact=self.setup_artifact();import json
        receipt=json.loads(artifact['run.json']);receipt['run_id']='102';artifact['run.json']=p.canonical(receipt)
        def forbidden(*args):self.fail('mismatched receipt graded')
        result=self.grade(forbidden,artifact);self.assertEqual(result['status'],'execution_failed')
    def test_tampered_pending_artifact(self):
        artifact=self.setup_artifact()
        def pending(*args):raise scoring.ReviewPending
        self.grade(pending,artifact)
        path=self.ledger/'incoming'/self.identity['attempt_id']/'result.patch';path.write_bytes(b'bad')
        with self.assertRaises(RuntimeError):self.grade(fixture['full'])
    def test_unapproved_run_binding(self):
        a.reserve(self.config,self.cell,self.ledger,baseline=100)
        for delta in ({'attempt':2},{'head_sha':'0'*40},{'event':'workflow_dispatch'},{'id':100}):
            with self.assertRaises(ValueError):a.bind_run(self.config,self.cell,self.ledger,dict(self.run,**delta))
