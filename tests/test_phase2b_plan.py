import collections
import unittest

from scripts.phase2 import integration
from scripts.phase2b import observation, plan


class Phase2BCandidateTests(unittest.TestCase):
    def test_original_and_balanced_design(self):
        before = integration.MANIFEST.read_bytes()
        first = plan.plan()
        self.assertEqual(first, plan.plan())
        self.assertEqual(before, integration.MANIFEST.read_bytes())
        self.assertEqual(len(integration.plan()), 96)
        self.assertFalse(first["dispatch_authorised"])
        cells = first["cells"]
        self.assertEqual(len(cells), 48)
        self.assertEqual(set(collections.Counter((c["agent"], c["model"]) for c in cells).values()), {8})
        self.assertEqual(set(collections.Counter((c["task"]) for c in cells).values()), {6})
        self.assertEqual(len({(c["agent"], c["model"], c["task"]) for c in cells}), 48)
        self.assertEqual(sum(c["requested_model"] is None for c in cells), 16)
        self.assertTrue(all(c["fixture_sha256"] == integration.fixture_digest(c["task"]) for c in cells))

    def test_callback_review_only_for_candidate_operations(self):
        t = "phase2.incremental_pipeline_regression"
        self.assertFalse(observation.requires_callback_review(t, [{"op": "trusted_source_review"}]))
        self.assertTrue(observation.requires_callback_review(t, [{"op": "call"}, {"op": "trusted_callback_trace"}]))
        self.assertTrue(observation.requires_callback_review(t, [{"op": "call"}]))
        with self.assertRaises(ValueError):
            observation.requires_callback_review(t, [])

    def test_correlated_replay(self):
        rid = "ab" * 16
        t = "phase2.incremental_pipeline_regression"
        cb = {"request_id": rid, "callback_seq": 1, "callback": "transform", "args": ["x", 2]}
        done = {"request_id": rid, "observation": {"value": 7}}
        first = observation.replay_exchange(t, "call", rid, [cb, done])
        self.assertEqual(first, observation.replay_exchange(t, "call", rid, [cb, done]))
        self.assertEqual(first[0]["traces"]["transform"], [["x", 2]])
        self.assertEqual(observation.replay_exchange(t, "call", rid, [done])[0]["traces"]["transform"], [])
        with self.assertRaises(ValueError):
            observation.replay_exchange(t, "call", "z" * 32, [done])
        with self.assertRaises(RuntimeError):
            observation.replay_exchange(t, "call", rid, [dict(cb, callback_seq=2), done])
        with self.assertRaises(ValueError):
            observation.replay_exchange(t, "call", rid, [cb])

    def test_adjudication(self):
        self.assertTrue(observation.adjudicate([True, True]))
        self.assertFalse(observation.adjudicate([False, False]))
        self.assertIsNone(observation.adjudicate([True, False]))
        self.assertIsNone(observation.adjudicate([True, None]))
        self.assertFalse(observation.adjudicate([True, False], adjudicator=False))
