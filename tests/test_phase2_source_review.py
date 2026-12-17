import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.phase2 import integration as p, source_review as r


class SourceReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.binding=dict(task='phase2.reconcile_event_ledger',attempt_id='1'*24,
            fixture_sha256='2'*64,patch_sha256='3'*64,holdout_sha256='4'*64,grader_revision='5'*40)
        self.case='6'*64;self.rubric='7'*64;self.evidence=b'synthetic independent reviewer fixture'
        self.store=r.Store(Path(self.temp.name)/'private',reviewer='synthetic-reviewer',rubric_sha256=self.rubric)
        self.receipt=dict(schema=r.SCHEMA,binding=self.binding,case_sha256=self.case,rubric_sha256=self.rubric,
            reviewer='synthetic-reviewer',evidence_sha256=p.digest(self.evidence),passed=True)
    def test_missing_and_positive(self):
        self.assertIsNone(self.store.read(self.binding,self.case))
        self.assertIs(self.store.retain(self.receipt,self.evidence,self.binding,self.case),True)
        self.assertIs(self.store.read(self.binding,self.case),True)
        self.assertIsNone(self.store.read(dict(self.binding,patch_sha256='8'*64),self.case))
    def test_negative_is_not_missing(self):
        receipt=dict(self.receipt,passed=False)
        self.assertIs(self.store.retain(receipt,self.evidence,self.binding,self.case),False)
        self.assertIs(self.store.read(self.binding,self.case),False)
    def test_binding_and_reviewer_mismatch(self):
        for delta in ({'binding':dict(self.binding,patch_sha256='8'*64)}, {'reviewer':'candidate'},
                      {'rubric_sha256':'8'*64},{'passed':1},{'case_sha256':'8'*64}):
            with self.subTest(delta=delta),self.assertRaises(ValueError):
                self.store.retain(dict(self.receipt,**delta),self.evidence,self.binding,self.case)
    def test_immutable_and_tampered(self):
        self.store.retain(self.receipt,self.evidence,self.binding,self.case)
        with self.assertRaises(RuntimeError):self.store.retain(dict(self.receipt,passed=False),self.evidence,self.binding,self.case)
        path=self.store.root/r.review_key(self.binding,self.case)/'evidence.txt'
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.store.read(self.binding,self.case)
    def test_public_permissions_rejected(self):
        self.store.retain(self.receipt,self.evidence,self.binding,self.case)
        path=self.store.root/r.review_key(self.binding,self.case)/'review.json';path.chmod(0o644)
        with self.assertRaises(ValueError):self.store.read(self.binding,self.case)
