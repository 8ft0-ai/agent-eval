"""Offline contract for scalable, manifest-bound v10 continuation (no inference)."""
import io
import json
from hashlib import sha256
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v10_reviewed_batch as b

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / b.MANIFEST_RELATIVE_PATH
MASTER = ROOT / ".github/workflows/matrix-controller.yml"
GATE = ROOT / ".github/workflows/v10-reviewed-batch-release.yml"


class ReviewedBatchTests(TestCase):
    @staticmethod
    def prior():
        keys = set(m.verified_v7_completed_keys())
        for path in (m.ROOT / "results/attempts").glob("*.json"):
            rec = json.loads(path.read_text())
            if rec.get("configuration") == m.V9_REMAINING_CONFIGURATION:
                keys.add(m.combination_key(rec))
        assert len(keys) == 105
        return keys

    @staticmethod
    def args(*, maximum=16, index=0, dry=True, approved=True, recursive=False):
        return SimpleNamespace(
            agents=",".join(m.AGENTS), models=",".join(m.MODELS),
            tasks=",".join(m.TASKS), repeats=1, max_cells=maximum,
            dry_run=dry, publish=True, auto_continue=recursive,
            configuration=m.V10_REMAINING_CONFIGURATION,
            exclude_prior_105_completed=True, exclude_v7_completed=False,
            v10_continuation_approved=False, v10_third_eight_approved=False,
            v10_fourth_eight_approved=False,
            v10_reviewed_batch=approved, v10_batch_chunk=index,
        )

    def test_frozen_first_sixteen_are_next_queue_positions_not_moving(self):
        # PR Actions use a shallow checkout; full-clone integration separately
        # tests real Git ancestry and immutable history without mocks.
        with mock.patch.object(b.subprocess, "run",
                               return_value=SimpleNamespace(returncode=0)):
            plan = b.verify(m, 0, 16, True)
        manifest = json.loads(MANIFEST.read_text())
        self.assertEqual(manifest["accepted_first_passes"], 129)
        self.assertEqual(manifest["max_cells_per_run"], 16)
        self.assertEqual(len(manifest["attempt_ids"]), 16)
        self.assertEqual([i for i, _ in plan["selected"]], manifest["attempt_ids"])
        self.assertEqual(plan["total"], 16)
        self.assertEqual(plan["chunk_count"], 1)
        self.assertEqual([c["agent"] for _, c in plan["selected"]],
                         ["pi", "pi", *["copilot"] * 8, *["claude"] * 6])
        self.assertEqual({c["model"] for _, c in plan["selected"]}, {"lightning"})

    def test_empty_source_digest_blocks_live_dispatch_even_after_future_release(self):
        with (mock.patch.object(m, "V10_REVIEWED_BATCH_APPROVED_SHA256", ""),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate):
            with self.assertRaisesRegex(RuntimeError, "source release digest"):
                b.verify(m, 0, 16, False)
            repo.assert_not_called()
            evaluate.assert_not_called()

    def test_clean_dry_run_previews_exactly_sixteen_without_inference(self):
        output = io.StringIO()
        with (mock.patch.object(m, "REF", "standalone-public-v10"),
              mock.patch.object(m, "repo") as repo,
              mock.patch.object(m, "evaluate") as evaluate,
              mock.patch.object(m, "gh") as gh,
              mock.patch.object(b.subprocess, "run",
                                return_value=SimpleNamespace(returncode=0)),
              redirect_stdout(output)):
            b.execute(m, self.args(), SimpleNamespace(error=lambda x: self.fail(x)))
        rows = [line.split() for line in output.getvalue().splitlines()
                if len(line.split()) == 5 and len(line.split()[0]) == 24]
        # Completed receipts may already exist after an authorised release:
        # a replay must safely preview zero rather than re-enqueue them.
        ids = json.loads(MANIFEST.read_text())["attempt_ids"]
        expected_pending = [ident for ident in ids
                            if not (ROOT / "results/attempts" / (ident + ".json")).exists()]
        self.assertEqual([r[0] for r in rows], expected_pending)
        self.assertIn("no recursive continuation", output.getvalue())
        repo.assert_not_called()
        evaluate.assert_not_called()
        gh.assert_not_called()

    def test_legacy_flags_recursive_or_nonfull_grid_rejected_before_lookup(self):
        for edits in (
            {"auto_continue": True}, {"v10_continuation_approved": True},
            {"v10_third_eight_approved": True}, {"v10_fourth_eight_approved": True},
            {"repeats": 2}, {"exclude_prior_105_completed": False},
            {"configuration": "different"}, {"agents": "goose"},
        ):
            with self.subTest(edits=edits):
                args = self.args()
                vars(args).update(edits)
                with (mock.patch.object(m, "REF", "standalone-public-v10"),
                      mock.patch.object(m, "repo") as repo,
                      mock.patch.object(m, "evaluate") as evaluate):
                    with self.assertRaisesRegex(ValueError, "HOLD: reviewed v10 manifest"):
                        b.execute(m, args, SimpleNamespace(
                            error=lambda message: (_ for _ in ()).throw(ValueError(message))))
                    repo.assert_not_called()
                    evaluate.assert_not_called()

    def test_frozen_digest_matches_reviewed_manifest_bytes(self):
        self.assertEqual(sha256(MANIFEST.read_bytes()).hexdigest(),
                         m.V10_REVIEWED_BATCH_FROZEN_SHA256)

    def test_tampered_manifest_fails_on_dry_run_before_reading_history(self):
        raw = json.loads(MANIFEST.read_text())
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / b.MANIFEST_RELATIVE_PATH
            path.parent.mkdir(parents=True, exist_ok=True)
            # Change only bytes, not identity or candidate IDs.
            path.write_text(json.dumps(raw, sort_keys=True))
            with (mock.patch.object(m, "ROOT", root),
                  mock.patch.object(m, "verified_prior_105_completed_keys") as history):
                with self.assertRaisesRegex(RuntimeError, "frozen manifest digest changed"):
                    b.verify(m, 0, 16, True)
                history.assert_not_called()

    def test_invalid_manifest_tampering_and_size_rejected(self):
        real = json.loads(MANIFEST.read_text())
        prior = self.prior()
        for changes, reason in (
            ({"attempt_ids": [real["attempt_ids"][0]] * 16}, "identity, cohort, or run budget"),
            ({"attempt_ids": real["attempt_ids"][1:] + ["0" * 24]}, "queue slice"),
            ({"accepted_first_passes": 128}, "identity, cohort, or run budget"),
            ({"baseline_commit": "not-a-sha"}, "identity, cohort, or run budget"),
            ({"max_cells_per_run": 32}, "identity, cohort, or run budget"),
            ({"attempt_ids": real["attempt_ids"] * 5}, "identity, cohort, or run budget"),
        ):
            with self.subTest(changes=changes):
                with tempfile.TemporaryDirectory() as d:
                    root = Path(d)
                    path = root / b.MANIFEST_RELATIVE_PATH
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps({**real, **changes}))
                    with (mock.patch.object(m, "ROOT", root),
                          mock.patch.object(m, "V10_REVIEWED_BATCH_FROZEN_SHA256",
                                            sha256(path.read_bytes()).hexdigest()),
                          mock.patch.object(m, "verified_prior_105_completed_keys",
                                            return_value=prior)):
                        with self.assertRaisesRegex(RuntimeError, reason):
                            b.verify(m, 0, 16, True)

    def test_chunk_index_and_count_locked_even_on_dry_run(self):
        for index, maximum in ((-1, 16), (1, 16), (0, 9), (0, 32)):
            with self.subTest(index=index, maximum=maximum):
                with self.assertRaisesRegex(RuntimeError, "chunk index|exactly match"):
                    b.verify(m, index, maximum, True)

    def test_future_sixty_four_cell_manifest_has_four_explicit_chunks(self):
        prior = self.prior()
        available = [(ident, c) for ident, c in
                     m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                             m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                     if m.combination_key(c) not in prior]
        sixty_four = [ident for ident, _ in available[24:88]]
        source = json.loads(MANIFEST.read_text())
        source["attempt_ids"] = sixty_four
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / b.MANIFEST_RELATIVE_PATH
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(source))
            with (mock.patch.object(m, "ROOT", root),
                  mock.patch.object(m, "V10_REVIEWED_BATCH_FROZEN_SHA256",
                                    sha256(path.read_bytes()).hexdigest()),
                  mock.patch.object(m, "verified_prior_105_completed_keys",
                                    return_value=prior),
                  mock.patch.object(m, "verified_v10_first_eight_acceptance",
                                    return_value=m.v10_first_stage_keys(prior)),
                  mock.patch.object(m, "verified_v10_second_eight_acceptance",
                                    return_value=m.v10_next_eight_stage_keys(prior)),
                  mock.patch.object(m, "verified_v10_third_eight_acceptance",
                                    return_value=m.v10_third_eight_stage_keys(prior)),
                  mock.patch.object(b.subprocess, "run",
                                    return_value=SimpleNamespace(returncode=0))):
                first = b.verify(m, 0, 16, True)
                self.assertEqual(first["total"], 64)
                self.assertEqual(first["chunk_count"], 4)
                self.assertEqual([i for i, _ in first["selected"]], sixty_four[:16])
                with self.assertRaisesRegex(RuntimeError, "missing required earlier-chunk receipt"):
                    b.verify(m, 1, 16, True)

    def test_persisted_provider_hold_cannot_be_skipped(self):
        real = json.loads(MANIFEST.read_text())
        target = real["attempt_ids"][0]
        config = next(c for ident, c in
                      m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                              m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
                      if ident == target)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            output = root / "results/attempts" / (target + ".json")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps({
                "attempt_id": target, **config,
                "status": "provider_blocked",
                "failure_categories": ["upstream_transport"],
            }))
            with mock.patch.object(m, "ROOT", root):
                with self.assertRaisesRegex(RuntimeError, "invalid or unresolved persisted receipt"):
                    b._verified_receipt(m, target, config)

    def test_approval_digest_rejects_swapped_manifest(self):
        real = json.loads(MANIFEST.read_text())
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / b.MANIFEST_RELATIVE_PATH
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(real, sort_keys=True))
            with (mock.patch.object(m, "ROOT", root),
                  mock.patch.object(m, "V10_REVIEWED_BATCH_FROZEN_SHA256",
                                    sha256(path.read_bytes()).hexdigest()),
                  mock.patch.object(m, "V10_REVIEWED_BATCH_APPROVED_SHA256",
                                    "f" * 64),
                  mock.patch.object(m, "repo") as repo):
                with self.assertRaisesRegex(RuntimeError, "source release digest"):
                    b.verify(m, 0, 16, False)
                repo.assert_not_called()

    def test_manual_workflow_uses_default_closed_and_fixed_chunk(self):
        gate = GATE.read_text()
        master = MASTER.read_text()
        source = (ROOT / "scripts/matrix110/standalone.py").read_text()
        preflight, dispatch = gate.split("  dispatch:", 1)
        self.assertIn('V10_REVIEWED_BATCH_FROZEN_SHA256 = "', source)
        self.assertIn('V10_REVIEWED_BATCH_APPROVED_SHA256 = "', source)
        self.assertIn("v10_reviewed_batch:", master)
        self.assertIn('V10_REVIEWED_BATCH: ${{ inputs.v10_reviewed_batch }}', master)
        self.assertIn('if [[ "$V10_REVIEWED_BATCH" == "true" ]]', master)
        self.assertIn('! "$MAX_CELLS" =~ ^([1-9]|1[0-6])$', master)
        self.assertIn("authorise_batch:", gate)
        self.assertIn("default: false", gate)
        self.assertIn("github.run_attempt == 1", gate)
        self.assertIn("persist-credentials: false", preflight)
        self.assertIn("--dry-run", preflight)
        self.assertNotIn("gh workflow run", preflight)
        self.assertEqual(dispatch.count("gh workflow run matrix-controller.yml"), 1)
        self.assertIn("github.event_name == 'workflow_dispatch'", dispatch)
        self.assertIn("inputs.authorise_batch == true", dispatch)
        self.assertIn("-f v10_reviewed_batch=true", dispatch)
        self.assertIn("-f auto_continue=false", dispatch)
        self.assertNotIn("NVIDIA_API_KEY", gate)
