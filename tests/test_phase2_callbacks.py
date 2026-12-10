import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.phase2.callbacks import Exchange

class CallbackTests(unittest.TestCase):
    def setUp(self):
        self.e=Exchange('phase2.incremental_pipeline_regression','call');self.trace={'transform':[],'lifecycle':[]}
        self.message={'request_id':self.e.request_id,'callback_seq':1,'callback':'transform','args':['abc',4]}
    def test_trusted_trace_and_reply(self):
        kind,value=self.e.accept(self.message,self.trace);self.assertEqual(kind,'callback');self.assertEqual(value['value'],15)
        self.assertEqual(self.trace['transform'],[['abc',4]])
        self.assertEqual(self.e.accept({'request_id':self.e.request_id,'observation':{'value':0}},self.trace),('observation',{'value':0}))
        with self.assertRaises(RuntimeError):self.e.accept(self.message,self.trace)
    def test_reject_unsolicited_or_invalid_callback(self):
        for m in (dict(self.message,request_id='other'),dict(self.message,callback_seq=2),dict(self.message,callback='lifecycle'),dict(self.message,args=['abc',True]),dict(self.message,score=100)):
            with self.subTest(message=m),self.assertRaises(RuntimeError):self.e.accept(m,self.trace)
        self.assertEqual(self.trace['transform'],[])
    def test_candidate_score_is_not_observation(self):
        with self.assertRaises(RuntimeError):self.e.accept({'request_id':self.e.request_id,'observation':{'score':100}},self.trace)
    def test_duplicate_callback_rejected(self):
        self.e.accept(self.message,self.trace)
        with self.assertRaises(RuntimeError):self.e.accept(self.message,self.trace)
        self.assertEqual(len(self.trace['transform']),1)
