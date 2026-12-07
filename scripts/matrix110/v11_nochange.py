"""Verified no-change outcomes are scientific dispositions, never scores."""
from hashlib import sha256
import json
import re
import subprocess

from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10

KNOWN = "3c266384a41652271d419f98"
KNOWN_RECEIPT = "1c344eb07744fdf80219441ae90d2faab8b8a71eb7713f876e55e0abac13880d"
KNOWN_ORIGINAL = "9649fb49078f01f043f5df99f1160b8c3f0988d82c12db3231d8acba225dce84"
INCIDENT = "scripts/matrix110/v11_nochange_incident.json"
# Only the pre-upgrade nonzero incident needs an external original receipt.
# Future outcomes are captured directly at their first terminal publication.
KNOWN_NONZERO = "fe32d8d73665b6a5510f8f99"
KNOWN_NONZERO_RECEIPT = "51927cd8d892605ef445a336893b17aeb9941191a8d5df3c602000f7472cf4b4"
KNOWN_NONZERO_ORIGINAL = "89925b884c477697585eda4841a7c9a4021422d7cb0c74e55d66215cba11f285"
NONZERO_INCIDENT = "scripts/matrix110/v11_nochange_nonzero_incident.json"
# Pre-upgrade route-alias incident; original runner evidence only.
KNOWN_ALIAS = "e88d8d0a4b496fe843a1e15c"
KNOWN_ALIAS_RECEIPT = "df0188419cd56372cd228063f4fce47fbfeb3b7df01296b48e4bc9a35b91b45d"
KNOWN_ALIAS_ORIGINAL = "36c8884a2533d2c326cef944927eab14ecda615e9f5883ac15f45a70b0168a48"
ALIAS_INCIDENT = "scripts/matrix110/v11_nochange_alias_incident.json"
FIELD = "no_change_attestation"
# All cells after the incident use the new publication contract. Checking
# other terminal classifications too prevents deleting an attestation to
# bypass its verifier.
FIRST_FUTURE_INDEX = 20


def reject(ident, reason):
    raise RuntimeError("HOLD: v11 no-change " + reason + ": " + ident)


def digest(raw):
    return sha256(raw).hexdigest()


def exact_statuses(value, requests):
    return (type(requests) is int and 1 <= requests <= 128
            and isinstance(value, list) and len(value) == requests
            and all(type(status) is int and status == 200 for status in value))


def verify_publication(m, ident, config, record):
    """Bind to the original terminal blob in trusted full first-parent history.

    The existing controller publishes intent, running and terminal commits.
    Do not accept a later rewrite, even if all digests are recomputed or the
    attestation is removed. This trusts the authorised, non-rewritten main
    history, not a self-supplied digest in the current receipt.
    """
    relative = "results/attempts/" + ident + ".json"
    path = m.ROOT / relative

    def git(*args):
        result = subprocess.run(["git", "--no-replace-objects", *args],
                                cwd=m.ROOT, capture_output=True, timeout=30)
        if result.returncode:
            reject(ident, "terminal publication history unavailable")
        return result.stdout

    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        reject(ident, "full terminal publication history required")
    history = git("log", "--first-parent", "--full-history", "--format=%H",
                  "HEAD", "--", relative).decode("ascii").splitlines()
    if len(history) != 3:
        reject(ident, "terminal publication history changed")
    blobs = [git("show", commit + ":" + relative) for commit in reversed(history)]
    if (not path.is_file() or path.is_symlink() or path.read_bytes() != blobs[-1]
            or json.dumps(record, sort_keys=True, separators=(",", ":"))
            != json.dumps(json.loads(blobs[-1]), sort_keys=True, separators=(",", ":"))):
        reject(ident, "terminal publication receipt changed")
    intent, running = (json.loads(raw) for raw in blobs[:2])
    if (intent.get("status") != "dispatch_intent" or "run_id" in intent
            or running.get("status") != "running"
            or type(running.get("run_id")) is not int
            or running["run_id"] != record.get("run_id")
            or any(x.get("attempt_id") != ident
                   or any(x.get(k) != v for k, v in config.items())
                   or type(x.get("dispatch_baseline")) is not int
                   or x["dispatch_baseline"] != record.get("dispatch_baseline")
                   or FIELD in x or "workspace_rejection_attestation" in x
                   for x in (intent, running))):
        reject(ident, "invalid terminal publication lifecycle")


def exit_contract(record):
    """Only normal exit 0 or ordinary exit 1, never signal/budget exits."""
    code = record.get("agent_exit")
    if (type(code) is not int or code not in (0, 1)
            or record.get("clean_exit") is not (code == 0)
            or record.get("failure_categories") != ([] if code == 0 else ["agent_nonzero_exit"])
            or record.get("termination_reason") is not None):
        return None
    return code


def attestation_exit_fields(code):
    # Preserve every existing v1 clean-exit attestation byte-for-byte.
    return ({"schema": "v11_no_change_v1"} if code == 0 else
            {"schema": "v11_no_change_v2", "agent_exit": 1, "clean_exit": False,
             "failure_categories": ["agent_nonzero_exit"]})


def identity_fields(record, *, cohort=reg):
    """Apply the existing frozen route policy, not a new alias matcher."""
    from scripts.matrix110 import standalone as m
    qualification = m.identity_qualification(cohort.TAG, record.get("model"), record)
    if (record.get("requested_model") != v10.STANDING_MODELS.get(record.get("model"))
            or record.get("model_identity_policy") != m.IDENTITY_POLICY
            or record.get("model_identity_qualification") != qualification):
        return None
    if qualification == "provider_response_exact":
        return {}
    if qualification == "provider_route_alias_checkpoint_unverified":
        return {"schema": "v11_no_change_route_alias_v1",
                "model_identity_qualification": qualification,
                "reported_models": record["reported_models"]}
    return None


def project(receipt, record, raw_hash, *, cohort=reg):
    """Validate original runner attestation, retain only content-free facts."""
    model = record.get("requested_model")
    requests = record.get("requests")
    checks = receipt.get("check_exit_codes")
    code = exit_contract(record)
    identity = identity_fields(record, cohort=cohort)
    if (identity is None or code is None or exit_contract(receipt) != code
            or receipt.get("candidate") is not False
            or receipt.get("registry_only") is not False
            or receipt.get("passed") is not False
            or not isinstance(checks, dict) or set(checks) != {"unit", "visible"}
            or any(type(x) is not int or x not in (0, 1) for x in checks.values())
            or 1 not in checks.values()
            or any(receipt.get(k) is not None for k in (
                "patch_withheld", "harness_error", "telemetry_error", "agent_error",
                "termination_reason"))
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
            or receipt.get("reported_models") != record.get("reported_models")
            or receipt.get("model_identity_policy") != record.get("model_identity_policy")
            or receipt.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or type(receipt.get("request_limit")) is not int or receipt["request_limit"] != 128
            or type(requests) is not int or not 1 <= requests <= 128
            or type(receipt.get("upstream_requests")) is not int
            or receipt["upstream_requests"] != requests
            or not exact_statuses(receipt.get("provider_statuses"), requests)
            or not exact_statuses(record.get("provider_statuses"), requests)
            or type(receipt.get("telemetry_event_count")) is not int
            or type(record.get("telemetry_event_count")) is not int
            or receipt.get("telemetry_schema_version") != "agent_eval_v2"
            or receipt.get("telemetry_sha256") != record.get("candidate_telemetry_sha256")
            or receipt.get("telemetry_event_count") != record.get("telemetry_event_count")
            or not isinstance(raw_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", raw_hash)):
        return None
    # Never retain arbitrary diagnostic strings, source, response text or credentials.
    return {**attestation_exit_fields(code), **identity, "original_receipt_sha256": raw_hash,
            "candidate": False, "registry_only": False, "passed": False,
            "check_exit_codes": checks, "run_id": receipt["run_id"],
            "source_revision": cohort.RUNNER,
            "telemetry_sha256": receipt["telemetry_sha256"],
            "telemetry_event_count": receipt["telemetry_event_count"],
            "agent": receipt["agent"], "model_profile": receipt["model_profile"],
            "task": receipt["task"], "requested_model": model,
            "upstream_requests": requests}


def capture(record, receipt, candidate, grade_artifact, *, cohort=reg):
    """Called after candidate provenance and telemetry validation, before save."""
    if (record.get("configuration") != cohort.CONFIGURATION
            or record.get("status") != "ungradeable"
            or record.get("reason") != "no_public_grade"
            or set(candidate) != {"run.json", "telemetry.jsonl"} or grade_artifact):
        return
    # Bind the projected fields to the actual candidate bytes rather than a
    # caller-supplied replacement object, and exclude absent/corrupt evidence.
    try:
        original = json.loads(candidate["run.json"])
        if (json.dumps(original, sort_keys=True) != json.dumps(receipt, sort_keys=True)
                or digest(candidate["telemetry.jsonl"]) != record.get("candidate_telemetry_sha256")
                or record.get("telemetry_sha256") != record.get("candidate_telemetry_sha256")):
            return
    except (ValueError, TypeError):
        return
    attestation = project(original, record, digest(candidate["run.json"]), cohort=cohort)
    if attestation is not None:
        record[FIELD] = attestation


def verify(m, ident, config, record, *, cohort=reg):
    model = v10.STANDING_MODELS[config["model"]]
    requests = record.get("requests")
    run, baseline = record.get("run_id"), record.get("dispatch_baseline")
    code = exit_contract(record)
    identity = identity_fields(record, cohort=cohort)
    if (identity is None or code is None or record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in config.items())
            or config.get("configuration") != cohort.CONFIGURATION
            or config.get("runner_revision") != cohort.RUNNER
            or record.get("repository") != "8ft0-ai/agent-eval"
            or record.get("protocol") != m.PROTOCOL
            or record.get("status") != "ungradeable"
            or record.get("reason") != "no_public_grade"
            or record.get("workflow_conclusion") != "failure"
            or record.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or type(run) is not int or type(baseline) is not int or not 0 <= baseline < run
            or record.get("requested_model") != model
            or m.provider_hold_reason(record) is not None
            or type(requests) is not int or not 1 <= requests <= 128
            or not exact_statuses(record.get("provider_statuses"), requests)
            or any(record.get(k) is not None for k in (
                "grade", "grade_sha256", "patch_sha256", "score", "score_percent",
                "visible_passed", "visible_total", "test_outcomes", "non_source_change_count",
                "non_source_paths", "non_source_paths_omitted"))):
        reject(ident, "invalid scientific receipt")
    m.execution_metadata(record)
    if ident == KNOWN:
        path = m.ROOT / "results/attempts" / (ident + ".json")
        incident = m.ROOT / INCIDENT
        if (digest(path.read_bytes()) != KNOWN_RECEIPT
                or not incident.is_file() or incident.is_symlink()
                or digest(incident.read_bytes()) != KNOWN_ORIGINAL):
            reject(ident, "pinned incident changed")
        att = project(json.loads(incident.read_bytes()), record, KNOWN_ORIGINAL, cohort=cohort)
    else:
        verify_publication(m, ident, config, record)
        if ident == KNOWN_NONZERO:
            path = m.ROOT / "results/attempts" / (ident + ".json")
            incident = m.ROOT / NONZERO_INCIDENT
            if (digest(path.read_bytes()) != KNOWN_NONZERO_RECEIPT
                    or not incident.is_file() or incident.is_symlink()
                    or digest(incident.read_bytes()) != KNOWN_NONZERO_ORIGINAL):
                reject(ident, "pinned nonzero incident changed")
            att = project(json.loads(incident.read_bytes()), record, KNOWN_NONZERO_ORIGINAL, cohort=cohort)
        elif ident == KNOWN_ALIAS:
            path = m.ROOT / "results/attempts" / (ident + ".json")
            incident = m.ROOT / ALIAS_INCIDENT
            if (digest(path.read_bytes()) != KNOWN_ALIAS_RECEIPT
                    or not incident.is_file() or incident.is_symlink()
                    or digest(incident.read_bytes()) != KNOWN_ALIAS_ORIGINAL):
                reject(ident, "pinned alias incident changed")
            att = project(json.loads(incident.read_bytes()), record, KNOWN_ALIAS_ORIGINAL, cohort=cohort)
        else:
            att = record.get(FIELD)
    if not isinstance(att, dict):
        reject(ident, "missing original no-change attestation")
    checks = att.get("check_exit_codes")
    original_hash = att.get("original_receipt_sha256")
    expected_att = {**attestation_exit_fields(code), **identity, "original_receipt_sha256": original_hash,
            "candidate": False, "registry_only": False, "passed": False,
            "check_exit_codes": checks, "run_id": str(run), "source_revision": cohort.RUNNER,
            "telemetry_sha256": record.get("candidate_telemetry_sha256"),
            "telemetry_event_count": record.get("telemetry_event_count"),
            "agent": config["agent"], "model_profile": config["model"],
            "task": config["task"], "requested_model": model, "upstream_requests": requests}
    if (att != expected_att
            or any(att.get(k) is not False for k in ("candidate", "registry_only", "passed"))
            or (code == 1 and (type(att.get("agent_exit")) is not int
                               or att.get("clean_exit") is not False))
            or type(att.get("telemetry_event_count")) is not int
            or type(att.get("upstream_requests")) is not int
            or not isinstance(original_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", original_hash)
            or not isinstance(checks, dict) or set(checks) != {"unit", "visible"}
            or any(type(x) is not int or x not in (0, 1) for x in checks.values())
            or 1 not in checks.values()):
        reject(ident, "invalid no-change attestation")
    patch = m.ROOT / "results/patches" / (ident + ".patch")
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    sha = record.get("telemetry_sha256")
    if (patch.exists() or patch.is_symlink()
            or not telemetry.is_file() or telemetry.is_symlink()
            or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
            or record.get("candidate_telemetry_sha256") != sha
            or record.get("telemetry_schema_version") != "agent_eval_v2"
            or type(record.get("telemetry_event_count")) is not int
            or digest(telemetry.read_bytes()) != sha):
        reject(ident, "missing or conflicting telemetry")
    events = m.validate_telemetry(telemetry.read_bytes(), {
        "hash": sha, "events": record["telemetry_event_count"], "llm_attempts": requests,
        "run_id": str(run), "source_revision": cohort.RUNNER,
        "provider": "NVIDIA", "requested_model": model})
    agent = [e["data"] for e in events if e["event_type"] == "agent"]
    validation = [e["data"] for e in events if e["event_type"] == "validation"]
    llm = [e["data"] for e in events if e["event_type"] == "llm"]
    outcome = "ok" if code == 0 else "failed"
    phase = "completion" if code == 0 else "termination"
    if (any(e["event_type"] in {"code_change", "grader"} for e in events)
            or [e.get("phase") for e in agent] != ["setup", "execution", phase]
            or [e.get("outcome") for e in agent] != ["ok", outcome, outcome]
            or type(agent[1].get("exit_code")) is not int or agent[1]["exit_code"] != code
            or type(agent[1].get("interventions")) is not int or agent[1]["interventions"] != 0
            or agent[2].get("termination") is not None
            or validation != [{"phase": "public_checks", "outcome": "failed"}]
            or any(e["status"] != 200 or e["error"] is not None or e["served_model"] != record["reported_models"][0]
                   or e["logical_request"] != i or e["retry_ordinal"] != 0
                   or e["backoff_ms"] is not None for i,e in enumerate(llm,1))):
        reject(ident, "invalid lifecycle or provider evidence")
    return record
