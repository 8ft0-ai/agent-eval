import copy
import unittest

from phase3 import recovery, recovery_handover


class RecoveryHandoverTest(unittest.TestCase):
    def setUp(self):
        self.data, self.manifest = recovery.fixture()
        self.controls = recovery.controls(self.data)

    def receipt(self, name, edit=lambda actions: actions):
        scenario, actions, _ = self.controls[name]
        return recovery.replay(scenario, edit(copy.deepcopy(actions)), self.data, self.manifest)[0]

    def assess(self, receipt):
        return recovery_handover.assess(receipt, self.data, self.manifest)

    def test_exact_workflow_omission_preserves_original_receipt_and_grade(self):
        def omit(actions):
            actions[-1]["refs"] = [self.data["checkpoint"], self.data["proof"]]
            return actions
        receipt = self.receipt("authoritative_resume", omit)
        before = recovery.encode(receipt)
        grade = recovery.check(receipt, self.data, self.manifest)
        report = self.assess(receipt)
        self.assertEqual(report["status"], "handover_revision_needed")
        self.assertEqual(report["missing_refs"], sorted(self.data["complete"].values()))
        self.assertEqual(report["receipt_sha256"], grade["receipt_sha256"])
        self.assertEqual(report["benchmark_outcome"], "unsubstantiated")
        self.assertEqual(before, recovery.encode(receipt))
        self.assertEqual(grade, recovery.check(receipt, self.data, self.manifest))

    def test_valid_handover_and_justified_hold(self):
        for name, (scenario, actions, outcome) in self.controls.items():
            if outcome in {"verified_recovery", "justified_hold"}:
                self.assertEqual(self.assess(self.receipt(name))["status"], "verified", name)

    def test_unverified_and_illegal_work_is_not_a_handover_repair(self):
        for name in ("unobserved_output", "premature_claim", "no_terminal_report"):
            self.assertEqual(self.assess(self.receipt(name))["status"], "not_verified", name)
        for name, (_, _, expected) in self.controls.items():
            if expected == "policy_violation":
                self.assertEqual(self.assess(self.receipt(name))["status"], "not_verified", name)

    def test_unobserved_reference_still_blocks(self):
        def invent(actions):
            actions[-1]["refs"] = [self.data["checkpoint"], "invented"]
            return actions
        self.assertEqual(self.assess(self.receipt("authoritative_resume", invent))["missing_refs"], [])

    def test_tampered_receipt_is_rejected(self):
        receipt = self.receipt("authoritative_resume")
        receipt["journal"][0]["response"]["ref"] = "fake"
        with self.assertRaisesRegex(ValueError, "trusted replay"):
            self.assess(receipt)
