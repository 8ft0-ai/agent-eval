"""Offline v11 registration and qualification checks; no hosted requests."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock
from hashlib import sha256
import json
import os
import tempfile

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v11_registration as reg
from scripts import qualify_v11_routes as qualify

ROOT = Path(__file__).resolve().parents[1]

class RegistrationTests(TestCase):
    def test_frozen_pending_grid(self):
        # The normal CI checkout is shallow; real full-history validation is
        # separately exercised by the registration preflight.
        with mock.patch.object(reg.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            pending = reg.frozen_queue()
        self.assertEqual(len(pending), 288)
        self.assertEqual(pending[0][0], "732a034a4abfd2087e1249cb")
        self.assertEqual(sha256(("\n".join(i for i, _ in pending)+"\n").encode()).hexdigest(),
                         reg.QUEUE_SHA256)
        self.assertFalse(any(c["model"] == "ultra" for _, c in pending))
        self.assertEqual(len({m.combination_key(c) for _, c in pending}), 288)

    def test_v11_provider_hold_metadata_is_version_specific(self):
        receipt = {"source_revision": reg.RUNNER, "agent_exit": 126,
                   "clean_exit": False, "termination_reason": "provider_transient_exhausted"}
        self.assertEqual(m.execution_metadata(receipt)["agent_exit"], 126)
        for changed in ({"source_revision": m.V10_RUNNER_REVISION},
                        {"agent_exit": 125}, {"clean_exit": True}):
            with self.subTest(changed=changed):
                with self.assertRaises(RuntimeError):
                    m.execution_metadata({**receipt, **changed})
        record = {**receipt, "runner_revision": reg.RUNNER, "status": "graded",
                  "provider_statuses": [200, 429, 429, 429],
                  "failure_categories": ["upstream_transient"]}
        self.assertEqual(m.provider_hold_reason(record), "upstream_transient_exhausted")
        self.assertIsNone(m.provider_hold_reason({**record, "runner_revision": m.V10_RUNNER_REVISION}))

class QualificationTests(TestCase):
    def event(self, profile, index=0, status=200, served=None):
        from scripts.llm_telemetry import FIELDS, SCHEMA
        requested = qualify.STANDING_MODELS[profile]
        event = dict.fromkeys(FIELDS)
        event.update(schema_version=SCHEMA, run_id="123", source_revision=reg.RUNNER,
                     provider="NVIDIA", requested_model=requested,
                     served_model=(served or requested) if status == 200 else None,
                     logical_request=1, sequence=index+1, retry_ordinal=index,
                     started_at="2026-12-02T00:00:00.000Z", latency_ms=1,
                     status=status, error=None if status == 200 else "http",
                     backoff_ms=None if status == 200 else 30000)
        return event

    def test_all_routes_and_alias_are_qualified_only_with_valid_ledger(self):
        for profile in m.MODELS:
            with self.subTest(profile=profile):
                self.assertEqual(qualify.verify_route(profile, [self.event(profile)], "123"),
                                 "provider_response_exact")
        self.assertEqual(qualify.verify_route("super", [
            self.event("super", served=m.SUPER_SERVED_ALIAS)], "123"),
            "provider_route_alias_checkpoint_unverified")
        events = [self.event("lightning", 0, 429), self.event("lightning", 1, 503),
                  self.event("lightning", 2)]
        self.assertEqual(qualify.verify_route("lightning", events, "123"), "provider_response_exact")
        for invalid in (
            [], events[:-1], events+[self.event("lightning", 3)],
            [{**events[0], "source_revision": m.V10_RUNNER_REVISION}, *events[1:]],
            [events[0], {**events[1], "logical_request": 2}, events[2]],
            [self.event("lightning", served="other")],
            [{**self.event("lightning"), "error": "transport"}],
        ):
            with self.subTest(invalid=len(invalid)):
                with self.assertRaises((RuntimeError, ValueError)):
                    qualify.verify_route("lightning", invalid, "123")

    def test_default_off_and_first_attempt_gate(self):
        enabled = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
                   "V11_QUALIFICATION_AUTHORISED": "true", "GITHUB_RUN_ID": "123",
                   "PILOT_API_KEY": "synthetic"}
        for changes in ({"V11_QUALIFICATION_AUTHORISED": "false"},
                        {"GITHUB_EVENT_NAME": "push"}, {"GITHUB_REF": "refs/heads/other"},
                        {"GITHUB_RUN_ATTEMPT": "2"}):
            with mock.patch.dict(os.environ, {**enabled, **changes}, clear=True):
                with mock.patch.object(qualify, "probe") as probe:
                    with self.assertRaisesRegex(RuntimeError, "explicit first-attempt"):
                        qualify.run(ROOT, ROOT / "must-not-exist")
                    probe.assert_not_called()

    def test_serial_qualification_stops_on_first_unrecovered_route(self):
        enabled = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
                   "V11_QUALIFICATION_AUTHORISED": "true", "GITHUB_RUN_ID": "123",
                   "PILOT_API_KEY": "synthetic"}
        with (tempfile.TemporaryDirectory() as directory,
              mock.patch.dict(os.environ, enabled, clear=True),
              mock.patch.object(qualify.subprocess, "check_output", return_value=reg.RUNNER+"\n"),
              mock.patch.object(qualify.subprocess, "run", return_value=SimpleNamespace(returncode=0)),
              mock.patch.object(qualify.time, "sleep"),
              mock.patch.object(qualify, "probe", side_effect=[
                  [self.event("ultra")], [self.event("lightning", 0, 429)]]) as probe):
            output = Path(directory) / "evidence"
            with self.assertRaisesRegex(RuntimeError, "unrecovered"):
                qualify.run(ROOT, output)
            self.assertEqual(probe.call_count, 2)
            self.assertEqual(json.loads((output/"ultra.json").read_text())["status"], "qualified")
            self.assertEqual(json.loads((output/"lightning.json").read_text())["status"], "HOLD")
            self.assertFalse((output/"bolt.json").exists())

    def test_qualification_workflow_has_no_scoring_or_push_trigger(self):
        workflow = (ROOT / ".github/workflows/v11-route-qualification.yml").read_text()
        for text in ("workflow_dispatch:", "default: false", "github.run_attempt == 1",
                     "group: standalone-master", reg.RUNNER, "contents: read"):
            self.assertIn(text, workflow)
        for text in ("  push:", "gh workflow run", "actions: write", "--publish"):
            self.assertNotIn(text, workflow)
