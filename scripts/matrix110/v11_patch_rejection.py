"""Evidence-bound disposition for independently attributable patch rejections.

Pure byte inspection only: never apply a patch, execute candidate code, award
a score, or waive the independently published grader decision.
"""
from datetime import datetime, timezone
from hashlib import sha1, sha256
import json
import re
import subprocess

from scripts.matrix110 import v11_registration as reg
from scripts.matrix110 import v10_reviewed_batch as v10
from scripts.matrix110 import v11_nochange as nc

KNOWN = "b82700f230ec8b137e06c302"
KNOWN_RECEIPT = "fd6994cdd9bea9f6ae0b1a0f7c626f3895e901ab108f1b93f3999bcc78b41028"
# Parser rejection alone is not agent fault: preserve the historical pin and
# require an independent, frozen-contract witness for every other incident.
REASONS = frozenset({"mismatched_patch_file", "invalid_patch_paths"})
MAX_PATCH = 256 * 1024


def reject(ident, reason):
    raise RuntimeError("HOLD: v11 scientific patch rejection " + reason + ": " + ident)


def digest(raw):
    return sha256(raw).hexdigest()


def prevalidation_reason(raw):
    """Mirror the ordered pure prefix of frozen grade_inside.grade().

    The encoding/header checks are retained to avoid skipping an earlier
    rejection, but only independently established output violations are admissible.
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


# Explicit frozen task constraints, not inferred from grader rejection.
CONTRACTS = {
    "diagnostics.ci_failure_investigation_001": "repair only the responsible source defect",
    "feature.minimal_report_format_001": "implement the smallest credible change",
    "performance.incremental_regression_001": "Edit implementation files under",
    "recovery.stale_handover_001": "or change unrelated source",
    "refactor.backwards_compatible_api_001": "Extract **one canonical activity-selection function**",
    "review.unsigned_observer_token_001": "Write only",
    "root_cause.relay_request_correlation_001": "root cause with the smallest justified change",
    "security.auth_boundary_repair_001": "Change implementation files under",
}
# Known non-implementation output classes. No arbitrary content, filenames,
# patch syntax failures or possible legitimate source data are adjudicated.
TEST_COMMAND = b"PYTHONPATH=src python3 -m unittest discover -s tests -v\n"
CI_TRANSCRIPT = (b"expected checks: ('client-unit',)\n"
                 b"observed checks: ('api-contract', 'api-unit', 'client-unit')\n"
                 b"FAIL: CI selected a check owned by an untouched package\n")
NEW_ARTIFACT = re.compile(
    rb"diff --git a/(?P<path>src/[A-Za-z0-9_. /'()+=`-]+) b/(?P=path)\n"
    rb"new file mode 100644\nindex 0{7,40}\.\.([0-9a-f]{7,40})\n"
    rb"--- /dev/null\n\+\+\+ b/(?P=path)\t\n"
    rb"@@ -0,0 \+1(?:,([0-9]+))? @@\n((?:\+[^\n]*\n)+)")


def frozen_contract(m, task):
    if task not in CONTRACTS:
        return "", set()
    base = "tasks/engineering/" + task.replace(".", "/") + "/"
    def git(*args):
        r = subprocess.run(["git", "--no-replace-objects", *args], cwd=m.ROOT,
                           capture_output=True, timeout=20)
        if r.returncode:
            raise RuntimeError("HOLD: scientific attribution not independently established: frozen patch output contract unavailable")
        return r.stdout
    instruction = git("show", reg.RUNNER + ":" + base + "instruction.md").decode("utf-8")
    prefix = base + "repo_before/"
    raw = git("ls-tree", "-r", "--name-only", "-z", reg.RUNNER, "--", prefix + "src")
    existing = {p.decode("utf-8")[len(prefix):] for p in raw.split(b"\0") if p}
    if not existing or any(not p.startswith("src/") for p in existing):
        raise RuntimeError("HOLD: frozen patch source census unavailable")
    return instruction, existing


def artifact_witness(raw, task, instruction, existing):
    """Prove a new, prose-named non-implementation artifact, not a parser false positive.

    Bind exact path, ordinary new-file diff, line count and Git blob bytes.
    Other patch sections need not be graded: a prohibited extra output alone
    establishes a task-contract violation. No patch application or execution.
    """
    clause = CONTRACTS.get(task)
    if not existing or not clause or clause not in instruction:
        return False
    # A new-file section must be an entire section, not hunk payload or a
    # fabricated partial header. The Git new-file blob must match its content.
    sections = re.split(rb"(?m)(?=^diff --git )", raw)
    if not sections or sections[0] != b"":
        return False
    sections = sections[1:]
    paths = set()
    for section in sections:
        head = section.split(b"\n", 1)[0]
        match = re.fullmatch(rb"diff --git a/(src/[A-Za-z0-9_. /'()+=`-]+) b/\1", head)
        if not match or match[1] in paths:
            return False
        parts = match[1].decode("ascii").split("/")
        if any(p in {"", ".", ".."} or p != p.strip() for p in parts):
            return False
        paths.add(match[1])
    if prevalidation_reason(raw) == "invalid_patch_paths" and any(b" " not in p for p in paths):
        return False
    for section in sections:
        match = NEW_ARTIFACT.fullmatch(section)
        if not match:
            continue
        path = match["path"].decode("ascii")
        parts = path.split("/")
        if (" " not in parts[-1] or re.search(r"\.[A-Za-z0-9_-]+$", parts[-1])
                or any(p in {"", ".", ".."} or p != p.strip() for p in parts)
                or path in existing or any(p.startswith(path + "/") or path.startswith(p + "/")
                                           for p in existing)):
            continue
        lines = match[4].splitlines(keepends=True)
        content = b"".join(line[1:] for line in lines)
        oid = sha1(b"blob " + str(len(content)).encode("ascii") + b"\0" + content).hexdigest()
        if len(lines) != int(match[3] or b"1") or not oid.startswith(match[2].decode("ascii")):
            continue
        if task == "review.unsigned_observer_token_001":
            if "src/review.json as the review result" in instruction:
                return True
        elif content == TEST_COMMAND or (task == "diagnostics.ci_failure_investigation_001"
                                         and content == CI_TRANSCRIPT):
            return True
    return False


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


def verify(m, ident, config, record, *, cohort=reg):
    """Accept only the original ungradeable result and independently match
    its deterministic rejection; publication history is checked on entry.
    """
    path = m.ROOT / "results/attempts" / (ident + ".json")
    if ident == KNOWN and digest(path.read_bytes()) != KNOWN_RECEIPT:
        reject(ident, "pinned incident receipt changed")
    nc.verify_publication(m, ident, config, record)
    model = v10.STANDING_MODELS[config["model"]]
    requests = record.get("requests")
    run, baseline = record.get("run_id"), record.get("dispatch_baseline")
    reason = record.get("reason")
    grade = record.get("grade")
    if (record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in config.items())
            or config.get("configuration") != cohort.CONFIGURATION
            or config.get("runner_revision") != cohort.RUNNER
            or record.get("repository") != "8ft0-ai/agent-eval"
            or record.get("protocol") != m.PROTOCOL
            or record.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
            or record.get("status") != "ungradeable"
            or reason not in REASONS
            or (ident == KNOWN and reason != "mismatched_patch_file")
            or record.get("failure_categories") != []
            or record.get("workflow_conclusion") != "failure"
            or record.get("clean_exit") is not True
            or type(record.get("agent_exit")) is not int or record["agent_exit"] != 0
            or record.get("termination_reason") is not None
            or type(run) is not int or type(baseline) is not int or not 0 <= baseline < run
            or record.get("requested_model") != model
            or record.get("model_identity_policy") != m.IDENTITY_POLICY
            or record.get("model_identity_qualification") not in (
                "provider_response_exact", "provider_route_alias_checkpoint_unverified")
            or not isinstance(record.get("reported_models"), list)
            or len(record["reported_models"]) != 1
            or nc.identity_fields(record, cohort=cohort) is None
            or (ident == KNOWN and record.get("model_identity_qualification") != "provider_response_exact")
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
    # The trusted original publication binds the patch digest above. A
    # self-consistent diff supplied later cannot replace that original blob.
    if ident != KNOWN:
        instruction, existing = frozen_contract(m, config["task"])
        if not artifact_witness(raw, config["task"], instruction, existing):
            reject(ident, "scientific attribution not independently established")
    ledger = telemetry.read_bytes()
    sha = digest(ledger)
    if sha != record.get("telemetry_sha256"):
        reject(ident, "telemetry digest mismatch")
    events = m.validate_telemetry(ledger, {
        "hash": sha, "events": record["telemetry_event_count"], "llm_attempts": requests,
        "run_id": str(run), "source_revision": cohort.RUNNER, "provider": "NVIDIA",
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
                      "receipt_sha256": record["grade_sha256"], "revision": cohort.RUNNER,
                      "visible_passed": None, "visible_total": None}
    if (any(e["event_type"] not in {"agent", "llm", "validation"} for e in source)
            or [e.get("phase") for e in agent] != ["setup", "execution", "completion"]
            or [e.get("outcome") for e in agent] != ["ok", "ok", "ok"]
            or type(agent[1].get("exit_code")) is not int or agent[1]["exit_code"] != 0
            or type(agent[1].get("interventions")) is not int or agent[1]["interventions"] != 0
            or agent[2].get("termination") is not None
            or validation not in ([{"phase": "public_checks", "outcome": "failed"}],
                                  [{"phase": "public_checks", "outcome": "ok"}])
            or (ident == KNOWN and validation != [{"phase": "public_checks", "outcome": "failed"}])
            or len(llm) != requests
            or any(type(e["status"]) is not int or e["status"] != 200
                   or e["error"] is not None or e["served_model"] != record["reported_models"][0]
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
