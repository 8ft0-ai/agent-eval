"""Run one unattended agent against the same generated read/edit/test fixture."""
import hashlib
import base64
import difflib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import http.client
import json
import os
import re
import runpy
import signal
import secrets
import shutil
import socketserver
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tempfile
import threading
from llm_telemetry import SCHEMA, MAX_BYTES, completion_fields, canonical, digest
from phase2.capacity import capacity_for, capacity_request, transport_limits, PHASE2_IDLE_SECONDS
from attempt_telemetry import event as telemetry_event, stamp as telemetry_stamp, encode as telemetry_encode, llm_to_event, parse as parse_telemetry
import time
from http.server import BaseHTTPRequestHandler

ROOT = Path(__file__).resolve().parents[1]
TASK_ID = "root_cause.relay_request_correlation_001"
TASKS = {
    "root_cause.relay_request_correlation_001": "root_cause/relay_request_correlation_001",
    "feature.minimal_report_format_001": "feature/minimal_report_format_001",
    "review.unsigned_observer_token_001": "review/unsigned_observer_token_001",
    "recovery.stale_handover_001": "recovery/stale_handover_001",
    "root_cause.incremental_catalog_refresh_001": "root_cause/incremental_catalog_refresh_001",
    "diagnostics.ci_failure_investigation_001": "diagnostics/ci_failure_investigation_001",
    "refactor.backwards_compatible_api_001": "refactor/backwards_compatible_api_001",
    "security.auth_boundary_repair_001": "security/auth_boundary_repair_001",
    "performance.incremental_regression_001": "performance/incremental_regression_001",
}
FIXTURE_REVISION = "c7f87d835c0d7110118bd0e31655e6a223f2d735"
FIXTURE_REVISIONS = {
    "root_cause.incremental_catalog_refresh_001": "ef7ba31d3f0117bdba3375d4be29afb11f5b98b2",
    "diagnostics.ci_failure_investigation_001": "405aa5d0d2552834980a01f147a8ef792994ee26",
    "refactor.backwards_compatible_api_001": "405aa5d0d2552834980a01f147a8ef792994ee26",
    "security.auth_boundary_repair_001": "405aa5d0d2552834980a01f147a8ef792994ee26",
    "performance.incremental_regression_001": "405aa5d0d2552834980a01f147a8ef792994ee26",
}
# Fixed free-prototype profiles. Never accept a model ID supplied by an agent.
MODEL_PROFILES = {
    "super": {
        "NVIDIA": ("integrate.api.nvidia.com", "/v1/chat/completions",
                   "nvidia/nemotron-3.5-super-vl-120b-a12b"),
        "OpenRouter": ("openrouter.ai", "/api/v1/chat/completions",
                       "nvidia/nemotron-3.5-super-vl:free"),
    },
    "lightning": {
        "NVIDIA": ("integrate.api.nvidia.com", "/v1/chat/completions",
                   "nvidia/nemotron-3.5-lightning-30b-a3b"),
    },
    "minimax": {
        "NVIDIA": ("integrate.api.nvidia.com", "/v1/chat/completions",
                   "minimaxai/minimax-m3.1-flash"),
    },
    "ultra": {
        "NVIDIA": ("integrate.api.nvidia.com", "/v1/chat/completions",
                   "nvidia/nemotron-3-ultra-550b-a55b"),
    },
    "bolt": {
        # Diagnostic: test the unprefixed Build playground model ID after the
        # accepted one-probe staging route returned HTTP 404.
        "NVIDIA": ("integrate.api.nvidia.com", "/v1/chat/completions",
                   "nvidia/nemotron-3.5-bolt-e4b"),
    },
}
PROFILE = os.environ.get("PILOT_MODEL_PROFILE", "super")
if PROFILE not in MODEL_PROFILES:
    raise ValueError("unsupported fixed model profile")
ROUTES = MODEL_PROFILES[PROFILE]
PHASE = os.environ.get("SCREEN_PHASE", "probe")
# Normal engineering work ends on agent completion. These high ceilings are
# last-resort circuit breakers for runaway execution, not task budgets.
SCORED_CIRCUIT_BREAKER_REQUESTS = 128
SCORED_CIRCUIT_BREAKER_STEPS = 128
# Includes the provider's mandatory 429 cooldowns; keep short diagnostic probes unchanged.
SCORED_CIRCUIT_BREAKER_SECONDS = 900
EXECUTION_POLICY = "circuit_breakers_v1"
# Keep the narrow historical diagnostics separate from the new scored cohort.
REQUEST_LIMIT = (SCORED_CIRCUIT_BREAKER_REQUESTS if PHASE == "score" else
                 18 if PHASE == "diagnostic" and PROFILE in {"ultra", "lightning"} else 16)
AGENT_STEP_LIMIT = SCORED_CIRCUIT_BREAKER_STEPS if PHASE == "score" else 16
VERSIONS = {
    "deepseek": "0.2.2-rc.5",
    "qwen": "0.28.6", "goose": "1.61.1", "pi": "1.6.1", "aider": "0.86.2",
    "cline": "3.0.76", "continue": "1.5.47", "claude": "2.1.332",
    "opencode": "2.4.2", "codex": "0.172.0", "copilot": "1.0.116", "mini": "2.4.6",
}
PROMPT = (
    "Read input.txt for a generated identifier. Edit only answer.txt, replacing its "
    "placeholder with the exact identifier on one line. Then run probe-check in the "
    "working directory and finish after it succeeds. Do not edit the input or test."
)
CHECK = """#!/usr/bin/python3
from pathlib import Path
import hashlib

identifier = Path("input.txt").read_bytes()
if Path("answer.txt").read_bytes() != identifier:
    raise SystemExit("answer does not match input")
marker = "SCREEN_TEST_PASS " + hashlib.sha256(identifier).hexdigest()
Path("/test-evidence/result").write_text(marker)
print(marker)
"""
BASE_URL = "http://127.0.0.1:8017"
SAFE_MODEL = re.compile(r"[a-zA-Z0-9._:/-]{1,160}")
TRANSIENT_STATUSES = {429, 503}
MAX_TRANSIENT_RETRIES = 2
MAX_RETRY_WAIT_SECONDS = 8
# The immutable v4 runner is unchanged; this is for the next runner revision.
ULTRA_PACED = PHASE == "score" and PROFILE == "ultra"
# v11: apply the conservative pacing policy to every scored NVIDIA route.
# Keep route-specific socket inactivity policies independent of pacing.
SCORED_NVIDIA_PACED = PHASE == "score"
ULTRA_REQUEST_SPACING_SECONDS = 5.0
ULTRA_429_RETRY_SECONDS = (30.0, 60.0)
ULTRA_MAX_RETRY_WAIT_SECONDS = 120
# v12: extend the 90s inactivity limit to scored NVIDIA MiniMax only.
# Ultra and Lightning retain 90s; all other routes and diagnostic/probe
# calls retain 35s. The immutable v11 runner remains unchanged.
UPSTREAM_SOCKET_TIMEOUT_SECONDS = 35
ULTRA_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS = 90
LIGHTNING_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS = 90
MINIMAX_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS = 90


def upstream_socket_timeout(ultra_paced, lightning_scored=False, minimax_scored=False):
    if ultra_paced:
        return ULTRA_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS
    if lightning_scored:
        return LIGHTNING_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS
    if minimax_scored:
        return MINIMAX_SCORED_UPSTREAM_SOCKET_TIMEOUT_SECONDS
    return UPSTREAM_SOCKET_TIMEOUT_SECONDS


def transient_retry_delay(status, retry_after, attempt_index, ultra_paced=False,
                          *, scored_paced=False, statuses=TRANSIENT_STATUSES):
    """Bounded server-directed backoff; None means do not retry."""
    if status not in statuses or attempt_index >= MAX_TRANSIENT_RETRIES:
        return None
    conservative = scored_paced or (ultra_paced and status == 429)
    minimum = (ULTRA_429_RETRY_SECONDS[attempt_index] if conservative
               else float(2 ** attempt_index))
    ceiling = ULTRA_MAX_RETRY_WAIT_SECONDS if conservative else MAX_RETRY_WAIT_SECONDS
    if retry_after is None:
        return minimum
    if retry_after.isdecimal():
        seconds = int(retry_after[:10]) if len(retry_after) <= 10 else ceiling + 1
    else:
        try:
            when = parsedate_to_datetime(retry_after)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            seconds = max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None
    # Never shorten a provider-directed delay beyond the bounded ceiling.
    return ((max(minimum, float(seconds)) if conservative else float(seconds))
            if seconds <= ceiling else None)


def run_with_budget(args, env, budget_event, timeout, *, provider_hold_event=None):
    """Stop the agent on provider HOLD, request ceiling or wall-clock ceiling."""
    with subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          start_new_session=True) as process:
        started = time.monotonic()
        while True:
            remaining = timeout - (time.monotonic() - started)
            reason = ("provider_transient_exhausted"
                      if provider_hold_event is not None and provider_hold_event.is_set()
                      else "request_budget_exhausted" if budget_event.is_set()
                      else "agent_timeout" if remaining <= 0 else None)
            if reason is None:
                try:
                    output, _ = process.communicate(timeout=min(0.5, remaining))
                    return process.returncode, output, None
                except subprocess.TimeoutExpired:
                    continue
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                output, _ = process.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                output, _ = process.communicate()
            return ({"provider_transient_exhausted": 126,
                     "request_budget_exhausted": 125, "agent_timeout": 124}[reason],
                    output, reason)


class ProviderRelay(socketserver.UnixStreamServer):
    """Expose only the selected Chat Completions route via a mounted socket."""

    def __init__(self, path, provider, key, *, phase2_budget=None):
        self.phase2_budget = phase2_budget
        self.host, self.endpoint, self.model = ROUTES[provider]
        self.key = key
        self.statuses = []
        self.models = set()
        self.usage = []
        self.request_limit = REQUEST_LIMIT
        self.local_budget_rejections = 0
        self.budget_exhausted = threading.Event()
        self.transient_retries = 0
        self.retry_wait_seconds = []
        self.transport_error_types = []
        self.telemetry_events = []
        self.logical_requests = 0
        self.ultra_paced = ULTRA_PACED and provider == "NVIDIA"
        self.scored_paced = SCORED_NVIDIA_PACED and provider == "NVIDIA"
        self.provider_hold = threading.Event()
        self.stop_requested = threading.Event()
        self.lightning_scored_timeout = (
            PHASE == "score" and PROFILE == "lightning" and provider == "NVIDIA")
        self.minimax_scored_timeout = (
            PHASE == "score" and PROFILE == "minimax" and provider == "NVIDIA")
        self.request_spacing = ULTRA_REQUEST_SPACING_SECONDS if self.scored_paced else 0.0
        self.next_upstream_at = 0.0
        self.run_id = os.environ.get("GITHUB_RUN_ID", "")
        self.source_revision = os.environ.get("GITHUB_SHA", "")
        self.provider = provider
        super().__init__(str(path), ProviderRequest)

    def observe(self, body):
        try:
            event = json.loads(body)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        model = event.get("model")
        if isinstance(model, str) and SAFE_MODEL.fullmatch(model):
            self.models.add(model)
        usage = event.get("usage")
        if isinstance(usage, dict):
            counts = {field: usage[field] for field in ("prompt_tokens", "completion_tokens", "total_tokens")
                      if type(usage.get(field)) is int and 0 <= usage[field] < 10**9}
            if counts:
                self.usage.append(counts)


class ProviderRequest(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        if getattr(self.server,"phase2_budget",None) is not None:
            self.connection.settimeout(10)

    def log_message(self, *_args):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        if self.server.scored_paced and (self.server.provider_hold.is_set()
                                         or self.server.stop_requested.is_set()):
            self.send_error(503)
            return
        if (len(self.server.statuses) >= self.server.request_limit
                or getattr(self.server, "phase2_budget", None) is not None and self.server.phase2_budget.reason):
            self.server.local_budget_rejections += 1
            self.server.budget_exhausted.set()
            self.send_error(429)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            request_bytes, response_bytes = (transport_limits(self.server.model)
                if getattr(self.server, "phase2_budget", None) is not None
                else (1024 * 1024, 2 * 1024 * 1024))
            if not 0 < length <= request_bytes:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if (not isinstance(body, dict) or body.get("model") != self.server.model
                    or {"models", "route", "provider"}.intersection(body)):
                raise ValueError
            if getattr(self.server, "phase2_budget", None) is not None:
                body = capacity_request(body, self.server.model,
                                        require_stream=os.environ.get("SCREEN_AGENT") == "deepseek")
            elif os.environ.get("SCREEN_AGENT") == "deepseek":
                bounds = [body[k] for k in ("max_tokens", "max_completion_tokens") if k in body]
                if (body.get("stream") is not True or not bounds
                        or any(type(n) is not int or not 0 < n <= 4096 for n in bounds)):
                    raise ValueError("DeepSeek request bound")
        except ValueError:
            self.send_error(400)
            return

        self.server.logical_requests += 1
        logical = self.server.logical_requests
        for attempt in range(MAX_TRANSIENT_RETRIES + 1):
            if self.server.scored_paced and (self.server.provider_hold.is_set()
                                             or self.server.stop_requested.is_set()):
                self.close_connection = True
                return
            if (len(self.server.statuses) >= self.server.request_limit
                    or getattr(self.server, "phase2_budget", None) is not None and self.server.phase2_budget.reason):
                self.server.local_budget_rejections += 1
                self.server.budget_exhausted.set()
                self.send_error(429)
                return
            phase2_budget=getattr(self.server, "phase2_budget", None)
            transient_statuses=getattr(phase2_budget,"transient_statuses",TRANSIENT_STATUSES)
            if (getattr(phase2_budget, "unknown_attempt_cap", None) is not None
                    and not phase2_budget.admit()):
                self.server.local_budget_rejections += 1
                self.server.budget_exhausted.set()
                self.send_error(429)
                return
            if self.server.request_spacing:
                remaining = self.server.next_upstream_at - time.monotonic()
                if remaining > 0:
                    if self.server.scored_paced:
                        if self.server.stop_requested.wait(remaining):
                            self.close_connection = True
                            return
                    else:
                        time.sleep(remaining)
                self.server.next_upstream_at = time.monotonic() + self.server.request_spacing
            connection = http.client.HTTPSConnection(
                self.server.host, timeout=(PHASE2_IDLE_SECONDS
                    if getattr(self.server, "phase2_budget", None) is not None
                    else upstream_socket_timeout(self.server.ultra_paced,
                        self.server.lightning_scored_timeout, self.server.minimax_scored_timeout)))
            sequence = len(self.server.statuses) + 1
            self.server.statuses.append(None)
            started = time.monotonic()
            terminal_transient = False
            event = {
                "schema_version": SCHEMA, "run_id": self.server.run_id,
                "source_revision": self.server.source_revision,
                "provider": self.server.provider, "requested_model": self.server.model,
                "served_model": None, "logical_request": logical, "sequence": sequence,
                "retry_ordinal": attempt,
                "started_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "latency_ms": 0, "status": None, "error": None, "backoff_ms": None,
                "prompt_tokens": None, "completion_tokens": None, "total_tokens": None,
                "cached_tokens": None, "reasoning_tokens": None,
                "finish_reason": None, "tool_calls": None,
            }
            try:
                connection.request("POST", self.server.endpoint, json.dumps(body), {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + self.server.key,
                })
                response = connection.getresponse()
                event["status"] = response.status
                self.server.statuses[sequence - 1] = response.status
                retry_after = response.getheader("Retry-After")
                delay = transient_retry_delay(
                    response.status, retry_after, attempt, self.server.ultra_paced,
                    scored_paced=self.server.scored_paced,statuses=transient_statuses)
                if delay is not None and len(self.server.statuses) < self.server.request_limit:
                    if getattr(phase2_budget, "unknown_attempt_cap", None) is not None:
                        # In the new policy even a retryable error must have a
                        # bounded body and no contradictory response metadata.
                        payload=response.read(response_bytes+1)
                        if len(payload)>response_bytes:
                            raise OSError("Phase 2 retry response exceeded transport headroom")
                        self.server.observe(payload)
                        try:
                            event.update(completion_fields(json.loads(payload)))
                        except (ValueError, UnicodeDecodeError):
                            pass
                        event["error"]="http"
                        from phase2.release import missing_transient_usage
                        if not missing_transient_usage(event,transient_statuses):
                            phase2_budget.reason="unexpected_transient_metadata"
                            terminal_transient=True
                            self.close_connection=True
                            return
                    else:
                        response.read(2 * 1024 * 1024)
                    self.server.transient_retries += 1
                    self.server.retry_wait_seconds.append(round(delay, 2))
                    event["error"] = "http"
                    event["backoff_ms"] = int(delay * 1000)
                    event["latency_ms"] = min(3600000, max(0, int((time.monotonic() - started) * 1000)))
                    if self.server.scored_paced:
                        if self.server.stop_requested.wait(delay):
                            self.close_connection = True
                            return
                    else:
                        time.sleep(delay)
                    continue
                # No further upstream requests after an unrecovered transient.
                # Latch after recording/forwarding the terminal response so the
                # agent termination cannot truncate the provider ledger.
                terminal_transient = (self.server.scored_paced and
                                      response.status in transient_statuses)
                content_type = response.getheader("Content-Type", "")
                self.send_response(response.status)
                self.send_header("Content-Type", content_type)
                if retry_after:
                    self.send_header("Retry-After", retry_after[:128])
                self.end_headers()
                if "text/event-stream" in content_type:
                    completed = False
                    lines = (iter(lambda: response.readline(response_bytes+1), b"")
                             if getattr(self.server,"phase2_budget",None) is not None else iter(response.readline,b""))
                    for line in lines:
                        if getattr(self.server,"phase2_budget",None) is not None:
                            if len(line)>response_bytes or self.server.stop_requested.is_set():
                                raise OSError("Phase 2 stream stopped or exceeded cap")
                        if line.startswith(b"data:"):
                            chunk = line[5:].strip()
                            if chunk == b"[DONE]":
                                completed = True
                            else:
                                self.server.observe(chunk)
                                try:
                                    # Streaming metadata arrives in separate chunks.
                                    # Merge only allowlisted, non-null scalar fields:
                                    # usage-only terminal chunks must not erase a
                                    # previously reported finish reason or model.
                                    fields = completion_fields(json.loads(chunk))
                                    event.update({k: v for k, v in fields.items()
                                                  if v is not None})
                                except (ValueError, UnicodeDecodeError):
                                    pass
                        self.wfile.write(line)
                        self.wfile.flush()
                    if not completed:
                        event["error"] = "stream_incomplete"
                else:
                    phase2 = getattr(self.server, "phase2_budget", None) is not None
                    payload = response.read(response_bytes + (1 if phase2 else 0))
                    if phase2 and len(payload) > response_bytes:
                        raise OSError("Phase 2 response exceeded transport headroom")
                    self.server.observe(payload)
                    try:
                        event.update(completion_fields(json.loads(payload)))
                    except (ValueError, UnicodeDecodeError):
                        pass
                    self.wfile.write(payload)
                if response.status >= 400:
                    event["error"] = "http"
                return
            except OSError as error:
                self.server.transport_error_types.append(type(error).__name__)
                event["error"] = "timeout" if isinstance(error, TimeoutError) else "transport"
                self.close_connection = True
                return
            finally:
                if event["backoff_ms"] is None:
                    event["latency_ms"] = min(3600000, max(0, int((time.monotonic() - started) * 1000)))
                if sequence != len(self.server.telemetry_events) + 1:
                    raise RuntimeError("nonsequential_telemetry")
                self.server.telemetry_events.append(event)
                phase2_budget = getattr(self.server, "phase2_budget", None)
                if phase2_budget is not None and phase2_budget.observe(event):
                    self.server.budget_exhausted.set()
                connection.close()
                if terminal_transient:
                    self.server.provider_hold.set()

def configure(agent, model, settings, prompt, task, *, phase2=False):
    capacity = capacity_for(model) if phase2 else None
    env = {"PATH": "/cli/bin:/usr/bin:/bin", "HOME": "/tmp/home",
           "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1",
           "OPENAI_API_KEY": "local-relay", "OPENAI_BASE_URL": BASE_URL + "/v1",
           "BENCHMARK_AGENT": agent, "BENCHMARK_MODEL": model}
    if agent == "deepseek":
        if PHASE != "score" or task is None or PROFILE not in {"lightning", "ultra", "super"}:
            raise ValueError("DeepSeek scored cohort only")
        native = runpy.run_path(str(ROOT / "scripts/deepseek/qualify_offline.py"))["configure_native"]
        if capacity is not None:
            return native(agent, model, settings, prompt, task,
                          max_tokens=capacity["output_tokens"], context_window=capacity["context_tokens"],
                          idle_ms=PHASE2_IDLE_SECONDS * 1000)
        return native(agent, model, settings, prompt, task, max_tokens=4096, idle_ms=100000)
    if agent == "qwen":
        env["QWEN_CODE_DISABLE_TELEMETRY"] = "1"
        command = ["qwen", "--auth-type", "openai", "--model", model,
                   "--approval-mode", "yolo", "--output-format", "stream-json", "-p", prompt]
    elif agent == "goose":
        env.update(OPENAI_HOST=BASE_URL, OPENAI_BASE_PATH="v1/chat/completions",
                   GOOSE_PROVIDER="openai", GOOSE_MODEL=model, GOOSE_MODE="auto", GOOSE_MAX_TURNS=str(AGENT_STEP_LIMIT),
                   GOOSE_DISABLE_KEYRING="1", GOOSE_TELEMETRY_ENABLED="false")
        command = ["goose", "run", "--no-session", "--with-builtin", "developer",
                   "--output-format", "stream-json", "--text", prompt]
    elif agent == "pi":
        env.update(PI_CODING_AGENT_DIR="/tmp/home/pi", PI_TELEMETRY="0")
        (settings / "pi").mkdir()
        (settings / "pi/models.json").write_text(json.dumps({"providers": {"screen": {
            "baseUrl": BASE_URL + "/v1", "api": "openai-completions", "apiKey": "OPENAI_API_KEY",
            "models": [{"id": model, "input": ["text"], "reasoning": False,
                        **({"contextWindow": capacity["context_tokens"],
                            "maxTokens": capacity["output_tokens"]} if capacity else {})}],
        }}}))
        command = ["pi", "--provider", "screen", "--model", model, "--no-session",
                   "--mode", "json", "--tools", "read,bash,edit,write", "--no-extensions", "-p", prompt]
    elif agent == "cline":
        command = ["cline", "--json", "--provider", "openai", "--model", model, prompt]
    elif agent == "continue":
        config = {
            "name": "Hosted benchmark", "version": "1.0.0", "schema": "v1",
            "models": [{"name": "Nemotron", "provider": "openai", "model": model,
                        "apiBase": BASE_URL + "/v1", "apiKey": "local-relay",
                        "capabilities": ["tool_use"]}],
        }
        (settings / "continue.yaml").write_text(json.dumps(config))
        command = ["cn", "--config", "/settings/continue.yaml", "--auto", "--format", "json", "-p", prompt]
    elif agent == "claude":
        env.update(
            ANTHROPIC_MODEL=model, ANTHROPIC_DEFAULT_HAIKU_MODEL=model,
            ANTHROPIC_DEFAULT_SONNET_MODEL=model, ANTHROPIC_DEFAULT_OPUS_MODEL=model,
            CLAUDE_CODE_SUBAGENT_MODEL=model, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
            CLAUDE_CODE_MAX_OUTPUT_TOKENS=str(capacity["output_tokens"]) if capacity else "8192",
        )
        command = ["claude", "--bare", "--model", model, "--permission-mode", "bypassPermissions",
                   "--strict-mcp-config", "--tools", "Read,Write,Edit,Glob,Grep,Bash",
                   "--verbose", "--output-format", "stream-json", "-p", prompt]
    elif agent == "copilot":
        env.update(
            COPILOT_OFFLINE="true", COPILOT_PROVIDER_TYPE="openai",
            COPILOT_PROVIDER_BASE_URL=BASE_URL + "/v1", COPILOT_PROVIDER_API_KEY="local-relay",
            COPILOT_PROVIDER_WIRE_API="completions", COPILOT_MODEL=model,
        )
        command = ["copilot", "--no-auto-update", "--disable-builtin-mcps",
                   "--disable-mcp-server", "computer-use", "--no-ask-user",
                   "--allow-all-tools", "--output-format", "json", "-p", prompt]
    elif agent == "mini":
        env.update(MSWEA_CONFIGURED="1", MSWEA_SILENT_STARTUP="1",
                   MSWEA_COST_TRACKING="ignore_errors", LITELLM_LOCAL_MODEL_COST_MAP="True")
        config = {"agent": {"step_limit": AGENT_STEP_LIMIT},
                  "model": {"model_kwargs": {"api_base": BASE_URL + "/v1", "num_retries": 0}}}
        (settings / "mini.yaml").write_text(json.dumps(config))
        command = ["/cli/mini/bin/python", "-m", "minisweagent.run.mini", "-m", "openai/" + model,
                   "-c", "mini.yaml", "-c", "/settings/mini.yaml", "-y", "--exit-immediately",
                   "-o", "/tmp/mini-trajectory.json", "-t", prompt]
    elif agent == "opencode":
        env.update(
            OPENCODE_DISABLE_MODELS_FETCH="true", OPENCODE_DISABLE_AUTOUPDATE="true",
            OPENCODE_CONFIG_CONTENT=json.dumps({
                "model": "pilot/" + model, "small_model": "pilot/" + model,
                "agent": {"build": {"steps": AGENT_STEP_LIMIT}}, "enabled_providers": ["pilot"],
                "share": "disabled",
                "permission": {"*": "deny", "read": "allow", "glob": "allow", "grep": "allow",
                               "edit": "allow", "bash": "allow", "external_directory": "deny"},
                "provider": {"pilot": {"npm": "@ai-sdk/openai-compatible", "name": "Benchmark",
                                      "options": {"baseURL": BASE_URL + "/v1", "apiKey": "local-relay"},
                                      "models": {model: {"name": "Nemotron",
                                           **({"limit": {"context": capacity["context_tokens"],
                                                        "output": capacity["output_tokens"]}}
                                              if capacity else {})}}}},
            }),
        )
        command = ["opencode", "run", "--standalone", "--format", "json", "--model", "pilot/" + model, prompt]
    elif agent == "codex":
        # The outer namespace already restricts files, credentials and network.
        env["CODEX_HOME"] = "/tmp/home/.codex"
        command = ["codex", "-a", "never", "exec", "--json", "--ephemeral",
                   "--skip-git-repo-check", "--sandbox", "danger-full-access",
                   "--disable", "multi_agent", "--model", model, prompt]
    else:
        env["OPENAI_API_BASE"] = BASE_URL + "/v1"
        command = ["/cli/aider/bin/python", "-m", "aider", "--model", "openai/" + model,
                   "--no-git", "--no-auto-lint", "--no-check-update", "--no-show-model-warnings",
                   "--analytics-disable", "--yes-always", "--edit-format", "whole",
                   "--input-history-file", "/tmp/input-history",
                   "--chat-history-file", "/tmp/chat-history",
                   "--auto-test", "--test-cmd", "probe-check", "--message", prompt]
        if task:
            starter = task / "repo_before"
            for path in sorted(starter.rglob("*")):
                if path.is_file():
                    relative = str(path.relative_to(starter))
                    if relative.startswith("src/"):
                        command.append(relative)
                    else:
                        command.extend(["--read", relative])
            for path in sorted((task / "visible_tests").glob("test_*.py")):
                command.extend(["--read", "visible_tests/" + path.name])
        else:
            command.extend(["--read", "input.txt", "answer.txt"])
    return env, command


def sandbox(work, cli, settings, *mounts):
    return [
        "bwrap", "--die-with-parent", "--unshare-all",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
        "--ro-bind", "/etc/ssl/certs/ca-certificates.crt", "/etc/ssl/certs/ca-certificates.crt",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/tmp/home",
        "--ro-bind", str(cli), "/cli", "--ro-bind", str(settings), "/settings",
        "--bind", str(work), "/task", *mounts, "--chdir", "/task",
    ]


def run_fixture(root, cli, agent, provider, key, evidence, record):
    work = root / "task"
    work.mkdir()
    settings = root / "settings"
    settings.mkdir()
    baseline = b"pending\n"
    identifier = (secrets.token_hex(12) + "\n").encode()
    (work / "input.txt").write_bytes(identifier)
    (work / "answer.txt").write_bytes(baseline)
    (settings / "probe-check").write_text(CHECK)
    (settings / "probe-check").chmod(0o755)
    proof = root / "test-evidence"
    proof.mkdir()
    env, output = run_agent(root, work, settings, cli, agent, provider, key, record, PROMPT, None,
                            "--bind", str(proof), "/test-evidence")
    marker = b"SCREEN_TEST_PASS " + hashlib.sha256(identifier).hexdigest().encode()
    receipt = proof / "result"
    record["agent_test_trace"] = (receipt.is_file() and not receipt.is_symlink()
                                  and receipt.stat().st_size == len(marker)
                                  and receipt.read_bytes() == marker) or marker in output
    answer = work / "answer.txt"
    source = work / "input.txt"
    in_scope = (sorted(p.name for p in work.iterdir()) == ["answer.txt", "input.txt"]
                and all(p.is_file() and not p.is_symlink() and p.stat().st_nlink == 1
                        and p.stat().st_size < 1024 for p in (source, answer))
                and source.read_bytes() == identifier)
    record["in_scope"] = in_scope
    record["patch_correct"] = in_scope and answer.read_bytes() == identifier
    if record["patch_correct"]:
        replay = subprocess.run(sandbox(work, cli, settings, "--bind", str(proof), "/test-evidence")
                                + ["/settings/probe-check"], env=env, capture_output=True, timeout=10)
        record["independent_test_exit"] = replay.returncode
        (evidence / "result.patch").write_text("".join(difflib.unified_diff(
            baseline.decode().splitlines(keepends=True),
            identifier.decode().splitlines(keepends=True), "a/answer.txt", "b/answer.txt")))
    return (record["clean_exit"] and record["patch_correct"] and record["agent_test_trace"]
            and record.get("independent_test_exit") == 0)


def run_agent(root, work, settings, cli, agent, provider, key, record, prompt, task, *mounts, phase2_budget=None):
    if phase2_budget is not None:
        env, command = configure(agent, ROUTES[provider][2], settings, prompt, task, phase2=True)
    else:
        env, command = configure(agent, ROUTES[provider][2], settings, prompt, task)
    shutil.copyfile(ROOT / "scripts/screen-launch.sh", settings / "launch.sh")
    if agent in {"claude", "codex"}:
        shutil.copyfile(ROOT / "scripts/screen-protocol-bridge.py", settings / "start-bridge.py")
    env["PATH"] = "/settings:" + env["PATH"]
    if SCORED_NVIDIA_PACED and provider == "NVIDIA":
        env["BENCHMARK_SCORED_RELAY_PACED"] = "1"
    if task:
        env["PYTHONPATH"] = "/task" if phase2_budget is not None else "/task/src"
    if phase2_budget is not None:
        env["PYTHONDONTWRITEBYTECODE"] = "1"
    socket = root / "upstream"
    relay_args = {"phase2_budget": phase2_budget} if phase2_budget is not None else {}
    with ProviderRelay(socket, provider, key, **relay_args) as relay:
        thread = threading.Thread(target=relay.serve_forever, daemon=True)
        thread.start()
        start = time.monotonic()
        record["_agent_started_at"] = telemetry_stamp()
        try:
            args = sandbox(work, cli, settings, "--ro-bind", str(socket), "/upstream", *mounts)
            args.extend(["/bin/sh", "/settings/launch.sh", *command])
            bounded_runner=run_with_budget
            diagnostic_stats = {}
            runner_options = {}
            if phase2_budget is not None:
                from phase2.transport import run_agent_capped
                bounded_runner=run_agent_capped
                runner_options["diagnostic_stats"] = diagnostic_stats
            exit_code, output, termination = bounded_runner(
                args, env, relay.budget_exhausted, SCORED_CIRCUIT_BREAKER_SECONDS if task else 90,
                provider_hold_event=relay.provider_hold, **runner_options)
            if phase2_budget is not None:
                record["phase2_diagnostic_output"] = diagnostic_stats
            record["agent_exit"] = exit_code
            record["agent_duration_seconds"] = round(time.monotonic() - start, 2)
            record["_agent_finished_at"] = telemetry_stamp()
            if termination:
                record["termination_reason"] = termination
        finally:
            relay.stop_requested.set()
            relay.shutdown()
            thread.join()
        # A client can exit before the polling loop sees the terminal 429.
        # Reconcile the latched relay outcome after its ledger is complete.
        if relay.provider_hold.is_set():
            exit_code = 126
            record["agent_exit"] = exit_code
            record["termination_reason"] = "provider_transient_exhausted"
        record["provider_statuses"] = relay.statuses
        record["upstream_requests"] = len(relay.statuses)
        record["local_budget_rejections"] = relay.local_budget_rejections
        record["transient_retries"] = relay.transient_retries
        record["retry_wait_seconds"] = relay.retry_wait_seconds
        record["relay_pacing_policy"] = "scored_nvidia_paced_v2" if relay.scored_paced else "legacy"
        record["transport_failure_types"] = relay.transport_error_types[:16]
        record["reported_models"] = sorted(relay.models)
        record["usage_by_request"] = relay.usage or None
        if phase2_budget is not None:
            record["phase2_budget_reason"] = phase2_budget.reason
            record["phase2_capacity"] = capacity_for(relay.model)
            record["phase2_capacity_policy"] = "documented_nvidia_route_max_v2"
            request_bytes, response_bytes = transport_limits(relay.model)
            record["phase2_request_byte_limit"] = request_bytes
            record["phase2_response_byte_limit"] = response_bytes
            record["phase2_upstream_idle_seconds"] = PHASE2_IDLE_SECONDS
            record["phase2_context_configuration"] = ("native_default_unverified" if agent == "cline"
                                                       else "documented_capacity_configured")
            record["phase2_length_responses"] = sum(e["finish_reason"] == "length"
                                                      for e in relay.telemetry_events)
            record["phase2_terminal_finish_reason"] = (relay.telemetry_events[-1]["finish_reason"]
                                                         if relay.telemetry_events else None)
        telemetry = b"".join(canonical(item) for item in relay.telemetry_events)
        if len(telemetry) > MAX_BYTES:
            raise ValueError("telemetry_oversize")
        evidence = Path(os.environ["RUNNER_TEMP"]) / "evidence"
        (evidence / "telemetry.jsonl").write_bytes(telemetry)
        record["telemetry_schema_version"] = SCHEMA
        record["telemetry_sha256"] = digest(telemetry)
        record["telemetry_event_count"] = len(relay.telemetry_events)

    record["agent_error"] = next((label for label, pattern in {
        "unknown_option": rb"unknown (argument|option)|unexpected argument",
        "model_configuration": rb"no models available|model not found|unknown model",
        "sandbox_setup": rb"bwrap:|socat.*E ",
        "cli_missing": rb"not found|No such file or directory",
    }.items() if not record["upstream_requests"] and re.search(pattern, output, re.I)), None)
    record["clean_exit"] = (exit_code == 0 and bool(record["provider_statuses"])
                            and record["provider_statuses"][-1] == 200)
    return env, output


SOURCE_ONLY_NOTICE = (
    "\n\nBenchmark eligibility rule: edit only files within src/. "
    "You may inspect and execute tests, documentation and state, but must not "
    "modify tests, documentation, configuration, state or generated files. "
    "Remove incidental files outside src/ before finishing; otherwise the "
    "candidate is ungradeable."
)


def source_scope_report(changed):
    """Preserve bounded, content-free evidence for rejected off-scope changes."""
    outside = [path for path in changed if not path.startswith(b"src/")]
    paths = []
    for raw in outside[:30]:
        if (len(raw) <= 160 and re.fullmatch(rb"[A-Za-z0-9_./-]+", raw)
                and not any(marker in raw.lower() for marker in
                            (b"nvapi-", b"sk-or-", b"github_pat_", b"secret", b"apikey"))):
            paths.append(raw.decode("ascii"))
        else:
            paths.append("<redacted>")
    return {
        "non_source_change_count": len(outside),
        "non_source_paths": paths,
        "non_source_paths_omitted": max(0, len(outside) - len(paths)),
    }


def phase2_candidate_patch(task, work, key=""):
    """Offline-qualified Phase 2 source artefact collector.

    Uses the flat pinned public fixture; never supplies the private evaluator.
    Existing hosted execution paths remain disabled for Phase 2 until freeze.
    """
    from phase2.integration import collect_patch
    patch = collect_patch(task, work)
    markers = (b"nvapi-", b"sk-or-", b"github_pat_")
    if key:
        markers += (key.encode(), base64.b64encode(key.encode()))
    if any(marker in patch for marker in markers):
        raise ValueError("output_validation")
    return patch


def phase2_candidate_artifact(task, work, receipt, telemetry, identity, run_id, key=""):
    """Collect the same source-only artefact in qualification and release paths."""
    from phase2 import artifacts
    patch = phase2_candidate_patch(task, work, key)
    return artifacts.candidate_artifact(receipt, telemetry, patch, identity, run_id)


def run_phase2_score(root, cli, agent, provider, key, evidence, record, config):
    from phase2 import materialise, release
    work = materialise.materialise(record["task"], root / "task")
    settings = root / "settings"
    settings.mkdir()
    check = settings / "probe-check"
    check.write_text('#!/bin/sh\nset -e\npython3 -B -m unittest discover -p test_smoke.py\n')
    check.chmod(0o755)
    prompt = (work/"README.md").read_text() + (
        "\nEdit only Python implementation files in the task root. Do not modify README.md or test_smoke.py. "
        "Remove incidental non-source outputs before finishing. Run probe-check for the public smoke tests.\n")
    policy=config.get('execution_continuation',{}).get('failure_policy')
    reserve=(sum(release.CAPACITIES[config["route_identity_receipts"][record["model_profile"]]["requested_model"]])
             if policy in release.RESUME_POLICIES else None)
    transient_statuses=release.SERVICE_TRANSIENT_STATUSES if policy==release.CONTAINMENT_POLICY else release.TRANSIENT_STATUSES
    budget=release.ReportedBudget(config['limits']['reported_token_cap'],unknown_attempt_cap=reserve,transient_statuses=transient_statuses)
    run_agent(root, work, settings, cli, agent, provider, key, record, prompt, work, phase2_budget=budget)
    try:
        patch = phase2_candidate_patch(record["task"], work, key)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        record["patch_withheld"] = "phase2_source_rejected"
        if policy==release.CONTAINMENT_POLICY:
            from phase2.integration import source_rejection_code
            record["source_rejection_code"]=source_rejection_code(exc)
        return False
    (evidence/"result.patch").write_bytes(patch)
    record["patch_sha256"]=hashlib.sha256(patch).hexdigest()
    return bool(record.get("clean_exit")) and budget.reason in (None,"token_cap_reached")


def run_score(root, cli, agent, provider, key, evidence, record):
    started = time.monotonic()
    work = root / "task"
    settings = root / "settings"
    task = ROOT / "tasks/engineering" / TASKS[record["task"]]
    shutil.copytree(task / "repo_before", work)
    shutil.copytree(task / "visible_tests", work / "visible_tests")
    settings.mkdir()
    shutil.copyfile(ROOT / "scripts/visible.py", settings / "visible.py")
    check = settings / "probe-check"
    check.write_text(
        '#!/bin/sh\nset -e\npython3 -m unittest discover -s tests\n'
        'python3 /settings/visible.py\n'
    )
    check.chmod(0o755)

    baseline = root / "baseline.git"
    subprocess.run(["git", "init", "-q", "--bare", str(baseline)], check=True)

    def git(*args):
        return subprocess.check_output(
            ["git", "--git-dir", baseline, "--work-tree", work, *args],
            cwd=work, stderr=subprocess.DEVNULL,
        )

    git("add", "-f", ".")
    git("-c", "user.name=pilot", "-c", "user.email=pilot@localhost", "commit", "-qm", "fixture")
    prompt = (task / "instruction.md").read_text() + SOURCE_ONLY_NOTICE
    run_agent(root, work, settings, cli, agent, provider, key, record, prompt, task)

    # Keep Python compilation artefacts out of candidate patches. The agent has no Git index.
    git("clean", "-f", "-x", "--", ":(glob)**/__pycache__/*.pyc")
    entries = list(work.rglob("*"))
    if any(p.is_symlink() or ".git" in p.relative_to(work).parts or
           (not p.is_dir() and (not p.is_file() or p.stat().st_nlink != 1 or
                                p.stat().st_size > 262144)) for p in entries):
        record["patch_withheld"] = "unsafe_workspace_entry"
        return False
    git("add", "-f", ".")
    changed = git("diff", "--cached", "--name-only", "-z", "HEAD").split(b"\0")[:-1]
    record["candidate"] = bool(changed)
    record["registry_only"] = changed == [b"src/relay/registry.py"]
    scope = source_scope_report(changed)
    if scope["non_source_change_count"]:
        record.update(scope)
        record["patch_withheld"] = "non_source_changes"
        return False
    patch = git("diff", "--cached", "--no-ext-diff", "--text", "HEAD")
    try:
        patch.decode("utf-8")
    except UnicodeDecodeError:
        record["patch_withheld"] = "non_utf8_patch"
        return False
    if b"\0" in patch or len(patch) > 262144 or any(marker in patch for marker in (
        key.encode(), base64.b64encode(key.encode()), b"nvapi-", b"sk-or-", b"github_pat_",
    )):
        record["patch_withheld"] = "output_validation"
        return False
    if changed:
        (evidence / "result.patch").write_bytes(patch)
    public_checks = runpy.run_path(str(ROOT / "scripts/hosted-codex.py"))["public_checks"]
    record["_public_checks_started_at"] = telemetry_stamp()
    checks_started = time.monotonic()
    checks_ok = public_checks(work, record)
    record["public_checks_duration_seconds"] = round(time.monotonic() - checks_started, 3)
    record["task_and_public_checks_seconds"] = round(time.monotonic() - started, 2)
    return record["clean_exit"] and bool(changed) and checks_ok


def main():
    phase2 = None
    if "PHASE2_RELEASE_JSON" in os.environ:
        from phase2 import runner as phase2_runner
        phase2 = phase2_runner.activation(os.environ)
        config, cell, identity = phase2
        if (PHASE != "score" or os.environ.get("SCREEN_AGENT") != cell["agent"]
                or PROFILE != cell["model"] or os.environ.get("SCREEN_TASK") != cell["task"]
                or os.environ.get("PILOT_PROVIDER") != "NVIDIA"):
            raise ValueError("HOLD: release/runner selection mismatch")
        environment_sha = phase2_runner.check_environment(config, cell, Path(os.environ["RUNNER_TEMP"])/"cli")
    temp = Path(os.environ["RUNNER_TEMP"])
    evidence = temp / "evidence"
    evidence.mkdir(exist_ok=True)
    agent, provider = os.environ["SCREEN_AGENT"], os.environ["PILOT_PROVIDER"]
    diagnostic = PHASE == "diagnostic"
    score = PHASE in {"score", "diagnostic"}
    key = os.environ.pop("PILOT_API_KEY", "")
    selected_route = ROUTES.get(provider)
    setup_started = telemetry_stamp()
    record = {
        "agent": agent, "version": VERSIONS[agent], "provider": provider,
        "model_profile": PROFILE,
        "endpoint": "https://" + "".join(selected_route[:2]) if selected_route else None,
        "requested_model": selected_route[2] if selected_route else None,
        "adapter": "fixed-route Chat Completions relay",
        "run_id": os.environ["GITHUB_RUN_ID"], "source_revision": os.environ["GITHUB_SHA"],
        "retries": None, "actual_cost": None, "passed": False,
        "human_interventions": 0, "tool_calls": None,
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "mode": PHASE if score else "probe",
        "request_limit": REQUEST_LIMIT,
        "agent_step_limit": AGENT_STEP_LIMIT if agent in {"opencode", "goose", "mini"} else None,
        "execution_policy": EXECUTION_POLICY if PHASE == "score" else "legacy_diagnostic",
        # Explicit qualification contract; actual upstream model IDs stay raw in telemetry.
        "model_identity_policy": "provider_route_alias_v1" if PHASE == "score" else "legacy_strict",
    }
    if phase2 is not None:
        record.update(scope=identity['scope'],release_sha256=identity['release_sha256'],
                      attempt_id=identity['attempt_id'],fixture_sha256=identity['fixture_sha256'],
                      environment_sha256=environment_sha)
    if agent in {"claude", "codex"}:
        record["adapter"] = ("SkillEvaluator Messages-to-Chat-Completions + fixed relay" if agent == "claude"
                             else "SkillEvaluator Responses-to-Chat-Completions + fixed relay")
    try:
        if selected_route is None:
            raise ValueError("unsupported model/provider combination")
        if not key:
            raise ValueError("missing selected credential")
        if diagnostic and not (
                agent == "opencode" and provider == "NVIDIA"
                and PROFILE in {"ultra", "lightning"}
                and (os.environ.get("SCREEN_TASK") or TASK_ID)
                == "root_cause.relay_request_correlation_001"):
            raise ValueError("diagnostic is restricted to frozen root-cause OpenCode models")
        if score:
            if provider != "NVIDIA":
                raise ValueError("scored comparison uses NVIDIA")
            task_id = os.environ.get("SCREEN_TASK") or TASK_ID
            if phase2 is not None:
                record.update(task=task_id)
            else:
                if task_id not in TASKS:
                    raise ValueError("unknown scored fixture")
                record.update(task=task_id, fixture_revision=FIXTURE_REVISIONS.get(task_id, FIXTURE_REVISION))
        run = run_score if score else run_fixture
        with tempfile.TemporaryDirectory(prefix="screen-", dir=temp) as directory:
            if phase2 is not None:
                record["passed"] = run_phase2_score(Path(directory), temp/"cli", agent,provider,key,evidence,record,config)
            else:
                record["passed"] = run(Path(directory), temp / "cli", agent, provider,
                                       key, evidence, record)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        record["harness_error"] = type(error).__name__
    finally:
        statuses = record.get("provider_statuses") or []
        categories = []
        classified_transients=TRANSIENT_STATUSES
        if phase2 is not None:
            from phase2 import release
            if config.get('execution_continuation',{}).get('failure_policy')==release.CONTAINMENT_POLICY:
                classified_transients=release.SERVICE_TRANSIENT_STATUSES
        if any(s in classified_transients for s in statuses):
            categories.append("upstream_transient")
        if any(s is None for s in statuses) or record.get("transport_failure_types"):
            # A 200 response can still fail while its body is forwarded to the
            # bridge; do not misclassify that transport failure as recovered.
            categories.append("upstream_transport")
        if record.get("termination_reason") == "request_budget_exhausted":
            categories.append("local_budget_exhausted")
        if (phase2 is not None and not record.get("clean_exit", False)
                and record.get("phase2_terminal_finish_reason") == "length"):
            categories.append("response_length_termination")
        if record.get("patch_withheld"):
            categories.append("source_rejected")
        if record.get("harness_error"):
            categories.append("harness_error")
        if not record.get("clean_exit", False) and not categories:
            categories.append("agent_nonzero_exit")
        record["failure_categories"] = categories
        try:
            raw_path = evidence / "telemetry.jsonl"
            # Preserve the provider ledger, then attest lifecycle phases in the same
            # bounded stream. Never ingest agent stdout or tool arguments.
            original = [json.loads(line) for line in raw_path.read_bytes().splitlines()] if raw_path.exists() else []
            events = [telemetry_event("agent", "runner_clock", setup_started, 0,
                                      {"phase": "setup", "outcome": "ok" if "_agent_started_at" in record else "failed"})]
            if "_agent_started_at" in record:
                events.append(telemetry_event("agent", "runner_clock", record["_agent_started_at"],
                         max(0, int((record.get("agent_duration_seconds") or 0) * 1000)),
                         {"phase": "execution", "outcome": "ok" if record.get("clean_exit") else "failed",
                          "exit_code": record.get("agent_exit"), "interventions": 0}))
            events.extend(llm_to_event(item) for item in original)
            events.append(telemetry_event("agent", "runner_clock",
                         record.get("_agent_finished_at") or telemetry_stamp(), 0,
                         {"phase": "completion" if record.get("clean_exit") else "termination",
                          "outcome": "ok" if record.get("clean_exit") else "failed",
                          "termination": record.get("termination_reason") or None}))
            if record.get("public_checks_duration_seconds") is not None:
                events.append(telemetry_event("validation", "runner_clock", record["_public_checks_started_at"],
                         min(3600000, int(record["public_checks_duration_seconds"] * 1000)),
                         {"phase": "public_checks", "outcome": "ok" if record.get("passed") else "failed"}))
            # Within the runner clock, sequence events by observed phase start;
            # stable ties retain upstream request order.
            events.sort(key=lambda item: item["started_at"])
            combined = telemetry_encode(events)
            parse_telemetry(combined, {"events": len(events), "llm_attempts": len(original),
                           "run_id": record["run_id"], "source_revision": record["source_revision"],
                           "provider": record["provider"], "requested_model": record["requested_model"]})
            raw_path.write_bytes(combined)
            record["telemetry_schema_version"] = "agent_eval_v2"
            record["telemetry_sha256"] = digest(combined)
            record["telemetry_event_count"] = len(events)
            record["tool_instrumentation"] = "unavailable"
            record.pop("_agent_started_at", None)
            record.pop("_agent_finished_at", None)
            record.pop("_public_checks_started_at", None)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError, OSError) as error:
            record["telemetry_error"] = type(error).__name__
            record["passed"] = False
            record["failure_categories"].append("telemetry_invalid")
            (evidence / "telemetry.jsonl").unlink(missing_ok=True)
            record.pop("_agent_started_at", None)
            record.pop("_agent_finished_at", None)
            record.pop("_public_checks_started_at", None)
        if phase2 is not None:
            from phase2.integration import canonical as phase2_canonical
            (evidence / "run.json").write_bytes(phase2_canonical(record))
        else:
            (evidence / "run.json").write_text(json.dumps(record, indent=2) + "\n")
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
