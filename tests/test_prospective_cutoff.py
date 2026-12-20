"""Synthetic-only regression tests for the opt-in prospective cutoff."""
import socket
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from phase_next.cutoff import Admission, AdmissionRefused, ProspectiveCutoff, Usage


class CutoffTests(unittest.TestCase):
    def setup_gate(self, *, interrupt=lambda _: True, reserve=lambda: True,
                   limit=2, start=100.0):
        now = [start]
        gate = ProspectiveCutoff(
            run_seconds=10, grace_seconds=3, max_requests=limit,
            reserve_existing_budget=reserve, interrupt_and_confirm=interrupt,
            clock=lambda: now[0],
        )
        return gate, now

    def test_soft_stop_rejects_new_and_allows_existing_terminal_usage(self):
        gate, now = self.setup_gate()
        lease = gate.admit()
        now[0] = 110
        with self.assertRaisesRegex(AdmissionRefused, "draining_or_closed"):
            gate.admit()
        now[0] = 112.9
        self.assertTrue(gate.complete(lease, usage=Usage(9, 3, 12), transport_complete=True))
        answer = gate.finish()
        self.assertTrue(answer.accounting_complete)
        self.assertEqual(answer.receipts[0].usage, Usage(9, 3, 12))
        self.assertFalse(answer.drain_deadline_reached)
        self.assertIs(answer, gate.finish())
        with self.assertRaisesRegex(AdmissionRefused, "draining_or_closed"):
            gate.admit()

    def test_deadline_closes_blocked_transport_and_late_usage_is_ignored(self):
        left, right = socket.socketpair()
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        events = []
        def interrupt(lease):
            events.append(lease)
            left.shutdown(socket.SHUT_RDWR)
            return True
        gate, now = self.setup_gate(interrupt=interrupt)
        lease = gate.admit()
        read = []
        entered = threading.Event()
        def blocked():
            entered.set()
            read.append(right.recv(1))
        worker = threading.Thread(target=blocked, daemon=True)
        worker.start()
        self.assertTrue(entered.wait(1))
        now[0] = 113
        self.assertFalse(gate.complete(lease, usage=Usage(9, 3, 12), transport_complete=True))
        answer = gate.finish()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(read, [b""])
        self.assertEqual(events, [lease])
        self.assertFalse(answer.accounting_complete)
        self.assertTrue(answer.cleanup_confirmed)
        self.assertTrue(answer.drain_deadline_reached)
        self.assertEqual(answer.receipts[0].status, "drain_deadline")

    def test_supervisor_waits_for_grace_without_allowing_retry_or_restart(self):
        gate, now = self.setup_gate()
        lease = gate.admit()
        now[0] = 110
        outcomes = []
        worker = threading.Thread(target=lambda: outcomes.append(gate.finish()), daemon=True)
        worker.start()
        with gate._cv:
            self.assertTrue(gate._cv.wait_for(lambda: gate._closing, timeout=0.25))
        self.assertTrue(worker.is_alive())
        with self.assertRaises(AdmissionRefused):
            gate.admit()
        self.assertTrue(gate.complete(lease, usage=Usage(1, 1, 2), transport_complete=True))
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertTrue(outcomes[0].accounting_complete)

    def test_supervisor_enforces_real_monotonic_deadline_without_transport_update(self):
        called_at = []
        gate = ProspectiveCutoff(
            run_seconds=0.3, grace_seconds=0.05, max_requests=1,
            reserve_existing_budget=lambda: True,
            interrupt_and_confirm=lambda _: not called_at.append(time.monotonic()),
        )
        gate.admit()
        outcome = gate.finish()
        self.assertTrue(outcome.drain_deadline_reached)
        self.assertFalse(outcome.accounting_complete)
        self.assertEqual(len(called_at), 1)
        self.assertGreaterEqual(called_at[0], gate.hard_deadline)
        self.assertLess(called_at[0] - gate.hard_deadline, 2)

    def test_missing_malformed_or_partial_usage_fails_closed(self):
        for usage, complete, status in (
            (None, True, "usage_incomplete"),
            (Usage(True, 1, 2), True, "usage_incomplete"),
            (Usage(2, 1, 4), True, "usage_incomplete"),
            (Usage(2, 1, 3), False, "transport_incomplete"),
        ):
            with self.subTest(status=status, usage=usage):
                gate, _ = self.setup_gate()
                lease = gate.admit()
                self.assertTrue(gate.complete(lease, usage=usage, transport_complete=complete))
                answer = gate.finish()
                self.assertFalse(answer.accounting_complete)
                self.assertEqual(answer.receipts[0].status, status)
                self.assertIsNone(answer.receipts[0].usage)

    def test_unconfirmed_interrupt_and_empty_run_cannot_pass(self):
        gate, now = self.setup_gate(interrupt=lambda _: False)
        gate.admit()
        now[0] = 113
        self.assertFalse(gate.finish().cleanup_confirmed)
        gate, _ = self.setup_gate()
        self.assertFalse(gate.finish().accounting_complete)

    def test_budgets_and_one_inflight_are_still_applied(self):
        used = []
        gate, _ = self.setup_gate(limit=1, reserve=lambda: not used.append("reserved"))
        lease = gate.admit()
        with self.assertRaisesRegex(AdmissionRefused, "already_in_flight"):
            gate.admit()
        self.assertFalse(gate.complete(Admission(1), usage=Usage(0, 0, 0),
                                       transport_complete=True))
        self.assertTrue(gate.complete(lease, usage=Usage(0, 0, 0), transport_complete=True))
        with self.assertRaisesRegex(AdmissionRefused, "budget"):
            gate.admit()
        self.assertEqual(used, ["reserved"])
        gate, _ = self.setup_gate(reserve=lambda: False)
        with self.assertRaisesRegex(AdmissionRefused, "budget"):
            gate.admit()

    def test_reject_unbounded_envelopes(self):
        for run, grace, requests in ((0, 3, 1), (3, 0, 1), (3, 121, 1),
                                     (float("nan"), 3, 1), (10**1000, 3, 1), (3, 3, True)):
            with self.subTest(run=run, grace=grace, requests=requests):
                with self.assertRaises(ValueError):
                    ProspectiveCutoff(
                        run_seconds=run, grace_seconds=grace, max_requests=requests,
                        reserve_existing_budget=lambda: True,
                        interrupt_and_confirm=lambda _: True,
                    )
