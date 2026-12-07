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
                self.assertEqual(qualify.verify_route(profile, [self.event(profile)], "123", qualify.STANDING_MODELS[profile]),
                                 "provider_response_exact")
        self.assertEqual(qualify.verify_route("super", [
            self.event("super", served=m.SUPER_SERVED_ALIAS)], "123", m.SUPER_SERVED_ALIAS),
            "provider_route_alias_checkpoint_unverified")
        events = [self.event("lightning", 0, 429), self.event("lightning", 1, 503),
                  self.event("lightning", 2)]
        self.assertEqual(qualify.verify_route("lightning", events, "123", qualify.STANDING_MODELS["lightning"]), "provider_response_exact")
        for invalid in (
            [], events[:-1], events+[self.event("lightning", 3)],
            [{**events[0], "source_revision": m.V10_RUNNER_REVISION}, *events[1:]],
            [events[0], {**events[1], "logical_request": 2}, events[2]],
            [self.event("lightning", served="other")],
            [{**self.event("lightning"), "error": "transport"}],
        ):
            with self.subTest(invalid=len(invalid)):
                with self.assertRaises((RuntimeError, ValueError)):
                    qualify.verify_route("lightning", invalid, "123", qualify.STANDING_MODELS["lightning"])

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
                  ([self.event("ultra")], qualify.STANDING_MODELS["ultra"]),
                  ([self.event("lightning", 0, 429)], None)]) as probe):
            output = Path(directory) / "evidence"
            with self.assertRaisesRegex(RuntimeError, "unrecovered"):
                qualify.run(ROOT, output)
            self.assertEqual(probe.call_count, 2)
            self.assertEqual(json.loads((output/"ultra.json").read_text())["status"], "qualified")
            self.assertEqual(json.loads((output/"lightning.json").read_text())["status"], "HOLD")
            self.assertFalse((output/"bolt.json").exists())

    def test_minimax_capacity_is_bounded_and_stops_on_failure(self):
        enabled = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
                   "V11_QUALIFICATION_AUTHORISED": "true", "GITHUB_RUN_ID": "123",
                   "PILOT_API_KEY": "synthetic"}
        profile = "minimax"
        model = qualify.STANDING_MODELS[profile]
        success = ([self.event(profile)], model)
        failure = ([self.event(profile, status=429)], None)
        for complete in (True, False):
            with (self.subTest(complete=complete), tempfile.TemporaryDirectory() as directory,
                  mock.patch.dict(os.environ, enabled, clear=True),
                  mock.patch.object(qualify.subprocess, "check_output", return_value=reg.RUNNER+"\n"),
                  mock.patch.object(qualify.subprocess, "run", return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(qualify.time, "sleep") as sleep,
                  mock.patch.object(qualify, "probe", side_effect=[success]*12 if complete
                                    else [success]*7+[failure]) as probe):
                output = Path(directory)/"evidence"
                if complete:
                    qualify.run(ROOT, output, minimax_capacity=True)
                else:
                    with self.assertRaises(RuntimeError):
                        qualify.run(ROOT, output, minimax_capacity=True)
                count = 12 if complete else 8
                self.assertEqual(probe.call_count, count)
                self.assertEqual(sleep.call_count, count-1)
                self.assertTrue(all(c.args[1] == profile for c in probe.call_args_list))
                self.assertTrue(all(c.kwargs["prompt"] == "Reply with OK."
                                    for c in probe.call_args_list[:6]))
                self.assertTrue(all(len(c.kwargs["prompt"]) > 1000
                                    for c in probe.call_args_list[6:]))
                self.assertEqual(len(list(output.glob("*.json"))), count)
                self.assertEqual(len(list(output.glob("*.jsonl"))), count)
                for i in range(1, count+1):
                    label = f"minimax-{i:02}"
                    summary = json.loads((output/(label+".json")).read_text())
                    self.assertEqual(summary["status"], "HOLD" if not complete and i == count else "qualified")
                    self.assertEqual(summary["telemetry_sha256"],
                                     sha256((output/(label+".jsonl")).read_bytes()).hexdigest())

    def test_v12_qualification_pins_revision_and_preserves_v11_default(self):
        enabled = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
                   "V11_QUALIFICATION_AUTHORISED": "true", "GITHUB_RUN_ID": "123",
                   "PILOT_API_KEY": "synthetic"}
        revision = "c"*40
        model = qualify.STANDING_MODELS["minimax"]
        event = {**self.event("minimax"), "source_revision": revision}
        for capacity, pin, tag, head, accepted in (
            (True, revision, revision, revision, True),
            (False, revision, revision, revision, False),
            (True, "bad", revision, revision, False),
            (True, reg.RUNNER, reg.RUNNER, reg.RUNNER, False),
            (True, revision, "d"*40, revision, False),
            (True, revision, revision, "d"*40, False),
        ):
            with (self.subTest(capacity=capacity, pin=pin, tag=tag, head=head),
                  tempfile.TemporaryDirectory() as directory,
                  mock.patch.dict(os.environ, enabled, clear=True),
                  mock.patch.object(qualify.subprocess, "check_output", side_effect=[tag+"\n",head+"\n"]),
                  mock.patch.object(qualify.subprocess, "run", return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(qualify.time, "sleep"),
                  mock.patch.object(qualify, "probe", return_value=([event], model)) as probe):
                output = Path(directory)/"evidence"
                if accepted:
                    qualify.run(ROOT, output, minimax_capacity=capacity, v12_revision=pin)
                    self.assertEqual(probe.call_count, 12)
                    self.assertTrue(all(c.kwargs["runner_revision"] == revision for c in probe.call_args_list))
                    self.assertEqual(json.loads((output/"minimax-01.json").read_text())["runner_revision"], revision)
                else:
                    with self.assertRaises(RuntimeError):
                        qualify.run(ROOT, output, minimax_capacity=capacity, v12_revision=pin)
                    probe.assert_not_called()
        with self.assertRaises(RuntimeError):
            qualify.verify_route("minimax", [event], "123", model)
        self.assertEqual(qualify.verify_route("minimax", [event], "123", model, revision),
                         "provider_response_exact")

    def completion(self, profile, **changes):
        return {"model": qualify.STANDING_MODELS[profile],
                "choices": [{"finish_reason": "stop",
                             "message": {"role": "assistant", "content": "any text"}}],
                **changes}

    def test_completion_validation_rejects_error_or_missing_choices(self):
        profile = "lightning"
        model = qualify.STANDING_MODELS[profile]
        valid = self.completion(profile)
        self.assertEqual(qualify.completion_model(profile, 200, json.dumps(valid).encode()), model)
        reasoning_only = self.completion(profile, choices=[{
            "finish_reason": "length", "message": {"role": "assistant",
            "content": None, "reasoning_content": "some reasoning"}}])
        self.assertEqual(qualify.completion_model(profile, 200, json.dumps(reasoning_only).encode()), model)
        self.assertEqual(qualify.completion_model("super", 200, json.dumps(
            self.completion("super", model=m.SUPER_SERVED_ALIAS)).encode()), m.SUPER_SERVED_ALIAS)
        for payload in (
            {"model": model, "error": {"message": "synthetic private marker"}},
            {**valid, "error": {"message": "failure despite choices"}},
            {"model": model}, {**valid, "choices": []},
            {**valid, "choices": [{"finish_reason": "stop"}]},
            {**valid, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": ""}}]},
            {**valid, "choices": [{"finish_reason": "stop", "message": {"role": "user", "content": "x"}}]},
            {**valid, "model": "unknown-model"}, {**valid, "choices": "bad"},
            {**valid, "choices": [{"finish_reason": "content_filter", "message": {"role": "assistant", "content": "x"}}]},
        ):
            with self.subTest(payload=payload):
                self.assertIsNone(qualify.completion_model(profile, 200, json.dumps(payload).encode()))
        for raw in (b"", b"{", b"[]", b"\xff", b'{"model":NaN}',
                    json.dumps(valid).encode() + b" " * qualify.MAX_COMPLETION_BYTES,
                    ('{"model":"' + model + '","model":"' + model + '","choices":[]}').encode()):
            with self.subTest(size=len(raw)):
                self.assertIsNone(qualify.completion_model(profile, 200, raw))
        self.assertIsNone(qualify.completion_model(profile, 429, json.dumps(valid).encode()))
        with self.assertRaisesRegex(RuntimeError, "completion envelope"):
            qualify.verify_route(profile, [self.event(profile)], "123", None)
        with self.assertRaisesRegex(RuntimeError, "completion envelope"):
            qualify.verify_route("super", [self.event("super")], "123", m.SUPER_SERVED_ALIAS)

    def test_real_frozen_relay_rejects_http_200_error_envelope_offline(self):
        # Real Unix-domain relay and HTTP forwarding; only upstream HTTPS is
        # replaced. No actual credential or network provider is used.
        profile = "lightning"
        payloads = [
            json.dumps({"model": qualify.STANDING_MODELS[profile],
                        "error": {"message": "synthetic private marker"}}).encode(),
            json.dumps(self.completion(profile)).encode(),
        ]
        for payload, expected in zip(payloads, [None, qualify.STANDING_MODELS[profile]]):
            with self.subTest(expected=expected):
                class Response:
                    status = 200
                    def getheader(self, key, default=None):
                        return "application/json" if key == "Content-Type" else default
                    def read(self, limit):
                        return payload[:limit]
                class Connection:
                    def __init__(self, *args, **kwargs):
                        pass
                    def request(self, *args, **kwargs):
                        pass
                    def getresponse(self):
                        return Response()
                    def close(self):
                        pass
                with (mock.patch.dict(os.environ, {}, clear=False),
                      mock.patch.object(qualify.http.client, "HTTPSConnection", Connection)):
                    events, validated = qualify.probe(ROOT, profile, "synthetic", "123")
                self.assertEqual(len(events), 1)
                self.assertEqual(events[0]["status"], 200)
                self.assertEqual(events[0]["served_model"], qualify.STANDING_MODELS[profile])
                self.assertEqual(validated, expected)
                if expected is None:
                    with self.assertRaisesRegex(RuntimeError, "completion envelope"):
                        qualify.verify_route(profile, events, "123", validated)
                else:
                    self.assertEqual(qualify.verify_route(profile, events, "123", validated),
                                     "provider_response_exact")

    def test_artifacts_never_retain_unapproved_model_or_malformed_metadata(self):
        enabled = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
                   "V11_QUALIFICATION_AUTHORISED": "true", "GITHUB_RUN_ID": "123",
                   "PILOT_API_KEY": "synthetic"}
        marker = "synthetic-private-marker-not-an-approved-model"
        profile = "ultra"
        for events, validated, expected_rejection in (
            ([self.event(profile, served=marker)], None, "unapproved_model_metadata"),
            ([{**self.event(profile), "started_at": marker + "Z"}], None, "invalid_ledger"),
            ([{**self.event(profile), "extra": marker}], None, "invalid_ledger"),
            ([self.event(profile)], None, "route_or_completion_unqualified"),
        ):
            with (self.subTest(rejection=expected_rejection),
                  tempfile.TemporaryDirectory() as directory,
                  mock.patch.dict(os.environ, enabled, clear=True),
                  mock.patch.object(qualify.subprocess, "check_output", return_value=reg.RUNNER+"\n"),
                  mock.patch.object(qualify.subprocess, "run", return_value=SimpleNamespace(returncode=0)),
                  mock.patch.object(qualify, "probe", return_value=(events, validated)) as probe):
                output = Path(directory) / "evidence"
                with self.assertRaises(RuntimeError):
                    qualify.run(ROOT, output)
                probe.assert_called_once()
                raw = (output / "ultra.jsonl").read_bytes()
                summary_raw = (output / "ultra.json").read_bytes()
                self.assertNotIn(marker.encode(), raw + summary_raw)
                summary = json.loads(summary_raw)
                self.assertEqual(summary["status"], "HOLD")
                self.assertEqual(summary["rejection"], expected_rejection)
                self.assertEqual(summary["telemetry_sha256"], sha256(raw).hexdigest())
                if expected_rejection == "unapproved_model_metadata":
                    self.assertIsNone(json.loads(raw)["served_model"])
                    self.assertTrue(summary["unapproved_model_metadata_redacted"])
                if expected_rejection == "invalid_ledger":
                    self.assertEqual(raw, b"")

    def test_qualification_workflow_has_no_scoring_or_push_trigger(self):
        workflow = (ROOT / ".github/workflows/v11-route-qualification.yml").read_text()
        for text in ("workflow_dispatch:", "default: false", "github.run_attempt == 1",
                     "group: standalone-master", reg.RUNNER, "contents: read"):
            self.assertIn(text, workflow)
        for text in ("  push:", "gh workflow run", "actions: write", "--publish"):
            self.assertNotIn(text, workflow)
