from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.phase2 import integration
from scripts.phase2b import local_ledger, plan


class LocalLedgerTests(unittest.TestCase):
    def setUp(self):
        self.cells = plan.plan()["cells"][:6]
        self.release = "ab" * 32
        self.eligible = {("codex", "super"), ("claude", "ultra")}
        self.calls = []

    def execute(self, identity, directory):
        self.calls.append(identity["attempt_id"])
        raw = b"synthetic test, no inference"
        integration.persist(directory / "run.json", raw)
        return {"identity": identity, "attempted": True, "status": "candidate_complete",
                "artefacts": {"run.json": integration.digest(raw)}, "hold": False}

    def test_resume_and_missingness(self):
        with TemporaryDirectory() as d:
            one = local_ledger.run_serial(d, self.release, self.cells, self.eligible, self.execute)
            two = local_ledger.run_serial(d, self.release, self.cells, self.eligible, self.execute)
            self.assertEqual(one, two)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(sum(r["attempted"] for r in one), 2)
            self.assertEqual(sum(r["status"] == "configuration_unavailable" for r in one), 4)
            with self.assertRaises(RuntimeError):
                local_ledger.run_serial(d, "cd" * 32, self.cells, self.eligible, self.execute)
            self.assertEqual(len(self.calls), 2)
            p = Path(d) / self.calls[0] / "run.json"
            p.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                local_ledger.run_serial(d, self.release, self.cells, self.eligible, self.execute)

    def test_interrupted_dispatch_never_repeated(self):
        with TemporaryDirectory() as d:
            first = self.cells[0]
            arm = {(first["agent"], first["model"])}
            def interrupted(identity, directory):
                raise RuntimeError("inference result unknown")
            with self.assertRaises(RuntimeError):
                local_ledger.run_serial(d, self.release, self.cells, arm, interrupted)
            with self.assertRaisesRegex(RuntimeError, "ambiguous first-pass"):
                local_ledger.run_serial(d, self.release, self.cells, arm, self.execute)
            self.assertFalse(self.calls)

    def test_hold_is_durable(self):
        with TemporaryDirectory() as d:
            first = self.cells[0]
            arm = {(first["agent"], first["model"])}
            def hold(identity, directory):
                result = self.execute(identity, directory)
                return {**result, "hold": True}
            one = local_ledger.run_serial(d, self.release, self.cells, arm, hold)
            two = local_ledger.run_serial(d, self.release, self.cells, arm, self.execute)
            self.assertEqual(one, two)
            self.assertEqual(len(self.calls), 1)
