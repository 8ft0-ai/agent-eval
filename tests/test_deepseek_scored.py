import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.deepseek import controller as c

class DeepSeekCohort(unittest.TestCase):
    def test_grid_and_historical_selectors(self):
        cells = c.plan("a" * 40)
        self.assertEqual(len(cells), 24)
        self.assertEqual(len({ident for ident, _ in cells}), 24)
        self.assertEqual({r["task"] for _,r in cells}, set(c.m.TASKS))
        self.assertEqual({r["model"] for _,r in cells}, set(c.MODELS))
        self.assertTrue(all(r["agent"]=="deepseek" and r["configuration"]==c.CONFIG
                            and r["repetition"]==1 for _,r in cells))
        self.assertEqual(len(c.m.AGENTS), 11)
        self.assertNotIn("deepseek", c.m.AGENTS)
        self.assertEqual(len(list(c.m.queue(c.m.AGENTS,c.m.MODELS,c.m.TASKS,1,"a"*40))),440)

    def test_authority(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(c.m, "repo") as repo:
            with self.assertRaisesRegex(RuntimeError,"authority"):
                c.run("a"*40)
            repo.assert_not_called()

    def test_alias_scope(self):
        r = {"requested_model":c.m.SUPER_REQUESTED,"reported_models":[c.m.SUPER_SERVED_ALIAS],
             "model_identity_policy":c.m.IDENTITY_POLICY}
        self.assertEqual(c.m.identity_qualification(c.TAG,"super",r),
                         "provider_route_alias_checkpoint_unverified")
        self.assertEqual(c.m.identity_qualification(c.TAG,"lightning",r),"model_identity_unverified")

    def test_legacy_grader_workflow_unchanged(self):
        root=Path(__file__).resolve().parents[1]
        old=(root/".github/workflows/standalone-eval.yml").read_text()
        new=(root/".github/workflows/deepseek-scored.yml").read_text()
        marker="      - name: Independently grade visible tests in isolated container"
        self.assertEqual(old.split(marker)[1],new.split(marker)[1])

    def test_reject_foreign_cohort_before_dispatch(self):
        import json
        with tempfile.TemporaryDirectory() as d, patch.object(c,"ROOT",Path(d)), patch.object(c.m,"REF",c.TAG), patch.object(c.m,"repo",return_value="repo"), patch.object(c.m,"revision",return_value="a"*40), patch.object(c.m,"evaluate") as evaluate, patch.dict(os.environ,{"DEEPSEEK_RUNNER_SHA":"a"*40,"GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1","GITHUB_EVENT_NAME":"workflow_dispatch","DEEPSEEK_SCORED_AUTHORISED":"true"}):
            folder=Path(d)/"results/attempts"
            folder.mkdir(parents=True)
            (folder/"foreign.json").write_text(json.dumps({"configuration":c.CONFIG}))
            with self.assertRaisesRegex(RuntimeError,"inconsistent"):
                c.run("a"*40)
            evaluate.assert_not_called()

if __name__ == "__main__":
    unittest.main()
