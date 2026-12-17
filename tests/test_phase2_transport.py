import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.phase2.transport import BoundedObservations, write_json_line, run_capped


class TransportTests(unittest.TestCase):
    def test_writes_json_and_restores_mode(self):
        r,w=os.pipe()
        with os.fdopen(r,'rb') as reader, os.fdopen(w,'wb') as writer:
            write_json_line(writer,{'x':1},time.monotonic()+1)
            self.assertEqual(reader.readline(),b'{"x": 1}\n')
            self.assertTrue(os.get_blocking(writer.fileno()))

    def test_full_pipe_deadline(self):
        r,w=os.pipe()
        with os.fdopen(r,'rb') as reader, os.fdopen(w,'wb') as writer:
            started=time.monotonic()
            with self.assertRaises(TimeoutError):
                write_json_line(writer,{'x':'a'*500000},started+0.1)
            self.assertLess(time.monotonic()-started,2)
            self.assertTrue(os.get_blocking(writer.fileno()))

    def test_size_cap_before_write(self):
        r,w=os.pipe()
        with os.fdopen(r,'rb') as reader, os.fdopen(w,'wb') as writer:
            with self.assertRaises(ValueError):
                write_json_line(writer,{'x':'a'*1000000},time.monotonic()+1)

    def test_shared_deadline_and_cleanup(self):
        class Base:
            def observe(self,*args):
                self.seen=self.deadline(30)
                raise TimeoutError
        class Adapter(BoundedObservations,Base):pass
        a=Adapter(); a.cell_deadline=time.monotonic()+0.5
        with self.assertRaises(TimeoutError):a.observe('synthetic',[])
        self.assertLessEqual(a.seen,a.cell_deadline)
        self.assertIsNone(a.observation_deadline)
        a.cell_deadline=time.monotonic()-1
        with self.assertRaises(TimeoutError):a.observe('synthetic',[])

    def test_helper_roundtrip(self):
        raw=b"x"*100000
        self.assertEqual(run_capped([sys.executable,"-c","import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"],raw,time.monotonic()+3),raw)

    def test_helper_output_cap(self):
        with self.assertRaisesRegex(ValueError,"output exceeds"):
            run_capped([sys.executable,"-c","print('x'*1000000)"],b"",time.monotonic()+3,limit=1000)

    def test_helper_timeout(self):
        start=time.monotonic()
        with self.assertRaises(TimeoutError):
            run_capped([sys.executable,"-c","import time;time.sleep(30)"],b"",start+0.15)
        self.assertLess(time.monotonic()-start,4)

    def test_phase2_agent_output_retention_does_not_terminate_work(self):
        import threading
        from scripts.phase2.transport import run_agent_capped
        import tempfile
        stats={}
        with tempfile.TemporaryDirectory() as d:
            marker=Path(d)/"completed"
            script="import sys; from pathlib import Path; sys.stdout.write('x'*5000000); sys.stdout.flush(); Path(sys.argv[1]).write_text('done')"
            rc,out,reason=run_agent_capped([sys.executable,"-c",script,str(marker)],os.environ,threading.Event(),5,output_cap=1000,diagnostic_stats=stats)
            self.assertEqual((rc,len(out),reason),(0,1000,None))
            self.assertEqual(marker.read_text(),"done")
            self.assertEqual(stats,{"bytes_seen":5000000,"bytes_retained":1000,"truncated":True})
    def test_verbose_run_still_stops_on_breaker(self):
        import threading
        from scripts.phase2.transport import run_agent_capped
        budget=threading.Event()
        timer=threading.Timer(0.2,budget.set);timer.start()
        try:
            rc,out,reason=run_agent_capped([sys.executable,"-c","import sys\nwhile True: sys.stdout.write('x'*65536)"],os.environ,budget,3,output_cap=1000)
            self.assertEqual((rc,reason),(125,"request_budget_exhausted"))
            self.assertLessEqual(len(out),1000)
        finally:
            timer.cancel();timer.join()

    def test_phase2_agent_deadline(self):
        import threading
        from scripts.phase2.transport import run_agent_capped
        rc,out,reason=run_agent_capped([sys.executable,"-c","import time;time.sleep(30)"],os.environ,threading.Event(),0.2)
        self.assertEqual((rc,reason),(124,"agent_timeout"))

    def test_daemon_timeout_still_reaps_client_and_scratch(self):
        import subprocess
        from unittest.mock import Mock, patch
        from scripts.phase2 import transport

        worker, scratch = Mock(), Mock()
        expired = subprocess.TimeoutExpired('docker', 3)
        worker.wait.side_effect = [expired, 0]
        with patch.object(transport.subprocess, 'run', side_effect=expired):
            with self.assertRaises(transport.CleanupUnconfirmed) as caught:
                transport.cleanup_worker('synthetic', worker, scratch, evaluation_timed_out=True)
        self.assertTrue(caught.exception.evaluation_timed_out)
        worker.kill.assert_called_once()
        worker.stdin.close.assert_called_once()
        worker.stdout.close.assert_called_once()
        scratch.cleanup.assert_called_once()
