import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.phase2 import integration, release
from scripts.phase2b import hosted, local_candidate, local_ledger, plan


class HostedGateTests(unittest.TestCase):
    def setup_config(self):
        arms = {local_candidate.arm_key(*a): {"status": "unavailable", "reason": "unavailable"} for a in plan.ARMS}
        arms["codex:super"] = dict(status="qualified", requested_model=integration.ROUTES["super"],
            served_model=release.ALIAS, free_only=True, paid_fallback=False,
            **{k: "b"*64 for k in ("environment_sha256","synthetic_probe_sha256",
            "accepted_live_evidence_sha256","free_eligibility_evidence_sha256")})
        return dict(schema=hosted.SCHEMA, repository=hosted.REPOSITORY, issue=101,
            runner_revision="a"*40, dispatch_authorised=True, additional_expenditure_aud=0, paid_fallback=False,
            holdout_sha256=local_candidate.HOLDOUT_SHA256, grader_release_sha256="c"*64, grader_revision="d"*40,
            plan_sha256=integration.digest(integration.canonical(plan.plan())), arms=arms)

    def test_exact_dispatch(self):
        config = self.setup_config()
        raw = integration.canonical(config)
        digest = integration.digest(raw)
        cell = plan.plan()["cells"][0]
        ident = local_ledger.identity(digest, cell)
        env = dict(PHASE2B_RELEASE_JSON=raw.decode(), PHASE2B_APPROVED_RELEASE_SHA256=digest,
                   GITHUB_SHA="a"*40, GITHUB_REPOSITORY=hosted.REPOSITORY, GITHUB_RUN_ATTEMPT="1",
                   GITHUB_RUN_ID="12", PHASE2B_ORDINAL="b-1", PHASE2B_ATTEMPT_ID=ident["attempt_id"])
        self.assertEqual(hosted.activation(env), (config, ident))
        for key, val in [("GITHUB_RUN_ATTEMPT","2"),("GITHUB_SHA","f"*40),("PHASE2B_ORDINAL","b-49"),
                         ("PHASE2B_ATTEMPT_ID","0"*24),("PHASE2B_ORDINAL","b-3")]:
            with self.subTest(key=key,val=val), self.assertRaises(ValueError):
                hosted.activation(dict(env, **{key: val}))

    def test_budget_and_native_gate(self):
        for change in ["budget","native"]:
            config = self.setup_config()
            if change == "budget":
                config["paid_fallback"] = True
            else:
                config["arms"]["codex:native_openai"] = config["arms"]["codex:super"]
            with self.assertRaises(ValueError):
                hosted.validate(config, integration.digest(integration.canonical(config)), "a"*40)

    def test_reconcile_not_redispatch(self):
        cell = plan.plan()["cells"][0]
        with TemporaryDirectory() as td:
            root = Path(td)
            def crash(ident, directory):
                raise RuntimeError("lost response")
            with self.assertRaises(RuntimeError):
                local_ledger.run_serial(root,"a"*64,[cell],{("codex","super")},crash)
            def reconcile(ident, directory):
                return dict(identity=ident, attempted=True, status="execution_failed", artefacts={},hold=False)
            result = local_ledger.run_serial(root,"a"*64,[cell],{("codex","super")},crash,resume=reconcile)
            self.assertEqual(result[0]["status"],"execution_failed")
            self.assertEqual(local_ledger.run_serial(root,"a"*64,[cell],{("codex","super")},crash), result)
