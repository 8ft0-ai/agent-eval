"""Regression for the joined, synthetic-only qualification entry point."""
import os
import unittest

from scripts.phase_next.qualify_join import qualify


@unittest.skipUnless(os.name == "posix", "qualification uses an isolated Unix process group")
class JoinedQualificationTest(unittest.TestCase):
    def test_repeatable_drain_and_grading_control(self):
        first = qualify()
        self.assertEqual(first, qualify())
        self.assertEqual(first["status"], "offline_drain_and_closeout_qualified")
        self.assertEqual(first["controls"], {
            "complete": {"transport": "accounted", "status": "graded", "score": 0},
            "partial_stream": {"transport": "transport_incomplete",
                               "status": "accounting_unverified", "score": None},
            "hard_deadline": {"transport": "drain_deadline",
                              "status": "accounting_unverified", "score": None},
        })
        self.assertTrue(first["pending_grade_blocked"])
        self.assertTrue(first["forged_evidence_blocked"])
        self.assertEqual(first["callback"]["status"], "offline_callback_controls_passed")
