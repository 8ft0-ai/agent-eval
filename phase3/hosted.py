"""GitHub-hosted one-case transport for the existing free NVIDIA Build route."""
import asyncio
from contextlib import contextmanager
from decimal import Decimal
import json
import os
from pathlib import Path
import signal
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .live import ALIAS, ATTEMPT_SECONDS, MODEL, OUTPUT_LIMIT, Stop, _write_reserved, drive
from .simulator import encode

ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
MAX_REPLY = 65536


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@contextmanager
def _deadline(seconds):
    def expired(*_args):
        raise TimeoutError
    before = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


class Nvidia:
    def __init__(self, key, opener=None):
        self.key = key
        self.opener = opener if opener is not None else build_opener(NoRedirect())
        self.ends = time.monotonic() + ATTEMPT_SECONDS

    async def infer(self, request):
        if (
            request["model"] != MODEL or request["tools"] != [] or request["stream"] is not False
            or request["paid_fallback"] is not False or request["retries"] != 0
            or not 1 <= request["max_output_tokens"] <= OUTPUT_LIMIT
        ):
            raise Stop("unsafe_provider_request")
        payload = {
            "model": MODEL, "messages": request["messages"], "stream": False,
            "max_tokens": request["max_output_tokens"], "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        raw = encode(payload)
        if len(raw) > 24000:
            raise Stop("hosted_request_oversize")
        wire = Request(ENDPOINT, data=raw, headers={
            "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
        }, method="POST")
        seconds = min(45, self.ends - time.monotonic())
        if seconds <= 0:
            raise Stop("hosted_deadline")
        try:
            with _deadline(seconds):
                with self.opener.open(wire, timeout=seconds) as response:
                    content = response.read(MAX_REPLY + 1)
            if len(content) > MAX_REPLY:
                raise Stop("hosted_response_oversize")
            data = json.loads(content, parse_float=Decimal)
        except HTTPError as exc:
            # Never print upstream bodies, headers, tokens or URLs.
            raise Stop({401: "provider_authentication", 403: "provider_authentication",
                        429: "provider_quota"}.get(exc.code, "provider_http_failure")) from None
        except (TimeoutError, URLError, OSError):
            raise Stop("provider_transport_failure") from None
        except (ValueError, RecursionError):
            raise Stop("provider_payload_invalid") from None
        if not isinstance(data, dict) or data.get("model") not in (MODEL, ALIAS):
            raise Stop("provider_model_unverified")
        choices = data.get("choices")
        if type(choices) is not list or len(choices) != 1 or type(choices[0]) is not dict:
            raise Stop("provider_payload_invalid")
        choice = choices[0]
        msg = choice.get("message")
        usage = data.get("usage", {})
        if (type(msg) is not dict or msg.get("role") != "assistant" or type(msg.get("content")) is not str
                or msg.get("tool_calls") not in (None, []) or msg.get("function_call") is not None
                or type(usage) is not dict):
            raise Stop("provider_payload_invalid")
        charge = "absent"
        if "cost" in usage:
            cost = usage["cost"]
            if type(cost) not in (int, Decimal) or (type(cost) is Decimal and not cost.is_finite()) or cost != 0:
                raise Stop("unsafe_charge_evidence")
            charge = "provider_reported_zero"
        return {
            "request_id": request["request_id"], "model": MODEL, "reported_model": data["model"],
            "provider_response_id": data.get("id"), "finish_reason": choice.get("finish_reason"),
            "message": {"role": "assistant", "content": msg["content"]},
            "usage": {"input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens"),
                      "total_tokens": usage.get("total_tokens")}, "charge_evidence": charge,
        }


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv not in ([], ["--recovery"], ["--release"], ["--release-diagnostic"],
                    ["--release-prompt-v2"]):
        return 2
    diagnostic = argv == ["--release-diagnostic"]
    prompt_v2 = argv == ["--release-prompt-v2"]
    case = {(): "closeout", ("--recovery",): "recovery", ("--release",): "release",
            ("--release-diagnostic",): "release", ("--release-prompt-v2",): "release"}[tuple(argv)]
    approval = {"closeout": "single-synthetic-free-only",
                "recovery": "single-synthetic-recovery-free-only",
                "release": "single-synthetic-release-free-only"}[case]
    release_workflow = "phase3-release-decision.yml"
    if diagnostic:
        release_workflow = "phase3-release-diagnostic.yml"
        approval = "single-synthetic-release-diagnostic-free-only"
    if prompt_v2:
        release_workflow = "phase3-release-prompt-v2.yml"
        approval = "single-synthetic-release-prompt-v2-free-only"
    if case == "release" and (
        os.environ.get("GITHUB_WORKFLOW_REF") !=
        f"8ft0-ai/agent-eval/.github/workflows/{release_workflow}@refs/heads/main"
        or os.environ.get("GITHUB_ACTOR") != "8ft0-ai"
        or os.environ.get("GITHUB_TRIGGERING_ACTOR") != "8ft0-ai"
    ):
        return 2
    if case == "recovery" and os.environ.get("GITHUB_WORKFLOW_REF") != (
        "8ft0-ai/agent-eval/.github/workflows/phase3-interrupted-recovery.yml@refs/heads/main"
    ):
        return 2
    # Access to a repository secret alone does not authorize a hosted attempt.
    if (os.environ.get("GITHUB_ACTIONS"), os.environ.get("GITHUB_REPOSITORY"),
        os.environ.get("GITHUB_REF"), os.environ.get("GITHUB_EVENT_NAME"),
        os.environ.get("GITHUB_RUN_ATTEMPT"), os.environ.get("PHASE3_DISPATCH_APPROVAL")) != (
            "true", "8ft0-ai/agent-eval", "refs/heads/main", "workflow_dispatch", "1", approval):
        return 2
    revision = os.environ.get("GITHUB_SHA", "")
    if not revision or revision != os.environ.get("PHASE3_EXPECTED_SHA"):
        return 2
    run_id = os.environ["GITHUB_RUN_ID"]
    if not run_id.isascii() or not run_id.isdecimal() or len(run_id) > 24:
        return 2
    key = os.environ.pop("NVIDIA_API_KEY", "")
    if not key or not key.isascii() or not key.isprintable() or key != key.strip():
        print("Hosted NVIDIA credential unavailable.")
        return 2
    output = Path(os.environ["RUNNER_TEMP"]) / "phase3-evidence" / (case + ".json")
    output.parent.mkdir(mode=0o700, exist_ok=True)
    result = {"schema": "phase3-live-release/v1" if case == "release" else "phase3-live-closeout/v1",
              "case": {"release": "RELEASE-1", "recovery": "RECOVERY-1", "closeout": "CLOSEOUT-1"}[case],
              "scenario": "release" if case == "release" else "recover",
              "run_id": "gha-"+run_id, "hosted_revision": revision, "requested_model": MODEL,
              "status": "started", "issued_requests": 0, "evidence": [], "grade": None, "receipt": None}
    if diagnostic:
        result["purpose"] = "validation_diagnostic_not_baseline"
        result["baseline_run_id"] = "gha-50614931029"
    if prompt_v2:
        result["purpose"] = "release_prompt_v2_qualification"
        result["prompt_version"] = "release-action-v2"
        result["baseline_run_id"] = "gha-50614931029"
        result["diagnostic_run_id"] = "gha-50691910132"
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(encode(result))
        out.flush()
        os.fsync(out.fileno())
    try:
        asyncio.run(drive(Nvidia(key), result["run_id"], result,
                          case=case, release_prompt_v2=prompt_v2))
    except Stop as exc:
        result.update(status="ungraded", reason=str(exc))
    except (OSError, RecursionError, ValueError):
        result.update(status="ungraded", reason="transport_or_protocol_failure")
    _write_reserved(output, result)
    print(json.dumps({k: result[k] for k in ("status", "issued_requests")}))
    return {"pass": 0, "graded_failure": 1}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
