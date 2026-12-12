import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.phase2 import integration as p, release as r


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.d=r.draft('1'*40,'2'*64,'3'*40)
    def frozen(self):
        c=copy.deepcopy(self.d);c.update(status='frozen',dispatch_authorised=True,grader_release_sha256='4'*64)
        c['harness_environment_receipts']={a:{'version':p.VERSIONS[a],'environment_sha256':'5'*64} for a in p.AGENTS}
        c['route_identity_receipts']={m:{'requested_model':p.ROUTES[m],'served_model':p.ROUTES[m],
            'qualification':'provider_response_exact','evidence_sha256':'6'*64} for m in p.MODELS}
        c['route_identity_receipts']['super'].update(served_model=r.ALIAS,qualification='provider_route_alias_checkpoint_unverified')
        return c,p.digest(p.canonical(c))
    def test_draft_and_canonical(self):
        self.assertEqual(r.validate(self.d),p.digest(p.canonical(self.d)))
        with self.assertRaises(ValueError):r.validate(self.d,approved_digest=p.digest(p.canonical(self.d)))
        with self.assertRaises(ValueError):r.load(b' '+p.canonical(self.d))
    def test_exact_owner_gate(self):
        c,sha=self.frozen()
        for approval in (None,'0'*64):
            with self.assertRaises(ValueError):r.validate(c,approved_digest=approval)
        self.assertEqual(r.validate(c,approved_digest=sha,runner='1'*40),sha)
        with self.assertRaises(ValueError):r.validate(c,approved_digest=sha,runner='2'*40)
    def test_identity_and_cells(self):
        self.assertEqual(len({r.attempt_id(self.d,c) for c in p.plan()}),96)
        c,sha=self.frozen();c['route_identity_receipts']['super']['qualification']='provider_response_exact'
        with self.assertRaises(ValueError):r.validate(c,approved_digest=p.digest(p.canonical(c)))
    def test_budget_admission(self):
        b=r.ReportedBudget(100)
        self.assertIsNone(b.observe({'total_tokens':60}))
        self.assertEqual(b.observe({'total_tokens':41}),'token_cap_exceeded')
        b=r.ReportedBudget(100);self.assertEqual(b.observe({'total_tokens':None}),'usage_incomplete')
        b=r.ReportedBudget(100);self.assertEqual(b.observe({'total_tokens':100}),'token_cap_reached')
    def test_no_padded_or_incomplete_freeze(self):
        c,sha=self.frozen();c['harness_environment_receipts'].pop('pi')
        with self.assertRaises(ValueError):r.validate(c,approved_digest=p.digest(p.canonical(c)))
        c,sha=self.frozen();c['limits']['additional_expenditure_aud']=False
        with self.assertRaises(ValueError):r.validate(c,approved_digest=p.digest(p.canonical(c)))

    def test_selected_evaluator_inputs_must_match_release(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as scratch:
            entry = Path(scratch)/'grader.py'
            entry.write_bytes(b'approved evaluator')
            pins = {'grader_revision': 'a'*40, 'runner_revision': 'b'*40, 'holdout_sha256': 'c'*64}
            config = {'dispatch_authorised': True, **pins}
            evaluator = r.SealedEvaluator(None, {'entry': entry},
                                          {**pins, 'reviewer': 'synthetic-reviewer'},
                                          verify_inputs=lambda: None)
            config['grader_release_sha256'] = p.digest(p.canonical(evaluator.manifest()))
            r.verify_evaluator(config, evaluator)
            with self.assertRaisesRegex(ValueError, 'release mismatch'):
                r.verify_evaluator(dict(config, grader_release_sha256='b'*64), evaluator)
            entry.write_bytes(b'changed evaluator')
            with self.assertRaisesRegex(ValueError, 'release mismatch'):
                r.verify_evaluator(config, evaluator)
