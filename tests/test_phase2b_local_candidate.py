from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.phase2 import integration
from scripts.phase2b import local_candidate, plan


class LocalCandidateGateTests(unittest.TestCase):
    def evidence(self, root, name):
        data = ("synthetic-" + name).encode()
        digest = integration.digest(data)
        integration.persist(root / digest, data)
        return digest

    def draft(self, root):
        revision = "a" * 40
        arms = {local_candidate.arm_key(*a): {"status": "unavailable", "reason": "not authenticated"}
                for a in plan.ARMS}
        cli = root / "codex"
        (cli / "bin").mkdir(parents=True)
        names = {"binary_sha256": cli / "bin/codex",
                 "bridge_sha256": cli / "nvidia_build_bridge.py",
                 "socat_sha256": cli / "bin/socat"}
        hashes = {}
        for k, file in names.items():
            file.write_text("synthetic-" + k)
            hashes[k] = integration.digest(file.read_bytes())
        arms["codex:super"] = dict(status="qualified", requested_model=integration.ROUTES["super"],
            served_model=integration.ROUTES["super"], free_only=True, paid_fallback=False,
            synthetic_probe_sha256=self.evidence(root, "synthetic"),
            authenticated_preflight_sha256=self.evidence(root, "preflight"),
            free_eligibility_evidence_sha256=self.evidence(root, "free-only"), **hashes)
        grader = integration.canonical({"schema": "phase2_private_evaluator_release_v1",
            "metadata": {"runner_revision": revision, "holdout_sha256": local_candidate.HOLDOUT_SHA256,
                         "grader_revision": "f" * 40}, "files": {"evaluator": "e" * 64}})
        grader_digest = integration.digest(grader)
        integration.persist(root / grader_digest, grader)
        config = dict(schema=local_candidate.SCHEMA, repository="8ft0-ai/agent-eval",
            issue=101, runner_revision=revision, plan_sha256=integration.digest(integration.canonical(plan.plan())),
            dispatch_authorised=True, additional_expenditure_aud=0, paid_fallback=False,
            grader_release_sha256=grader_digest, holdout_sha256=local_candidate.HOLDOUT_SHA256, arms=arms)
        acceptance = self.accept(config, root)
        return config, acceptance, revision

    def accept(self, config, root):
        return dict(release_sha256=integration.digest(integration.canonical(config)),
                    runner_revision=config["runner_revision"], technical="GO", scientific="GO",
                    independent_evidence_sha256=self.evidence(root, "review"))

    def test_gate_and_binary_tamper(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            config, acceptance, revision = self.draft(root)
            self.assertEqual(local_candidate.validate(config, acceptance, revision, root, root)[1], {("codex", "super")})
            with self.assertRaises(ValueError):
                local_candidate.validate(config, {}, revision, root, root)
            (root / "codex/bin/codex").write_text("changed")
            with self.assertRaises(ValueError):
                local_candidate.validate(config, acceptance, revision, root, root)

    def test_unqualified_native_and_paid_fail_closed(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            config, _, revision = self.draft(root)
            config["arms"]["codex:native_openai"] = dict(config["arms"]["codex:super"])
            with self.assertRaises(ValueError):
                local_candidate.validate(config, self.accept(config, root), revision, root, root)
            config["arms"]["codex:native_openai"] = {"status": "unavailable", "reason": "no access"}
            config["paid_fallback"] = True
            with self.assertRaises(ValueError):
                local_candidate.validate(config, self.accept(config, root), revision, root, root)
