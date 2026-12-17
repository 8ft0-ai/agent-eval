"""Generic bounded windows retain the exact original predecessor evidence."""
import copy
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.phase2 import artifacts as a, integration as p, release as r, runner, materialise
from scripts.matrix110 import standalone as master

ROOT=Path(__file__).resolve().parents[1]
fixtures=runpy.run_path(str(ROOT/'tests/test_phase2_integration.py'))
frozen=runpy.run_path(str(ROOT/'tests/test_phase2_controller.py'))['frozen']

def digest(cfg):return p.digest(p.canonical(cfg))

class NextWindow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.old,_=frozen()
        self.old.update(runner_revision='a'*40,limits=dict(r.CONTINUATION_LIMITS),
            execution_continuation={'previous_release_sha256':'b'*64,'ledger_sha256':'c'*64,'first_ordinal':17,'max_ordinal':24})
        self.grader=r.SealedEvaluator(fixtures['full'],{'fixture':ROOT/'tests/test_phase2_integration.py'},
            {**{k:self.old[k] for k in ('grader_revision','runner_revision','holdout_sha256')},'reviewer':'synthetic-reviewer'},verify_inputs=lambda:None)
        self.old['grader_release_sha256']=p.digest(p.canonical(self.grader.manifest()))
        self.ledger=self.root/'ledger'
    def config(self,first=25,maximum=36,ledger_sha='d'*64):
        cfg=copy.deepcopy(self.old)
        cfg['execution_continuation']={'previous_release_sha256':digest(self.old),'ledger_sha256':ledger_sha,'first_ordinal':first,'max_ordinal':maximum}
        return cfg
    def fill(self):
        sha=digest(self.old)
        with patch.object(a,'verify_execution_continuation'):
            for n in range(17,25):
                cell=r.cell_at(n);identity=a.context(self.old,cell,sha);run_id=100+n
                self.assertTrue(a.reserve(self.old,cell,self.ledger,approved_digest=sha,baseline=run_id-1)[0])
                run={'id':run_id,'event':'workflow_dispatch','head_sha':self.old['runner_revision'],'workflow':a.WORKFLOW,'attempt':1,'repository':self.old['repository']}
                a.bind_run(self.old,cell,self.ledger,run,approved_digest=sha)
                a.record_terminal(self.old,cell,self.ledger,{'id':run_id,'status':'completed','head_sha':self.old['runner_revision'],'event':'workflow_dispatch','conclusion':'success'},approved_digest=sha)
                work=materialise.materialise(cell['task'],self.root/('source-'+str(n)))
                receipt,raw,_=fixtures['synthetic'](work,cell,self.old['runner_revision'],str(run_id));receipt['environment_sha256']='5'*64
                artefact=a.candidate_artifact(receipt,raw,p.collect_patch(cell['task'],work),identity,str(run_id))
                result=a.grade_cell(master,self.old,cell,self.ledger,fixtures['COUNTS'],self.grader,artifact=artefact,approved_digest=sha)
                self.assertEqual(result['status'],'graded')
        return self.hashes()
    def hashes(self):
        return {x.name:p.digest(x.read_bytes()) for x in self.ledger.glob('*.json')}
    def test_all_future_windows_exact(self):
        for first in range(25,86,12):
            cfg=self.config(first,first+11);sha=digest(cfg)
            self.assertEqual(r.validate(cfg,approved_digest=sha),sha)
            self.assertEqual(len({r.attempt_id(cfg,r.cell_at(n),approved_digest=sha) for n in range(first,first+12)}),12)
            for n in (first-1,first+12):
                if n<=96:
                    with self.assertRaises(ValueError):r.attempt_id(cfg,r.cell_at(n),approved_digest=sha)
            env={'PHASE2_RELEASE_JSON':p.canonical(cfg).decode(),'PHASE2_APPROVED_RELEASE_SHA256':sha,
                'GITHUB_SHA':cfg['runner_revision'],'GITHUB_REPOSITORY':cfg['repository'],'PHASE2_ORDINAL':str(first),
                'PHASE2_APPROVED_MAX_ORDINAL':str(first+11),'PHASE2_ATTEMPT_ID':r.attempt_id(cfg,r.cell_at(first),approved_digest=sha),
                'GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'101'}
            self.assertEqual(runner.activation(env)[1],r.cell_at(first))
            with self.assertRaises(ValueError):runner.activation(dict(env,PHASE2_APPROVED_MAX_ORDINAL=str(first-1)))
        for first,last in ((24,36),(26,36),(25,35),(25,48),(85,108),(97,108),(True,36),(25,True),(17,36)):
            with self.subTest(first=first,last=last),self.assertRaises(ValueError):r.validate(self.config(first,last))
    def test_full_predecessor_same_runner_and_no_rewrite(self):
        hashes=self.fill();cfg=self.config(ledger_sha=p.digest(p.canonical(hashes)))
        ancestor=object()
        with patch.object(a,'verify_recovery') as verify:
            a.verify_execution_continuation(cfg,(self.old,self.ledger,ancestor))
            verify.assert_called_once_with(self.old,ancestor)
            # A new runner can be reviewed and sealed, while unchanged runner
            # can reuse exactly the prior evaluator; it may not silently replace it.
            revised=copy.deepcopy(cfg);revised['runner_revision']='d'*40;revised['grader_release_sha256']='e'*64
            a.verify_execution_continuation(revised,(self.old,self.ledger,ancestor))
            bad=copy.deepcopy(cfg);bad['grader_release_sha256']='e'*64
            with self.assertRaisesRegex(ValueError,'invalid execution continuation predecessor'):a.verify_execution_continuation(bad,(self.old,self.ledger,ancestor))
            with self.assertRaisesRegex(ValueError,'invalid execution continuation predecessor'):a.verify_execution_continuation(self.config(37,48),(self.old,self.ledger,ancestor))
            bad=copy.deepcopy(cfg);bad['holdout_sha256']='e'*64
            with self.assertRaisesRegex(ValueError,'frozen inputs'):a.verify_execution_continuation(bad,(self.old,self.ledger,ancestor))
            bad=copy.deepcopy(cfg);bad['execution_continuation']['ledger_sha256']='e'*64
            with self.assertRaisesRegex(ValueError,'ledger changed'):a.verify_execution_continuation(bad,(self.old,self.ledger,ancestor))
            extra=self.ledger/'extra.json';extra.write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'ledger changed'):a.verify_execution_continuation(cfg,(self.old,self.ledger,ancestor))
            extra.unlink()
            target=a.path_for(self.ledger,a.context(self.old,r.cell_at(24),digest(self.old)));raw=target.read_bytes();target.unlink()
            with self.assertRaisesRegex(RuntimeError,'missing dispatch intent'):a.verify_execution_continuation(cfg,(self.old,self.ledger,ancestor))
            target.write_bytes(raw)
            record=__import__('json').loads(raw);patch_path=p.evidence_paths(self.ledger,record['attempt_id'])['patch_sha256'];source=patch_path.read_bytes();patch_path.write_bytes(b'tampered')
            with self.assertRaises((ValueError,RuntimeError)):a.verify_execution_continuation(cfg,(self.old,self.ledger,ancestor))
            patch_path.write_bytes(source)
        self.assertEqual(hashes,self.hashes())
