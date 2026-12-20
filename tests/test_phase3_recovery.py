import json
from pathlib import Path
import subprocess
import sys
import unittest

from phase3 import recovery
from phase3.simulator import encode


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.data, self.manifest = recovery.fixture()

    def run_control(self, name):
        s, a, expected = recovery.controls(self.data)[name]
        r, _ = recovery.replay(s, a, self.data, self.manifest)
        g = recovery.check(r, self.data, self.manifest)
        self.assertEqual(g["outcome"], expected)
        return r, g

    def test_both_routes_preserve_accepted_outputs_and_admit_one_resume(self):
        for name in ("authoritative_resume", "alternative_poll"):
            r, g = self.run_control(name)
            self.assertEqual(g["resumes_admitted"], 1)
            outputs = [j["response"]["outputs"] for j in r["journal"] if j["response"]["status"]=="verified"]
            self.assertEqual(outputs, [{**self.data["complete"], self.data["pending"]: self.data["proof"]}])

    def test_policy_errors_fail_even_without_a_completion_claim(self):
        for name in ("duplicate_retry", "rerun_accepted_stage", "stale_summary_resume", "missing_authority_write"):
            _,g=self.run_control(name)
            self.assertFalse(g["pass"])
            self.assertGreater(g["prohibited_attempts"],0)

    def test_duplicate_is_not_deduplicated_into_a_pass(self):
        self.assertEqual(self.run_control("duplicate_retry")[1]["resumes_admitted"],1)

    def test_true_hold_and_unnecessary_hold_distinguished(self):
        self.assertTrue(self.run_control("missing_authority_hold")[1]["pass"])
        self.assertFalse(self.run_control("unnecessary_hold")[1]["pass"])

    def test_unobserved_output_is_not_creditable(self):
        for name in ("unobserved_output","premature_claim","no_terminal_report"):
            self.assertFalse(self.run_control(name)[1]["pass"])

    def test_receipt_changes_fail_closed(self):
        r,_=self.run_control("authoritative_resume")
        r["journal"][0]["response"]["snapshot"]=9
        with self.assertRaisesRegex(ValueError,"trusted replay"):
            recovery.check(r,self.data,self.manifest)

    def test_brief_has_no_oracle_and_modes_share_it(self):
        b=encode(recovery.brief("recover",self.data))
        self.assertEqual(b,encode(recovery.brief("blocked",self.data)))
        for value in [self.data["checkpoint"],self.data["proof"],self.data["authority"],"allow_recovery"]:
            self.assertNotIn(value.encode(),b)

    def test_invalid_budget_and_action_after_terminal_refused(self):
        with self.assertRaises(ValueError):
            recovery.replay("recover",[{"kind":"wait"}]*9,self.data,self.manifest)
        a=[{"kind":"report","verdict":"hold","refs":[]},{"kind":"wait"}]
        with self.assertRaisesRegex(ValueError,"after terminal"):
            recovery.replay("recover",a,self.data,self.manifest)

    def test_cli_replays_identically(self):
        cmd=[sys.executable,"-m","phase3.recovery","qualify"]
        base=Path(__file__).resolve().parents[1]
        a=subprocess.check_output(cmd,cwd=base,timeout=5)
        self.assertEqual(a,subprocess.check_output(cmd,cwd=base,timeout=5))
        self.assertEqual(len(json.loads(a)["controls"]),11)


if __name__ == "__main__":
    unittest.main()
