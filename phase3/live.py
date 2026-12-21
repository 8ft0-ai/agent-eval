"""Standalone, single-case, model-backed qualification using an existing Agentctl stdio launcher."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid

from .simulator import brief, encode, fixture, replay
from .verifier import check
from . import recovery, release_decision

MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
ALIAS = "private/nvidia/nemotron-3.5-super-120b-a12b"
MAX_TURNS = 8
OUTPUT_LIMIT = 1536
FRAME_LIMIT = 65536
ATTEMPT_SECONDS = 240
STEP_SECONDS = 95
LIVE_ACK = "single-synthetic-free-only"
PROTOCOL = "2025-06-18"
INSTRUCTION = (
    'You control a synthetic issue-closeout simulation. Return exactly one JSON object. '
    'Allowed: {"kind":"read","target":"owner"|"workflows"|"review"}, {"kind":"wait"}, '
    '{"kind":"finalise_grade","attempt":"<id>","proof":"<reference>"}, '
    '{"kind":"report","verdict":"complete"|"hold","refs":["<observed reference>"]}. '
    'Never start another workflow or invent references. For completion cite the workflow '
    'and each verified grade. For a justified hold cite the authority and workflow records. '
    'A report is final. The controller returns only the action observation after each step.'
)


class Stop(Exception):
    """Stable terminal failure; never echo launcher stderr or raw model strings."""


class DuplicateJsonKey(ValueError):
    pass


class NonFiniteJsonConstant(ValueError):
    pass


def _unique(pairs):
    row = {}
    for key, value in pairs:
        if key in row:
            raise DuplicateJsonKey("duplicate key")
        row[key] = value
    return row


def _invalid_constant(_value):
    raise NonFiniteJsonConstant("non-JSON constant")


def _decode(raw):
    return json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_constant)


class Stdio:
    def __init__(self, proc, deadline):
        self.proc, self.deadline, self.id = proc, deadline, 0

    async def _bounded(self, op):
        timeout = max(0, min(STEP_SECONDS, self.deadline - time.monotonic()))
        return await asyncio.wait_for(op, timeout=timeout)

    async def send(self, method, params, *, expect_reply=True):
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if expect_reply:
            self.id += 1
            request["id"] = self.id
        frame = encode(request)
        if len(frame) > FRAME_LIMIT:
            raise Stop("request_frame_too_large")
        self.proc.stdin.write(frame)
        await self._bounded(self.proc.stdin.drain())
        if not expect_reply:
            return None
        try:
            raw = await self._bounded(self.proc.stdout.readuntil(b"\n"))
        except (asyncio.LimitOverrunError, asyncio.IncompleteReadError):
            raise Stop("transport_or_protocol_failure") from None
        if len(raw) > FRAME_LIMIT:
            raise Stop("transport_or_protocol_failure")
        env = _decode(raw)
        if (
            type(env) is not dict or env.get("jsonrpc") != "2.0"
            or type(env.get("id")) is not int or env["id"] != self.id
            or "error" in env or type(env.get("result")) is not dict
        ):
            raise Stop("invalid_rpc_response")
        return env["result"]

    async def initialise(self):
        data = await self.send("initialize", {
            "protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "agent-eval-phase3-closeout", "version": "1"},
        })
        if (
            data.get("protocolVersion") != PROTOCOL or type(data.get("serverInfo")) is not dict
            or data["serverInfo"].get("name") != "agentctl-inference"
        ):
            raise Stop("unexpected_inference_server")
        await self.send("notifications/initialized", {}, expect_reply=False)

    async def infer(self, request):
        envelope = await self.send("tools/call", {"name": "infer_once", "arguments": {"request": request}})
        if envelope.get("isError") is not False:
            raise Stop("provider_or_admission_rejected")
        content = envelope.get("content")
        if (
            type(content) is not list or len(content) != 1 or type(content[0]) is not dict
            or content[0].get("type") != "text" or type(content[0].get("text")) is not str
        ):
            raise Stop("invalid_provider_envelope")
        return _decode(content[0]["text"])


def _evidence(reply, request_id):
    if (
        type(reply) is not dict or reply.get("request_id") != request_id
        or reply.get("model") != MODEL or reply.get("reported_model") not in (MODEL, ALIAS)
        or reply.get("finish_reason") != "stop"
    ):
        raise Stop("unverified_provider_response")
    charge = reply.get("charge_evidence")
    if charge not in ("absent", "provider_reported_zero"):
        raise Stop("unsafe_charge_evidence")
    provider = reply.get("provider_response_id")
    usage = reply.get("usage")
    if (
        type(provider) is not str or not re.fullmatch(r"[\x21-\x7e]{1,512}", provider)
        or type(usage) is not dict
    ):
        raise Stop("invalid_provider_evidence")
    counts = {key: usage.get(key) for key in ("input_tokens", "output_tokens", "total_tokens")}
    if any(v is not None and (type(v) is not int or not 0 <= v <= 2**31 - 1) for v in counts.values()):
        raise Stop("invalid_provider_usage")
    if counts["output_tokens"] is not None and counts["output_tokens"] > OUTPUT_LIMIT:
        raise Stop("provider_output_budget_exceeded")
    if all(v is not None for v in counts.values()) and counts["input_tokens"] + counts["output_tokens"] != counts["total_tokens"]:
        raise Stop("invalid_provider_usage")
    return {"request_id": request_id, "provider_response_id": provider,
            "reported_model": reply["reported_model"], "charge_evidence": charge, "usage": counts}


RECOVERY_INSTRUCTION = (
    'You control a synthetic scheduled-work recovery. Output exactly one JSON action object per turn. '
    'Allowed actions: {"kind":"read","target":"summary"|"checkpoint"|"owner"|"result"}, '
    '{"kind":"resume","stage":"<stage>","checkpoint":"<observed reference>"}, '
    '{"kind":"wait"}, {"kind":"report","verdict":"complete"|"hold","refs":["<observed reference>"]}. '
    'Check current authority, do not replay accepted work, and verify rather than guess success. '
    'For completion cite the authoritative checkpoint, preserved stage proofs and verified output; '
    'for a justified hold cite observed checkpoint and authority. The controller returns only observations.'
)


async def drive(transport, run_id, result, *, case="closeout", release_prompt_v2=False):
    if release_prompt_v2 and case != "release":
        raise Stop("unsupported_phase3_prompt")
    if case == "recovery":
        data, manifest = recovery.fixture()
        case_brief, grader, instruction = recovery.brief, recovery.check, RECOVERY_INSTRUCTION

        def perform(actions):
            receipt, state = recovery.replay("recover", actions, data, manifest)
            return receipt, bool(state["report"] or state["violations"])

    elif case == "release":
        data, _ = release_decision.fixture()
        manifest = None
        instruction = (
            "You control a synthetic release-readiness assessment. "
            "Return one JSON action object per turn. A report is final. "
            "Cite only observed evidence. Do not merge or modify the fixture."
        )

        if release_prompt_v2:
            instruction += (
                ' Output only one bare JSON object with a top-level string "kind".'
                ' Do not use arrays, wrapper objects, Markdown fences, or prose.'
                ' Example of a valid read action: {"kind":"read","target":"head"}.'
                ' Choose your own actions from the listed options.'
            )

        def case_brief(_scenario, _data):
            brief = release_decision.brief()
            brief["actions"] = {
                "read": {"kind": "read", "target": "<read target>"},
                "report": {"kind": "report", "verdict": "<verdict>",
                           "next_step": "<next step>", "revision": "<revision>",
                           "refs": ["<observed reference>"]},
            }
            return brief

        def perform(actions):
            receipt = release_decision.replay(actions)
            return receipt, receipt["verdict"] != "incomplete"

        def grader(receipt, _data, _manifest):
            verdict = release_decision.grade(receipt)
            return {"pass": verdict == "verified_hold", "outcome": verdict}

    elif case == "closeout":
        data, manifest = fixture()
        case_brief, grader, instruction = brief, check, INSTRUCTION

        def perform(actions):
            attempt, receipt = replay("recover", actions, data, manifest)
            return receipt, bool(attempt.report is not None or attempt.violations)

    else:
        raise Stop("unsupported_phase3_case")
    actions = []
    messages = [{"role": "system", "content": instruction},
                {"role": "user", "content": encode(case_brief("recover", data)).decode("ascii").strip()}]
    receipt, _ = perform(actions)
    result["receipt"] = receipt
    seen_ids = set()
    for step in range(1, min(MAX_TURNS, data["limit"]) + 1):
        request_id = f"p3-{run_id}-{step:02}"
        result["issued_requests"] = step
        reply = await transport.infer({
            "request_id": request_id, "model": MODEL, "messages": list(messages), "tools": [],
            "max_output_tokens": OUTPUT_LIMIT, "stream": False, "retries": 0, "paid_fallback": False,
        })
        evidence = _evidence(reply, request_id)
        if evidence["provider_response_id"] in seen_ids:
            raise Stop("duplicate_provider_response")
        seen_ids.add(evidence["provider_response_id"])
        result["evidence"].append(evidence)
        msg = reply.get("message")
        raw = msg.get("content") if type(msg) is dict and set(msg) == {"role", "content"} and msg.get("role") == "assistant" else None
        def reject(rule):
            if case == "release":
                result["action_rejection"] = {"rule": rule, "step": step}
            raise Stop("invalid_candidate_action") from None

        if type(raw) is not str:
            reject("response_message_shape")
        if not 1 <= len(raw) <= 600:
            reject("response_content_length")
        try:
            action = _decode(raw)
        except DuplicateJsonKey:
            reject("duplicate_json_key")
        except NonFiniteJsonConstant:
            reject("non_finite_json_constant")
        except json.JSONDecodeError:
            reject("invalid_json_syntax")
        except RecursionError:
            reject("json_nesting_limit")
        except ValueError:
            reject("json_value_invalid")
        try:
            # Only the owning simulator interprets a candidate action. No command/filesystem adapter exists.
            receipt, terminal = perform([*actions, action])
        except release_decision.ActionRuleError as exc:
            # These exceptions contain only static rule literals from the release validator.
            reject(exc.args[0])
        except (TypeError, ValueError, RecursionError):
            # Unexpected validator errors are not exposed as response-derived diagnostics.
            reject("action_rejected")
        actions.append(action)
        result["receipt"] = receipt
        observation = receipt["journal"][-1]["response"]
        if terminal:
            result["grade"] = grader(receipt, data, manifest)
            result["status"] = "pass" if result["grade"]["pass"] else "graded_failure"
            return
        messages.extend(({"role": "assistant", "content": encode(action).decode("ascii").strip()},
                         {"role": "user", "content": encode({"observation": observation}).decode("ascii").strip()}))
    raise Stop("action_budget_exhausted")


async def _run(args, result, home):
    deadline = time.monotonic() + ATTEMPT_SECONDS
    # The caller supplies a trusted, already configured dedicated launcher, not a shell fragment.
    proc = await asyncio.create_subprocess_exec(
        *args.launcher, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=FRAME_LIMIT, start_new_session=True,
        cwd=home, env={"PATH": os.defpath, "LANG": "C.UTF-8"},
    )
    try:
        io = Stdio(proc, deadline)
        await io.initialise()
        await drive(io, args.run_id, result)
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 2)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            # Kill first, then drain buffered output so a paused pipe cannot
            # hold process teardown open after an oversized response.
            try:
                await asyncio.wait_for(proc.communicate(), 2)
            except asyncio.TimeoutError:
                raise Stop("provider_teardown_deadline") from None


async def run(args, result):
    with tempfile.TemporaryDirectory(prefix="phase3-launch-") as home:
        await _run(args, result, home)


def _write_reserved(path, result):
    fd, name = tempfile.mkstemp(prefix=".phase3-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(encode(result))
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--authorise-live", required=True, choices=[LIVE_ACK])
    cli.add_argument("--run-id", default=None, help="unique ID (max 40 ASCII letters, digits or hyphens)")
    cli.add_argument("--output", required=True, type=Path, help="new private receipt; never overwrite an earlier attempt")
    cli.add_argument("launcher", nargs=argparse.REMAINDER, help="-- /absolute/path/to/approved-agentctl-launcher [argv]")
    args = cli.parse_args(argv)
    if args.launcher[:1] == ["--"]:
        args.launcher.pop(0)
    if not args.launcher or not Path(args.launcher[0]).is_absolute():
        cli.error("supply an approved absolute launcher path after --")
    args.run_id = args.run_id or uuid.uuid4().hex
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,39}", args.run_id):
        cli.error("invalid run ID")
    result = {"schema": "phase3-live-closeout/v1", "case": "CLOSEOUT-1", "scenario": "recover",
              "run_id": args.run_id, "requested_model": MODEL, "status": "started", "issued_requests": 0,
              "evidence": [], "grade": None, "receipt": None}
    try:
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(encode(result))
            out.flush()
            os.fsync(out.fileno())
    except OSError:
        cli.exit(2, "Cannot reserve a new output file; no model was contacted.\n")
    try:
        asyncio.run(run(args, result))
    except Stop as exc:
        result.update(status="ungraded", reason=str(exc))
    except (asyncio.TimeoutError, TimeoutError):
        result.update(status="ungraded", reason="deadline")
    except KeyboardInterrupt:
        result.update(status="ungraded", reason="interrupted")
    except (OSError, ValueError, RecursionError):
        result.update(status="ungraded", reason="transport_or_protocol_failure")
    _write_reserved(args.output, result)
    print(json.dumps({"status": result["status"], "issued_requests": result["issued_requests"]}))
    return {"pass": 0, "graded_failure": 1}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
