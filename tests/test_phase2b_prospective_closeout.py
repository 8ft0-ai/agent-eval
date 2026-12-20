import json
import unittest

from scripts.phase2 import integration
from scripts.phase2b import observation, prospective_closeout as closeout


class CloseoutTest(unittest.TestCase):
    def setUp(self):
        self.bases = [{
            "attempt_id": char * 24, "release_sha256": "e" * 64,
            "runner_revision": "f" * 40, "evaluator_sha256": "a" * 64,
        } for char in "123"]
        self.terminals, self.terminal_receipts = [], {}
        self.outcomes, self.independent = [], {}
        self.trusted = {}
        for run_id, base in enumerate(self.bases, 101):
            attempt = base["attempt_id"]
            terminal_status = (closeout.READY if run_id != 103
                               else "accounting_unverified")
            body = integration.canonical({
                "identity": {"attempt_id": attempt,
                             "release_sha256": base["release_sha256"]},
                "attempted": True, "status": terminal_status,
            })
            metadata = {
                **base, "workflow_id": run_id, "workflow_attempt": 1,
                "workflow_status": "completed", "terminal_status": terminal_status,
                "terminal_sha256": integration.digest(body),
            }
            self.terminals.append(metadata)
            self.terminal_receipts[attempt] = body
            row = {
                **metadata, "status": ["graded", "observation_unverified",
                                       "accounting_unverified"][run_id - 101],
                "score": 0 if run_id == 101 else None,
            }
            evidence = integration.canonical({"verified_synthetic_review": row})
            row["evidence_sha256"] = integration.digest(evidence)
            self.outcomes.append(row)
            self.independent[attempt] = evidence
            self.trusted[attempt] = dict(row)

    def verify(self, row, evidence):
        return (self.trusted.get(row["attempt_id"]) == row
                and json.loads(evidence)["verified_synthetic_review"]
                == {k: v for k, v in row.items() if k != "evidence_sha256"})

    def evaluate(self):
        return closeout.check_closeout(
            self.bases, self.terminals, self.outcomes,
            terminal_receipts=self.terminal_receipts,
            independent_evidence=self.independent, verify_independent=self.verify,
        )

    def test_resolved_zero_and_documented_no_scores_not_conflated(self):
        result = self.evaluate()
        self.assertTrue(result["campaign_grading_resolved"])
        self.assertEqual([("graded", 0), ("observation_unverified", None),
                          ("accounting_unverified", None)],
                         [x[1:] for x in result["resolved"]])

    def test_completed_execution_does_not_imply_grading_complete(self):
        self.outcomes[0]["status"] = "pending_independent_review"
        self.outcomes.pop()
        result = self.evaluate()
        self.assertFalse(result["campaign_grading_resolved"])
        self.assertEqual(["pending_independent_review"] * 2,
                         [x[1] for x in result["blocked"]])

    def test_wrong_workflow_or_evaluator_blocks_disposition(self):
        self.outcomes[0]["workflow_id"] += 10
        self.outcomes[1]["evaluator_sha256"] = "0" * 64
        self.assertEqual(["unbound_disposition"] * 2,
                         [x[1] for x in self.evaluate()["blocked"]])

    def test_other_terminal_or_duplicate_workflow_blocks(self):
        self.terminals[0]["workflow_attempt"] = 2
        self.assertEqual("unbound_terminal", self.evaluate()["blocked"][0][1])
        self.terminals[1]["workflow_id"] = self.terminals[0]["workflow_id"]
        with self.assertRaisesRegex(ValueError, "workflow reused"):
            self.evaluate()

    def test_exact_terminal_and_independence_both_verified(self):
        self.terminal_receipts[self.bases[0]["attempt_id"]] += b" "
        key = self.bases[1]["attempt_id"]
        raw = integration.canonical({"forged": True})
        self.independent[key] = raw
        self.outcomes[1]["evidence_sha256"] = integration.digest(raw)
        self.assertEqual(["unbound_terminal", "unverified_independent_evidence"],
                         [x[1] for x in self.evaluate()["blocked"]])

    def test_no_score_cannot_masquerade_as_zero(self):
        self.outcomes[1]["score"] = 0
        self.outcomes[2]["score"] = False
        self.assertEqual(["invalid_disposition"] * 2,
                         [x[1] for x in self.evaluate()["blocked"]])

    def test_conflicting_or_duplicate_records_rejected(self):
        self.outcomes.append({**self.outcomes[0], "score": 100})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.evaluate()

    def test_empty_campaign_and_mixed_release_fail_closed(self):
        self.bases[1]["release_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "mixed release"):
            self.evaluate()
        self.bases.clear()
        with self.assertRaisesRegex(ValueError, "missing sealed"):
            self.evaluate()

    def test_workflow_in_progress_not_terminal(self):
        self.terminals[0]["workflow_status"] = "in_progress"
        self.assertEqual("unbound_terminal", self.evaluate()["blocked"][0][1])


class CallbackControlTest(unittest.TestCase):
    def test_real_replay_passes_all_controls_deterministically(self):
        result = closeout.qualify_callback_controls()
        self.assertEqual(result, closeout.qualify_callback_controls())
        self.assertEqual("offline_callback_controls_passed", result["status"])
        self.assertNotEqual(*result["record_sha256"].values())

    def test_dropped_callback_detected_even_when_candidate_value_unchanged(self):
        def drops_callbacks(task, op, request, messages):
            return observation.replay_exchange(
                task, op, request, [message for message in messages if "observation" in message],
            )

        with self.assertRaisesRegex(ValueError, "positive"):
            closeout.qualify_callback_controls(drops_callbacks)

    def test_forged_correlation_accepted_by_broken_replay_is_detected(self):
        def ignores_correlation(task, op, request, messages):
            return observation.replay_exchange(task, op, request, [
                {**message, "request_id": request} for message in messages
            ])

        with self.assertRaisesRegex(ValueError, "wrong_identity"):
            closeout.qualify_callback_controls(ignores_correlation)
