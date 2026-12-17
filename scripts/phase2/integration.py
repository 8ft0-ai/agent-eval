"""Phase 2 offline master-controller integration. No provider or dispatch client.

Only a trusted owner-side synthetic executor and external evaluator may be
injected here. The unfrozen design cannot activate a live candidate workflow.
The private evaluator, cases, reference code and source-review evidence never
form part of the candidate workspace or public repository.
"""
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .transport import CleanupUnconfirmed
from . import materialise, scoring

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "docs/phase2-design-candidate.json"
MANIFEST_BLOB = "df7d67b15339816c9eae341e99e3674ad818d57b"
DESIGN = "d2328123c758ac05a2f6df5ac2d8d80cbd95fb5c"
CONFIG = "phase2-design-candidate-v3"
AGENTS = ("pi", "cline", "opencode", "deepseek")
MODELS = ("lightning", "ultra", "super")
ROUTES = {
    "lightning": "nvidia/nemotron-3.5-lightning-30b-a3b",
    "ultra": "nvidia/nemotron-3-ultra-550b-a55b",
    "super": "nvidia/nemotron-3.5-super-vl-120b-a12b",
}
VERSIONS = {"pi": "1.6.1", "cline": "3.0.76", "opencode": "2.4.2",
            "deepseek": "0.2.2-rc.5"}
MAX_PATCH = 256 * 1024

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def digest(value):
    return sha256(value).hexdigest()

def plan():
    raw = MANIFEST.read_bytes()
    if sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != MANIFEST_BLOB:
        raise ValueError("unapproved manifest")
    manifest = json.loads(raw)
    if (manifest["configuration"] != CONFIG or manifest["dispatch_authorised"] is not False
            or any(manifest[k] is not None for k in
                   ("runner_revision", "task_revisions", "grader_revision", "route_identity_receipts"))):
        raise ValueError("unfrozen design only")
    tasks = tuple(materialise.load_tasks())
    expected = []
    for r in range(8):
        for j in range(12):
            p = (r + 5*j) % 12
            expected.append(dict(ordinal=len(expected)+1, block=r+1, agent=AGENTS[p//3],
                                 model=MODELS[p%3], task=tasks[(r+p)%8], repetition=1))
    if manifest["cells"] != expected or len({(x["agent"], x["model"], x["task"]) for x in expected}) != 96:
        raise ValueError("manifest ordering or coverage mismatch")
    return expected

def fixture_digest(task):
    return digest(canonical(materialise.load_tasks()[task]))

def source_name(name):
    return (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.py", name) is not None
            and not name.startswith("test_") and not name.endswith("_test.py")
            and name != "conftest.py")

def inventory(task, work):
    """Validate a flat public fixture; never import candidate modules on host."""
    if work.is_symlink() or not work.is_dir():
        raise ValueError("unsafe workspace root")
    original = materialise.load_tasks()[task]
    protected = {"README.md": (original["instructions"] + "\n").encode(),
                 "test_smoke.py": original["files"]["test_smoke.py"].encode()}
    files = {}
    for p in work.iterdir():
        if (p.is_symlink() or not p.is_file() or p.stat().st_nlink != 1
                or p.stat().st_size > MAX_PATCH or p.stat().st_mode & 0o111):
            raise ValueError("unsafe workspace entry")
        raw = p.read_bytes()
        if p.name in protected:
            if raw != protected[p.name]:
                raise ValueError("protected file changed")
        elif not source_name(p.name):
            raise ValueError("non-source workspace entry")
        if b"\0" in raw:
            raise ValueError("non-text source")
        raw.decode("utf-8")
        files[p.name] = raw
    if not set(protected) <= files.keys() or len(files) > 32 or sum(map(len, files.values())) > 1024*1024:
        raise ValueError("incomplete or oversized workspace")
    return files

def git_command(home, *args, cwd=None):
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "LC_ALL": "C"}
    return subprocess.run(["git", "-c", "core.hooksPath="+os.devnull,
                           "-c", "core.autocrlf=false", *map(str,args)], cwd=cwd,
                          env=env, check=True, timeout=15, capture_output=True).stdout

# Content-free classification, never emit candidate paths, exception strings
# or secret material. An unknown/operational rejection remains a safety HOLD.
_SOURCE_REJECTION_CODES={
    "unsafe workspace root":"workspace_boundary",
    "unsafe workspace entry":"workspace_boundary",
    "protected file changed":"protected_file",
    "non-source workspace entry":"non_source",
    "non-text source":"non_text",
    "incomplete or oversized workspace":"workspace_boundary",
    "invalid source patch":"invalid_diff",
    "invalid diff headers":"invalid_diff",
    "non-source diff path":"non_source",
    "duplicate diff path":"invalid_diff",
    "unsupported diff metadata":"invalid_diff",
    "output_validation":"credential_marker",
}
CONTAINED_SOURCE_CODES=frozenset(("workspace_boundary","protected_file","non_source","non_text","invalid_diff"))

def source_rejection_code(exc):
    if isinstance(exc,UnicodeError):return "non_text"
    if isinstance(exc,ValueError):return _SOURCE_REJECTION_CODES.get(str(exc),"unknown_validation")
    return "collector_unavailable"


def collect_patch(task, work):
    inventory(task, work)
    with tempfile.TemporaryDirectory(prefix="phase2-source-") as tmp:
        base = Path(tmp)
        original = materialise.materialise(task, base/"original")
        index = base/"index.git"
        git_command(base, "init", "-q", "--bare", index)
        def stage(w, *args):
            return git_command(base, "--git-dir", index, "--work-tree", w, *args, cwd=w)
        stage(original, "add", "-f", ".")
        stage(original, "-c", "user.name=benchmark", "-c", "user.email=benchmark@localhost",
              "commit", "-qm", "fixture")
        stage(work, "add", "-A", "-f", ".")
        raw = stage(work, "diff", "--cached", "--no-ext-diff", "--no-textconv",
                    "--no-renames", "--text", "HEAD")
    validate_patch(raw)
    return raw

def validate_patch(raw):
    if type(raw) is not bytes or len(raw) > MAX_PATCH or b"\0" in raw:
        raise ValueError("invalid source patch")
    if not raw:  # No-change candidate remains gradeable against the defective starter.
        return
    text = raw.decode("utf-8")
    headers = [line for line in text.splitlines() if line.startswith("diff --git ")]
    if not text.startswith("diff --git ") or not headers or len(headers) > 30:
        raise ValueError("invalid diff headers")
    names = []
    for line in headers:
        m = re.fullmatch(r"diff --git a/(\S+) b/(\S+)", line)
        if not m or m[1] != m[2] or not source_name(m[1]):
            raise ValueError("non-source diff path")
        names.append(m[1])
    if len(set(names)) != len(names):
        raise ValueError("duplicate diff path")
    for line in text.splitlines():
        if (line.startswith(("rename ", "copy ", "GIT binary patch", "Binary files ",
                             "old mode ", "new mode "))
                or line.startswith(("new file mode ", "deleted file mode ")) and not line.endswith("100644")):
            raise ValueError("unsupported diff metadata")

def apply_patch(task, raw, dest):
    """Reconstruct source from the public fixture, not from candidate filesystem."""
    validate_patch(raw)
    materialise.materialise(task, dest)
    if raw:
        with tempfile.TemporaryDirectory(prefix="phase2-apply-") as tmp:
            base = Path(tmp)
            patch = base/"source.patch"
            patch.write_bytes(raw)
            git_command(base, "apply", "--check", patch, cwd=dest)
            git_command(base, "apply", patch, cwd=dest)
    inventory(task, dest)
    if collect_patch(task, dest) != raw:
        raise ValueError("noncanonical or out-of-scope patch")
    return dest

def sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def persist(path, raw, *, replace=False):
    """Durable publication; immutable evidence must never be overwritten."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.is_symlink():
        raise RuntimeError("HOLD: unsafe evidence path")
    if path.exists() and not replace:
        if not path.is_file() or path.read_bytes() != raw:
            raise RuntimeError("HOLD: immutable evidence conflict")
        return
    fd, name = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if replace:
            os.replace(temp, path)
        else:
            try:
                os.link(temp, path)
            except FileExistsError:
                if path.is_symlink() or not path.is_file() or path.read_bytes() != raw:
                    raise RuntimeError("HOLD: immutable evidence conflict")
        sync_dir(path.parent)
        sync_dir(path.parent.parent)
    finally:
        temp.unlink(missing_ok=True)


def evidence_paths(ledger, ident):
    return {"patch_sha256": ledger/"patches"/(ident+".patch"),
            "telemetry_sha256": ledger/"telemetry"/(ident+".jsonl"),
            "runner_receipt_sha256": ledger/"runner_receipts"/(ident+".json"),
            "observation_sha256": ledger/"observations"/(ident+".json")}


def verify_evidence(record, paths):
    for key, path in paths.items():
        expected = record.get(key)
        if expected is None:
            if path.exists() or path.is_symlink():
                raise RuntimeError("HOLD: unbound evidence")
        elif (path.is_symlink() or not path.is_file() or digest(path.read_bytes()) != expected):
            raise RuntimeError("HOLD: missing or conflicting evidence")
    if record.get("status") not in {"graded", "ungradeable", "execution_failed", "telemetry_invalid", "model_identity_unverified"}:
        raise RuntimeError("HOLD: invalid terminal evidence state")
    if record.get("status") == "graded" and any(record.get(k) is None for k in paths):
        raise RuntimeError("HOLD: incomplete graded evidence")


def offline_cell(master, cell, *, runner_revision, holdout_sha256, grader_revision,
                 expected_counts, executor, grader, ledger):
    """Serial synthetic run through source collection and external score validation.

    The injected functions belong to the trusted owner, not candidate input.
    No production attempt identifier or results directory is used.
    """
    if cell not in plan() or not re.fullmatch(r"[0-9a-f]{40}", runner_revision):
        raise ValueError("invalid offline cell identity")
    scoring.validate_counts(expected_counts)
    task = cell["task"]
    identity = {"scope": "offline_synthetic_v1", "evidence_schema": 2, "cell": cell, "design": DESIGN,
                "runner_revision": runner_revision, "fixture_sha256": fixture_digest(task),
                "holdout_sha256": holdout_sha256, "grader_revision": grader_revision,
                "expected_counts": dict(expected_counts)}
    ident = digest(canonical(identity))[:24]
    binding = scoring.validate_binding({"task": task, "attempt_id": ident,
                 "fixture_sha256": identity["fixture_sha256"], "patch_sha256": "0"*64,
                 "holdout_sha256": holdout_sha256, "grader_revision": grader_revision})
    ledger = ledger.resolve()
    if ledger.is_relative_to(ROOT):
        raise ValueError("offline ledger must be separate from repository")
    ledger.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ledger/(ident+".json")
    paths = evidence_paths(ledger, ident)
    record = {"identity": identity, "attempt_id": ident, "status": "dispatch_intent"}
    try:
        with path.open("x") as f:
            json.dump(record, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        old = json.loads(path.read_text())
        if old.get("identity") != identity or old.get("attempt_id") != ident:
            raise RuntimeError("HOLD: conflicting offline intent")
        if old.get("status") == "dispatch_intent":
            if not all(p.is_file() and not p.is_symlink() for p in paths.values()):
                raise RuntimeError("HOLD: unresolved offline intent")
            # Only a complete already-recorded observation can be reconciled.
            # Revalidate original inputs and score arithmetic; never dispatch or
            # invoke the external evaluator again. Preserve intent on failure.
            stored = json.loads(paths["observation_sha256"].read_bytes())
            receipt = json.loads(paths["runner_receipt_sha256"].read_bytes())
            raw = paths["telemetry_sha256"].read_bytes()
            patch = paths["patch_sha256"].read_bytes()
            with tempfile.TemporaryDirectory(prefix="phase2-reconcile-") as tmp:
                record.update(_collect(master, cell, receipt, raw, patch, Path(tmp),
                    binding, expected_counts, lambda *_: stored, runner_revision, paths, record))
            if "grade" not in record:
                raise RuntimeError("HOLD: unresolved offline observation")
            verify_evidence(record, paths)
            persist(path, canonical(record), replace=True)
            return record
        verify_evidence(old, paths)
        return old
    sync_dir(ledger)
    try:
        with tempfile.TemporaryDirectory(prefix="phase2-offline-") as tmp:
            base = Path(tmp)
            work = materialise.materialise(task, base/"candidate")
            try:
                receipt, telemetry, patch = executor(work, cell, runner_revision, ident)
            except TimeoutError:
                record.update(status="execution_failed", reason="synthetic_timeout")
            else:
                record.update(_collect(master, cell, receipt, telemetry, patch, base,
                                       binding, expected_counts, grader, runner_revision, paths, record))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        record.update(status="ungradeable", reason="offline_validation_failure",
                      failure_type=type(exc).__name__)
    verify_evidence(record, paths)
    persist(path, canonical(record), replace=True)
    return record

def first_request_timeout(receipt, events, limits):
    """A terminal first upstream timeout, not an exhausted numeric budget.

    Call only on validated runner/telemetry evidence. Unknown identity and
    usage stay unknown; this disposition can never produce a candidate grade.
    """
    llm = [e["data"] for e in events if e["event_type"] == "llm"]
    execution = [e["data"] for e in events if e["event_type"] == "agent"
                 and e["data"].get("phase") == "execution"]
    end = [e["data"] for e in events if e["event_type"] == "agent"
           and e["data"].get("phase") in ("completion", "termination")]
    duration = receipt.get("agent_duration_seconds")
    return (
        receipt.get("telemetry_schema_version") == "agent_eval_v2"
        and type(duration) in (int, float)
        and 0 <= duration <= limits["agent_timeout_seconds"] + 5
        and receipt.get("request_limit") == limits["provider_request_cap"]
        and len(execution) == len(end) == 1
        and execution[0].get("exit_code") == 125
        and execution[0].get("outcome") == "failed"
        and end[0].get("phase") == "termination"
        and end[0].get("outcome") == "failed"
        and end[0].get("termination") == "request_budget_exhausted"
        and receipt.get("clean_exit") is False
        and receipt.get("agent_exit") == 125
        and receipt.get("termination_reason") == "request_budget_exhausted"
        and receipt.get("phase2_budget_reason") == "usage_incomplete"
        and receipt.get("upstream_requests") == 1
        and receipt.get("provider_statuses") == [None]
        and receipt.get("reported_models") == []
        and receipt.get("transport_failure_types") == ["TimeoutError"]
        and receipt.get("transient_retries") == 0
        and receipt.get("local_budget_rejections") == 0
        and receipt.get("usage_by_request") is None
        and len(llm) == 1
        and llm[0].get("logical_request") == 1
        and llm[0].get("retry_ordinal") == 0
        and llm[0].get("error") == "timeout"
        and all(k in llm[0] and llm[0][k] is None for k in
                ("status", "served_model", "prompt_tokens", "completion_tokens", "total_tokens"))
    )


def _collect(master, cell, receipt, raw, patch, base, binding, counts, grader, runner, paths, record,
             *, scope="offline_synthetic_v1", run_id=None, extra_identity=None, limits=None,
             route_receipt=None):
    model = ROUTES[cell["model"]]
    expected = {"scope": scope, "agent": cell["agent"], "task": cell["task"],
                "model_profile": cell["model"], "source_revision": runner,
                "provider": "NVIDIA", "requested_model": model, "version": VERSIONS[cell["agent"]],
                "attempt_id": binding["attempt_id"], "run_id": run_id or binding["attempt_id"],
                **(extra_identity or {})}
    if any(receipt.get(k) != v for k,v in expected.items()):
        return {"status": "execution_failed", "reason": "receipt_identity_mismatch"}
    if receipt.get("telemetry_schema_version") != "agent_eval_v2":
        return {"status": "telemetry_invalid", "reason": "schema"}
    try:
        ev = master.validate_telemetry(raw, {"run_id": receipt["run_id"], "source_revision": runner,
             "provider": "NVIDIA", "requested_model": model, "llm_attempts": receipt["upstream_requests"],
             "hash": receipt["telemetry_sha256"], "events": receipt["telemetry_event_count"]})
        llm = [x["data"] for x in ev if x["event_type"] == "llm"]
        if (not any(x["event_type"]=="agent" and x["data"].get("phase")=="execution" for x in ev)
                or [x["status"] for x in llm] != receipt["provider_statuses"]
                or sorted({x["served_model"] for x in llm if x["served_model"]}) != receipt["reported_models"]):
            raise ValueError("receipt ledger mismatch")
        if limits is not None:
            execution=[x for x in ev if x['event_type']=='agent' and x['data'].get('phase')=='execution']
            end=[x for x in ev if x['event_type']=='agent' and x['data'].get('phase') in ('completion','termination')]
            clean=receipt.get('clean_exit')
            if (type(clean) is not bool or len(execution)!=1 or len(end)!=1
                    or execution[0]['data'].get('exit_code')!=receipt.get('agent_exit')
                    or execution[0]['data'].get('outcome')!=('ok' if clean else 'failed')
                    or end[0]['data'].get('phase')!=('completion' if clean else 'termination')
                    or end[0]['data'].get('outcome')!=('ok' if clean else 'failed')):
                raise ValueError('Phase 2 lifecycle mismatch')
        metrics = master.aggregate_telemetry(ev)
        if limits is not None and receipt.get("termination_reason") in ("provider_transient_exhausted","phase2_output_cap_exceeded"):
            reason=receipt["termination_reason"]
            code={"provider_transient_exhausted":126,"phase2_output_cap_exceeded":127}[reason]
            if receipt.get("agent_exit") != code or receipt.get("clean_exit") is not False:
                raise ValueError("inconsistent Phase 2 termination")
            metadata = {"agent_exit":code,"termination_reason":reason}
        else:
            metadata = master.execution_metadata(receipt)
    except (ValueError, KeyError, TypeError, RuntimeError):
        return {"status":"telemetry_invalid", "reason":"receipt_validation"}
    # Persist validated bytes before any grading and before the terminal receipt.
    # Never publish unsafe raw inputs or private case details.
    for key, data in (("telemetry_sha256", raw), ("runner_receipt_sha256", canonical(receipt))):
        persist(paths[key], data)
        record[key] = digest(data)
    result = {"telemetry_metrics": metrics, "telemetry_sha256": digest(raw), **metadata}
    if limits is not None and not llm:
        return {**result,"status":"execution_failed","reason":"no_provider_requests"}
    # Preserve the raw runner's legacy exit label, but classify the verified
    # timeout before the missing-model/usage gates. Never grade this outcome.
    if (limits is not None and record.get("workflow_conclusion") == "failure"
            and first_request_timeout(receipt, ev, limits)):
        return {**result, "status": "execution_failed", "reason": "provider_transport",
                "termination_reason": "upstream_timeout_usage_incomplete",
                "runner_termination_reason": metadata["termination_reason"],
                "model_identity_qualification": "model_identity_unverified"}
    # Prospective Phase 2 policy, without claiming the historical DeepSeek ref.
    served = receipt["reported_models"]
    qualification = "model_identity_unverified"
    if served == [model]:
        qualification = "provider_response_exact"
    elif (cell["model"] == "super" and served == [master.SUPER_SERVED_ALIAS]
          and receipt.get("model_identity_policy") == master.IDENTITY_POLICY):
        qualification = "provider_route_alias_checkpoint_unverified"
    result["model_identity_qualification"] = qualification
    if route_receipt is not None and (served != [route_receipt["served_model"]]
            or qualification != route_receipt["qualification"]):
        result["model_identity_qualification"] = qualification = "model_identity_unverified"
    if qualification == "model_identity_unverified":
        return {**result, "status":"model_identity_unverified"}
    if receipt["upstream_requests"] and metrics["reported_total_tokens"] is None:
        return {**result, "status":"telemetry_invalid", "reason":"usage_incomplete"}
    if limits is not None:
        duration = receipt.get("agent_duration_seconds")
        if (type(duration) not in (int,float) or not 0 <= duration <= limits["agent_timeout_seconds"]+5
                or receipt["upstream_requests"] > limits["provider_request_cap"]
                or metrics["reported_total_tokens"] is None
                or metrics["reported_total_tokens"] > limits["reported_token_cap"]
                or receipt.get("phase2_budget_reason") not in (None,"token_cap_reached")):
            return {**result,"status":"execution_failed","reason":"phase2_budget_or_accounting"}
        if any(x["error"] is not None and x["status"] not in (429,503) for x in llm):
            return {**result,"status":"execution_failed","reason":"provider_transport"}
    if limits is not None and (metadata.get("termination_reason")=="provider_transient_exhausted"
            or receipt.get("transport_failure_types")):
        return {**result,"status":"execution_failed","reason":"provider_transport"}
    if not llm or receipt.get("clean_exit") is not True or metadata["agent_exit"] != 0:
        return {**result, "status":"execution_failed", "reason":"unclean_synthetic_execution" if limits is None else "unclean_candidate_execution"}
    if limits is not None and patch is None and receipt.get("patch_withheld")=="phase2_source_rejected":
        return {**result,"status":"ungradeable","reason":"source_rejected"}
    try:
        # Candidate artefacts cross this boundary as bytes, never as a checkout
        # or executable grader. Reconstruct independently from pinned inputs.
        if type(patch) is not bytes or receipt.get("patch_sha256") != digest(patch):
            raise ValueError("patch receipt mismatch")
        clean = apply_patch(cell["task"], patch, base/"external-source")
    except (ValueError, OSError, subprocess.SubprocessError):
        return {**result, "status":"ungradeable", "reason":"invalid_source"}
    persist(paths["patch_sha256"], patch)
    record["patch_sha256"] = digest(patch)
    binding = dict(binding, patch_sha256=digest(patch))
    from .source_review import ObservationUnverified
    try:
        observation = grader(binding, clean)
        grade = scoring.score_observation(observation, binding, counts)
        raw_observation = canonical(observation)
        persist(paths["observation_sha256"], raw_observation)
        record["observation_sha256"] = digest(raw_observation)
    except ObservationUnverified:
        return {**result, "status":"ungradeable", "reason":"observation_unverified",
                "patch_sha256":binding["patch_sha256"]}
    except CleanupUnconfirmed as exc:
        return {**result, "status":"ungradeable", "reason":"cleanup_unconfirmed",
                "evaluation_timed_out":exc.evaluation_timed_out, "patch_sha256":binding["patch_sha256"]}
    except TimeoutError:
        return {**result, "status":"ungradeable", "reason":"timeout", "patch_sha256":binding["patch_sha256"]}
    except (ValueError, OSError, RuntimeError):
        return {**result, "status":"ungradeable", "reason":"grader_failure", "patch_sha256":binding["patch_sha256"]}
    return {**result, "status":grade["status"], "grade":grade, "patch_sha256":binding["patch_sha256"],
            "combined_success":grade["full_pass"] is True, "clean_exit":True}
