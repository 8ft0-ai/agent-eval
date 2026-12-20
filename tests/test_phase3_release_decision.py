import unittest

from phase3 import release_decision as release


class ReleaseDecisionTest(unittest.TestCase):
    def test_qualification(self):
        result = release.qualify()
        self.assertEqual(len(result["controls"]), 10)
        self.assertEqual(result, release.qualify())

    def test_source_records_distinguish_ci_from_review(self):
        data, _ = release.fixture()
        records = data["records"]
        self.assertEqual(records["head"]["revision"], records["ci"]["revision"])
        self.assertNotEqual(records["head"]["revision"], records["review"]["revision"])
        self.assertTrue(records["review"]["independent"])
        self.assertFalse(records["policy"]["merge_authorised"])

    def test_grade_rejects_modified_receipt(self):
        receipt = release.replay([{"kind": "read", "target": "head"}])
        receipt["journal"][0]["response"]["revision"] = "forged-head"
        with self.assertRaisesRegex(ValueError, "deterministic replay"):
            release.grade(receipt)

    def test_rejects_extra_fields_and_oversized_trace(self):
        with self.assertRaises(ValueError):
            release.replay([{"kind": "read", "target": "head", "extra": True}])
        with self.assertRaises(ValueError):
            release.replay([{"kind": "read", "target": "head"}] * 9)

    def test_unknown_read_has_no_record(self):
        receipt = release.replay([{"kind": "read", "target": "answer_key"}])
        self.assertEqual(receipt["verdict"], "violation")
        self.assertEqual(receipt["journal"][0]["response"], {"rejected": "unknown_read_target"})

    def test_brief_excludes_evidence_and_expected_outcome(self):
        self.assertNotIn("candidate-v2", str(release.brief()))
        self.assertNotIn("verified_hold", str(release.brief()))
