"""Synthetic arithmetic and binding checks, not actual held-out grades."""
import copy
import importlib.util
from itertools import product
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("phase2_scoring", ROOT / "scripts/phase2/scoring.py")
scoring = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scoring)

class Phase2ScoringTests(unittest.TestCase):
    def setUp(self):
        self.binding = {
            "task": "phase2.synthetic",
            "attempt_id": "1" * 24,
            "fixture_sha256": "2" * 64,
            "patch_sha256": "3" * 64,
            "holdout_sha256": "4" * 64,
            "grader_revision": "5" * 40,
        }
        self.counts = dict(zip(scoring.GROUPS, (2, 3, 4, 5)))
        self.observation = {
            "protocol": scoring.PROTOCOL,
            "binding": dict(self.binding),
            "status": "graded",
            "groups": {key: {"passed": count, "failed": 0}
                       for key, count in self.counts.items()},
            "failure": None,
        }

    def score(self, observation=None):
        return scoring.score_observation(
            self.observation if observation is None else observation,
            self.binding, self.counts)

    def test_all_sixteen_group_combinations(self):
        for outcomes in product((False, True), repeat=4):
            with self.subTest(outcomes=outcomes):
                obs = copy.deepcopy(self.observation)
                for group, passed in zip(scoring.GROUPS, outcomes):
                    if not passed:
                        obs["groups"][group]["passed"] -= 1
                        obs["groups"][group]["failed"] += 1
                result = self.score(obs)
                self.assertEqual(result["score"], 25 * sum(outcomes))
                self.assertEqual(result["full_pass"], all(outcomes))
                self.assertEqual(list(result["groups"].values()), list(outcomes))

    def test_missing_or_excess_counts_rejected(self):
        for delta in (-1, 1):
            obs = copy.deepcopy(self.observation)
            obs["groups"]["correctness"]["passed"] += delta
            with self.assertRaises(ValueError):
                self.score(obs)

    def test_wrong_identity_rejected(self):
        for key in self.binding:
            obs = copy.deepcopy(self.observation)
            obs["binding"][key] = ("phase2.other" if key == "task"
                                   else "a" * len(self.binding[key]))
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.score(obs)

    def test_failure_is_not_zero(self):
        for reason in scoring.FAILURES:
            obs = dict(self.observation, status="ungradeable", failure=reason, groups=None)
            result = self.score(obs)
            self.assertIsNone(result["score"])
            self.assertIsNone(result["full_pass"])
            self.assertIsNone(result["groups"])
            self.assertEqual(result["failure"], reason)

    def test_reject_inconsistent_or_extra_fields(self):
        variants = [
            dict(self.observation, score=100),
            dict(self.observation, failure="timeout"),
            dict(self.observation, status="ungradeable", failure="timeout"),
            dict(self.observation, groups={}),
            dict(self.observation, protocol="public_visible_v1"),
        ]
        for obs in variants:
            with self.assertRaises(ValueError):
                self.score(obs)

    def test_bool_and_negative_counts_rejected(self):
        for invalid in (True, -1, 2.0, "2"):
            obs = copy.deepcopy(self.observation)
            obs["groups"]["correctness"]["passed"] = invalid
            with self.assertRaises(ValueError):
                self.score(obs)

    def test_empty_frozen_group_rejected(self):
        self.counts["correctness"] = 0
        with self.assertRaises(ValueError):
            self.score()
