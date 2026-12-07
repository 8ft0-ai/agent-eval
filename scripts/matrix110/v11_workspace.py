"""Attested workspace-eligibility failures: no unsafe output is recovered.

The frozen runner checks workspace entries before staging, patch creation
and public checks. Accept the observed rejection, not a specific filesystem
violation or a score. The benchmarked agent/adapter combination is the unit
of attribution. No runner, sandbox or grader changes.
"""
import json
import re
import subprocess
from pathlib import PurePosixPath

from scripts.matrix110 import v11_nochange as nc
from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10

KNOWN = "b5cbd1097e83453be414504e"
KNOWN_RECEIPT = "1ce2cb8dd87c7b0c45203b0741dba335b1a09304ad21253e309eb7266c2ae491"
KNOWN_ORIGINAL = "aeb33cb1c0a46ec74ad5f8b8d9b31578a22ddd284285943e9bcf975a7c4a01c0"
INCIDENT = "scripts/matrix110/v11_workspace_incident.json"
FIELD = "workspace_rejection_attestation"
REASON = "unsafe_workspace_entry"
ABSENT = ("candidate", "registry_only", "check_exit_codes", "public_checks_duration_seconds",
          "non_source_change_count", "non_source_paths", "non_source_paths_omitted")
NO_OUTPUT = ("grade", "grade_sha256", "patch_sha256", "score", "score_percent",
             "visible_passed", "visible_total", "test_outcomes", nc.FIELD)


def reject(ident, reason):
    raise RuntimeError("HOLD: v11 workspace rejection " + reason + ": " + ident)


def project(receipt, record, raw_hash, *, cohort=reg):
    """Content-free attestation of the original runner branch, not a diagnosis."""
    requests = record.get("requests")
    model = record.get("requested_model")
    if (not isinstance(receipt, dict)
            or record.get("status") != "ungradeable"
            or record.get("reason") != REASON
            or record.get("failure_categories") != ["source_rejected"]
            or receipt.get("failure_categories") != ["source_rejected"]
            or receipt.get("patch_withheld") != REASON
            or record.get("clean_exit") is not True
            or receipt.get("clean_exit") is not True
            or any(type(x.get("agent_exit")) is not int or x["agent_exit"] != 0
                   for x in (receipt, record))
            or receipt.get("passed") is not False
            or any(k in receipt for k in ABSENT)
            or any(record.get(k) is not None for k in ABSENT + NO_OUTPUT)
            or any(receipt.get(k) is not None for k in (
                "harness_error", "telemetry_error", "agent_error", "termination_reason"))
            or record.get("termination_reason") is not None
            or receipt.get("transport_failure_types") != []
            or receipt.get("retry_wait_seconds") != []
            or any(type(receipt.get(k)) is not int or receipt[k] != 0 for k in (
                "human_interventions", "local_budget_rejections", "transient_retries"))
            or receipt.get("provider") != "NVIDIA"
            or receipt.get("mode") != "score"
            or receipt.get("run_attempt") != "1"
            or receipt.get("source_revision") != cohort.RUNNER
            or receipt.get("run_id") != str(record.get("run_id"))
            or receipt.get("agent") != record.get("agent")
            or receipt.get("model_profile") != record.get("model")
            or receipt.get("task") != record.get("task")
            or receipt.get("requested_model") != model
            or receipt.get("reported_models") != [model]
            or receipt.get("model_identity_policy") != record.get("model_identity_policy")
            or receipt.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or type(receipt.get("request_limit")) is not int or receipt["request_limit"] != 128
            or type(requests) is not int or not 1 <= requests <= 128
            or type(receipt.get("upstream_requests")) is not int
            or receipt["upstream_requests"] != requests
            or not nc.exact_statuses(receipt.get("provider_statuses"), requests)
            or not nc.exact_statuses(record.get("provider_statuses"), requests)
            or type(receipt.get("telemetry_event_count")) is not int
            or type(record.get("telemetry_event_count")) is not int
            or receipt.get("telemetry_schema_version") != "agent_eval_v2"
            or receipt.get("telemetry_sha256") != record.get("candidate_telemetry_sha256")
            or receipt.get("telemetry_event_count") != record.get("telemetry_event_count")
            or not isinstance(raw_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", raw_hash)):
        return None
    return {"schema": "v11_workspace_rejection_v1", "original_receipt_sha256": raw_hash,
            "patch_withheld": REASON, "passed": False, "agent_exit": 0, "clean_exit": True,
            "failure_categories": ["source_rejected"], "run_id": receipt["run_id"],
            "source_revision": cohort.RUNNER, "telemetry_sha256": receipt["telemetry_sha256"],
            "telemetry_event_count": receipt["telemetry_event_count"],
            "agent": receipt["agent"], "model_profile": receipt["model_profile"],
            "task": receipt["task"], "requested_model": model, "upstream_requests": requests}


def capture(record, receipt, candidate, grade_artifact, *, cohort=reg):
    if (record.get("configuration") != cohort.CONFIGURATION
            or record.get("status") != "ungradeable" or record.get("reason") != REASON
            or set(candidate) != {"run.json", "telemetry.jsonl"} or grade_artifact):
        return
    try:
        original = json.loads(candidate["run.json"])
        if (json.dumps(original, sort_keys=True) != json.dumps(receipt, sort_keys=True)
                or nc.digest(candidate["telemetry.jsonl"]) != record.get("candidate_telemetry_sha256")
                or record.get("telemetry_sha256") != record.get("candidate_telemetry_sha256")):
            return
        att = project(original, record, nc.digest(candidate["run.json"]), cohort=cohort)
    except (ValueError, TypeError):
        return
    if att is not None:
        record[FIELD] = att


def verify_frozen_fixture(m, task):
    """Prove the immutable initial task contains only safe regular Git blobs.

    The runner copies these trees into a new workspace with shutil.copytree,
    creating independent ordinary files. Git tree modes rule out symlinks,
    submodules and special entries, and sizes enforce the frozen guard cap.
    No candidate bytes, paths or actual rejected workspace are inspected.
    """
    if task not in m.TASKS:
        raise ValueError("unknown frozen task")
    root = "tasks/engineering/" + task.replace(".", "/") + "/"
    prefixes = (root + "repo_before/", root + "visible_tests/")
    proc = subprocess.run(["git", "--no-replace-objects", "ls-tree", "-rlz",
                           reg.RUNNER, "--", *prefixes],
                          cwd=m.ROOT, capture_output=True, timeout=20)
    if proc.returncode or not proc.stdout:
        raise ValueError("frozen fixture unavailable")
    paths, counts = set(), [0, 0]
    for entry in proc.stdout.rstrip(b"\0").split(b"\0"):
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, oid, size = metadata.decode("ascii").split()
        path = raw_path.decode("ascii")
        side = next((i for i, prefix in enumerate(prefixes) if path.startswith(prefix)), None)
        if (side is None or mode not in {"100644", "100755"} or kind != "blob"
                or not re.fullmatch(r"[0-9a-f]{40}", oid)
                or not size.isascii() or not size.isdecimal() or not 0 <= int(size) <= 262144):
            raise ValueError("unsafe frozen fixture")
        relative = path[len(prefixes[side]):]
        parts = PurePosixPath(relative).parts
        if (not parts or relative != "/".join(parts) or any(p in {".git", "..", "."} for p in parts)
                or relative.startswith("/") or (side == 0 and parts[0] == "visible_tests")):
            raise ValueError("unsafe frozen fixture path")
        output = relative if side == 0 else "visible_tests/" + relative
        if output in paths:
            raise ValueError("duplicate frozen fixture path")
        paths.add(output)
        counts[side] += 1
    if not all(counts):
        raise ValueError("incomplete frozen fixture")


def verify(m, ident, config, record, *, cohort=reg):
    nc.verify_publication(m, ident, config, record)
    model = v10.STANDING_MODELS[config["model"]]
    requests, run, baseline = (record.get(k) for k in ("requests", "run_id", "dispatch_baseline"))
    if (record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in config.items())
            or config.get("configuration") != cohort.CONFIGURATION
            or config.get("runner_revision") != cohort.RUNNER
            or record.get("repository") != "8ft0-ai/agent-eval"
            or record.get("protocol") != m.PROTOCOL
            or record.get("status") != "ungradeable" or record.get("reason") != REASON
            or record.get("failure_categories") != ["source_rejected"]
            or record.get("workflow_conclusion") != "failure"
            or record.get("clean_exit") is not True
            or type(record.get("agent_exit")) is not int or record["agent_exit"] != 0
            or record.get("termination_reason") is not None
            or record.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or type(run) is not int or type(baseline) is not int or not 0 <= baseline < run
            or record.get("requested_model") != model or record.get("reported_models") != [model]
            or record.get("model_identity_policy") != m.IDENTITY_POLICY
            or record.get("model_identity_qualification") != "provider_response_exact"
            or m.identity_qualification(cohort.TAG, config["model"], record) != "provider_response_exact"
            or m.provider_hold_reason(record) is not None
            or not nc.exact_statuses(record.get("provider_statuses"), requests)
            or any(record.get(k) is not None for k in ABSENT + NO_OUTPUT)):
        reject(ident, "invalid original scientific receipt")
    m.execution_metadata(record)
    if ident == KNOWN:
        path = m.ROOT / "results/attempts" / (ident + ".json")
        incident = m.ROOT / INCIDENT
        if (nc.digest(path.read_bytes()) != KNOWN_RECEIPT
                or not incident.is_file() or incident.is_symlink()
                or nc.digest(incident.read_bytes()) != KNOWN_ORIGINAL
                or FIELD in record):
            reject(ident, "pinned original incident changed")
        att = project(json.loads(incident.read_bytes()), record, KNOWN_ORIGINAL, cohort=cohort)
    else:
        att = record.get(FIELD)
    if not isinstance(att, dict):
        reject(ident, "missing original workspace attestation")
    original_hash = att.get("original_receipt_sha256")
    expected = {"schema": "v11_workspace_rejection_v1", "original_receipt_sha256": original_hash,
                "patch_withheld": REASON, "passed": False, "agent_exit": 0, "clean_exit": True,
                "failure_categories": ["source_rejected"], "run_id": str(run),
                "source_revision": cohort.RUNNER, "telemetry_sha256": record.get("candidate_telemetry_sha256"),
                "telemetry_event_count": record.get("telemetry_event_count"),
                "agent": config["agent"], "model_profile": config["model"], "task": config["task"],
                "requested_model": model, "upstream_requests": requests}
    if (att != expected or att.get("passed") is not False or att.get("clean_exit") is not True
            or any(type(att.get(k)) is not int for k in ("agent_exit", "telemetry_event_count", "upstream_requests"))
            or not isinstance(original_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", original_hash)):
        reject(ident, "invalid workspace attestation")
    patch = m.ROOT / "results/patches" / (ident + ".patch")
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    sha = record.get("telemetry_sha256")
    if (patch.exists() or patch.is_symlink() or not telemetry.is_file() or telemetry.is_symlink()
            or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
            or record.get("candidate_telemetry_sha256") != sha
            or record.get("telemetry_schema_version") != "agent_eval_v2"
            or type(record.get("telemetry_event_count")) is not int
            or nc.digest(telemetry.read_bytes()) != sha):
        reject(ident, "missing or conflicting evidence")
    events = m.validate_telemetry(telemetry.read_bytes(), {
        "hash": sha, "events": record["telemetry_event_count"], "llm_attempts": requests,
        "run_id": str(run), "source_revision": cohort.RUNNER, "provider": "NVIDIA",
        "requested_model": model})
    agent = [e["data"] for e in events if e["event_type"] == "agent"]
    llm = [e["data"] for e in events if e["event_type"] == "llm"]
    if (any(e["event_type"] not in {"agent", "llm", "tool"} for e in events)
            or [e.get("phase") for e in agent] != ["setup", "execution", "completion"]
            or [e.get("outcome") for e in agent] != ["ok", "ok", "ok"]
            or type(agent[1].get("exit_code")) is not int or agent[1]["exit_code"] != 0
            or type(agent[1].get("interventions")) is not int or agent[1]["interventions"] != 0
            or agent[2].get("termination") is not None or len(llm) != requests
            or any(type(e["status"]) is not int or e["status"] != 200 or e["error"] is not None
                   or e["served_model"] != model or type(e["logical_request"]) is not int
                   or e["logical_request"] != i or type(e["retry_ordinal"]) is not int
                   or e["retry_ordinal"] != 0 or e["backoff_ms"] is not None
                   for i, e in enumerate(llm, 1))):
        reject(ident, "invalid lifecycle or provider evidence")
    try:
        verify_frozen_fixture(m, config["task"])
    except (ValueError, OSError, subprocess.TimeoutExpired):
        reject(ident, "unsafe or unavailable frozen fixture")
    return record
