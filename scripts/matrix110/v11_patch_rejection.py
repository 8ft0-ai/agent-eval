"""Evidence-bound disposition for the independently adjudicated Aider incident.

Pure byte inspection only: never apply a patch, execute candidate code, award
a score, or waive the independently published grader decision.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts.matrix110 import v11_nochange as nc

KNOWN = "b82700f230ec8b137e06c302"
KNOWN_RECEIPT = "fd6994cdd9bea9f6ae0b1a0f7c626f3895e901ab108f1b93f3999bcc78b41028"
# Reproducing a parser rejection does not prove agent fault. The sole
# authorised incident also independently violates its task output contract.
# Every future patch rejection requires separate scientific adjudication.
REASONS = frozenset({"mismatched_patch_file"})
MAX_PATCH = 256 * 1024


def reject(ident, reason):
    raise RuntimeError("HOLD: v11 scientific patch rejection " + reason + ": " + ident)


def digest(raw):
    return sha256(raw).hexdigest()


def prevalidation_reason(raw):
    """Mirror the ordered pure prefix of frozen grade_inside.grade().

    The encoding/header checks are retained to avoid skipping an earlier
    rejection, but their outcomes are not in the accepted reason set.
    """
    if not raw or len(raw) > MAX_PATCH or b'\0' in raw:
        return "invalid_patch_size_or_encoding"
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        return "invalid_utf8"
    if not text.startswith("diff --git "):
        return "invalid_patch_header"
    paths = re.findall(r'^diff --git a/(\S+) b/(\S+)$', text, re.M)
    if not paths or len(paths) > 30:
        return "invalid_patch_paths"
    if any(a != b or not re.fullmatch(r'src/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+', a)
           for a, b in paths):
        return "non_source_patch"
    if any(line.startswith(("rename ", "copy ", "GIT binary patch", "Binary files ",
                            "old mode ", "new mode "))
           or (line.startswith(("new file mode ", "deleted file mode "))
               and not line.endswith("100644")) for line in text.splitlines()):
        return "unsafe_patch_operation"
    changed = {a for a, _ in paths}
    for line in text.splitlines():
        if line.startswith(("--- ", "+++ ")):
            target = line[4:]
            if target != "/dev/null" and (
                    not target.startswith(("a/", "b/")) or target[2:] not in changed):
                return "mismatched_patch_file"
    return None


def valid_utc_timestamp(value):
    # Match the frozen grader's UTC ISO 8601 millisecond format, then validate
    # calendar/time semantics rather than trusting a trailing Z.
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z", value):
        return False
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00").tzinfo == timezone.utc
    except ValueError:
        return False


def verify(m, ident, config, record):
    """Accept only the original ungradeable result and independently match
    its deterministic rejection; publication history is checked on entry.
    """
    if ident != KNOWN:
        reject(ident, "scientific attribution not independently established")
    path = m.ROOT / "results/attempts" / (ident + ".json")
    if digest(path.read_bytes()) != KNOWN_RECEIPT:
        reject(ident, "pinned incident receipt changed")
    nc.verify_publication(m, ident, config, record)
    model = v10.STANDING_MODELS[config["model"]]
    requests = record.get("requests")
    run, baseline = record.get("run_id"), record.get("dispatch_baseline")
    reason = record.get("reason")
    grade = record.get("grade")
    if (record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in config.items())
            or config.get("configuration") != reg.CONFIGURATION
            or config.get("runner_revision") != reg.RUNNER
            or record.get("repository") != "8ft0-ai/agent-eval"
            or record.get("protocol") != m.PROTOCOL
            or record.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or record.get("status") != "ungradeable"
            or reason not in REASONS
            or record.get("failure_categories") != []
            or record.get("workflow_conclusion") != "failure"
            or record.get("clean_exit") is not True
            or type(record.get("agent_exit")) is not int or record["agent_exit"] != 0
            or record.get("termination_reason") is not None
            or type(run) is not int or type(baseline) is not int or not 0 <= baseline < run
            or record.get("requested_model") != model
            or record.get("reported_models") != [model]
            or record.get("model_identity_policy") != m.IDENTITY_POLICY
            or record.get("model_identity_qualification") != "provider_response_exact"
            or m.identity_qualification(reg.TAG, config["model"], record) != "provider_response_exact"
            or m.provider_hold_reason(record) is not None
            or not nc.exact_statuses(record.get("provider_statuses"), requests)
            or any(record.get(k) is not None for k in (
                "score", "score_percent", "visible_passed", "visible_total", "test_outcomes",
                "non_source_change_count", "non_source_paths", "non_source_paths_omitted",
                nc.FIELD))
            or not isinstance(grade, dict)
            or set(grade) != {"protocol", "status", "task", "reason",
                              "grader_started_at", "grader_elapsed_ms"}
            or grade.get("status") != "ungradeable" or grade.get("reason") != reason
            or not valid_utc_timestamp(grade.get("grader_started_at"))
            or type(grade.get("grader_elapsed_ms")) is not int or grade["grader_elapsed_ms"] < 0):
        reject(ident, "invalid scientific rejection receipt")
    m.execution_metadata(record)
    if m.verified_public_grade(grade, config["task"], record.get("patch_sha256")) != "ungradeable":
        reject(ident, "invalid independent grade")
    # public_grade.py serializes these exact fields in canonical form.
    grade_raw = (json.dumps(grade, indent=2, sort_keys=True) + "\n").encode()
    if digest(grade_raw) != record.get("grade_sha256"):
        reject(ident, "original grade digest mismatch")
    patch = m.ROOT / "results/patches" / (ident + ".patch")
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    if (not patch.is_file() or patch.is_symlink() or not telemetry.is_file()
            or telemetry.is_symlink() or patch.stat().st_size > MAX_PATCH
            or record.get("telemetry_schema_version") != "agent_eval_v2"
            or type(record.get("telemetry_event_count")) is not int):
        reject(ident, "missing or unsafe evidence")
    raw = patch.read_bytes()
    if digest(raw) != record.get("patch_sha256") or prevalidation_reason(raw) != reason:
        reject(ident, "patch digest or frozen rejection mismatch")
    ledger = telemetry.read_bytes()
    sha = digest(ledger)
    if sha != record.get("telemetry_sha256"):
        reject(ident, "telemetry digest mismatch")
    events = m.validate_telemetry(ledger, {
        "hash": sha, "events": record["telemetry_event_count"], "llm_attempts": requests,
        "run_id": str(run), "source_revision": reg.RUNNER, "provider": "NVIDIA",
        "requested_model": model})
    source = [e for e in events if e["event_type"] not in {"code_change", "grader"}]
    if digest(m.telemetry_encode(source)) != record.get("candidate_telemetry_sha256"):
        reject(ident, "original candidate telemetry digest mismatch")
    agent = [e["data"] for e in source if e["event_type"] == "agent"]
    validation = [e["data"] for e in source if e["event_type"] == "validation"]
    llm = [e["data"] for e in source if e["event_type"] == "llm"]
    changes = [e["data"] for e in events if e["event_type"] == "code_change"]
    graders = [e for e in events if e["event_type"] == "grader"]
    expected_grade = {"protocol": m.PROTOCOL, "status": "ungradeable",
                      "receipt_sha256": record["grade_sha256"], "revision": reg.RUNNER,
                      "visible_passed": None, "visible_total": None}
    if (any(e["event_type"] not in {"agent", "llm", "validation"} for e in source)
            or [e.get("phase") for e in agent] != ["setup", "execution", "completion"]
            or [e.get("outcome") for e in agent] != ["ok", "ok", "ok"]
            or type(agent[1].get("exit_code")) is not int or agent[1]["exit_code"] != 0
            or type(agent[1].get("interventions")) is not int or agent[1]["interventions"] != 0
            or agent[2].get("termination") is not None
            or validation != [{"phase": "public_checks", "outcome": "failed"}]
            or len(llm) != requests
            or any(type(e["status"]) is not int or e["status"] != 200
                   or e["error"] is not None or e["served_model"] != model
                   or type(e["logical_request"]) is not int or e["logical_request"] != i
                   or type(e["retry_ordinal"]) is not int or e["retry_ordinal"] != 0
                   or e["backoff_ms"] is not None for i, e in enumerate(llm, 1))
            or changes != [m.patch_stats(raw)]
            or len(graders) != 1 or graders[0]["data"] != expected_grade
            or graders[0]["started_at"] != grade["grader_started_at"]
            or graders[0]["duration_ms"] != grade["grader_elapsed_ms"]
            or events[-2]["event_type"] != "code_change"
            or events[-1]["event_type"] != "grader"):
        reject(ident, "lifecycle or independent grader evidence mismatch")
    return record
