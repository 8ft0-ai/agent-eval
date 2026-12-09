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
    identity = {"scope": "offline_synthetic_v1", "cell": cell, "design": DESIGN,
                "runner_revision": runner_revision, "fixture_sha256": fixture_digest(task),
                "holdout_sha256": holdout_sha256, "grader_revision": grader_revision}
    ident = digest(canonical(identity))[:24]
    binding = scoring.validate_binding({"task": task, "attempt_id": ident,
                 "fixture_sha256": identity["fixture_sha256"], "patch_sha256": "0"*64,
                 "holdout_sha256": holdout_sha256, "grader_revision": grader_revision})
    ledger = ledger.resolve()
    if ledger.is_relative_to(ROOT):
        raise ValueError("offline ledger must be separate from repository")
    ledger.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ledger/(ident+".json")
    record = {"identity": identity, "attempt_id": ident, "status": "dispatch_intent"}
    try:
        with path.open("x") as f:
            json.dump(record, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        old = json.loads(path.read_text())
        if old.get("identity") != identity or old.get("attempt_id") != ident or old.get("status") == "dispatch_intent":
            raise RuntimeError("HOLD: unresolved or conflicting offline intent")
        return old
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
                                       binding, expected_counts, grader, runner_revision))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        record.update(status="ungradeable", reason="offline_validation_failure",
                      failure_type=type(exc).__name__)
    temp = path.with_suffix(".tmp")
    with temp.open("x") as f:
        json.dump(record, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)
    return record

def _collect(master, cell, receipt, raw, patch, base, binding, counts, grader, runner):
    model = ROUTES[cell["model"]]
    expected = {"scope": "offline_synthetic_v1", "agent": cell["agent"], "task": cell["task"],
                "model_profile": cell["model"], "source_revision": runner,
                "provider": "NVIDIA", "requested_model": model, "version": VERSIONS[cell["agent"]],
                "attempt_id": binding["attempt_id"], "run_id": binding["attempt_id"]}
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
        metrics = master.aggregate_telemetry(ev)
        metadata = master.execution_metadata(receipt)
    except (ValueError, KeyError, TypeError, RuntimeError):
        return {"status":"telemetry_invalid", "reason":"receipt_validation"}
    result = {"telemetry_metrics": metrics, "telemetry_sha256": digest(raw), **metadata}
    # Prospective Phase 2 policy, without claiming the historical DeepSeek ref.
    served = receipt["reported_models"]
    qualification = "model_identity_unverified"
    if served == [model]:
        qualification = "provider_response_exact"
    elif (cell["model"] == "super" and served == [master.SUPER_SERVED_ALIAS]
          and receipt.get("model_identity_policy") == master.IDENTITY_POLICY):
        qualification = "provider_route_alias_checkpoint_unverified"
    result["model_identity_qualification"] = qualification
    if qualification == "model_identity_unverified":
        return {**result, "status":"model_identity_unverified"}
    if receipt["upstream_requests"] and metrics["reported_total_tokens"] is None:
        return {**result, "status":"telemetry_invalid", "reason":"usage_incomplete"}
    if not llm or receipt.get("clean_exit") is not True or metadata["agent_exit"] != 0:
        return {**result, "status":"execution_failed", "reason":"unclean_synthetic_execution"}
    try:
        # Candidate artefacts cross this boundary as bytes, never as a checkout
        # or executable grader. Reconstruct independently from pinned inputs.
        if type(patch) is not bytes or receipt.get("patch_sha256") != digest(patch):
            raise ValueError("patch receipt mismatch")
        clean = apply_patch(cell["task"], patch, base/"external-source")
    except (ValueError, OSError, subprocess.SubprocessError):
        return {**result, "status":"ungradeable", "reason":"invalid_source"}
    binding = dict(binding, patch_sha256=digest(patch))
    try:
        observation = grader(binding, clean)
        grade = scoring.score_observation(observation, binding, counts)
    except TimeoutError:
        return {**result, "status":"ungradeable", "reason":"timeout", "patch_sha256":binding["patch_sha256"]}
    except (ValueError, OSError, RuntimeError):
        return {**result, "status":"ungradeable", "reason":"grader_failure", "patch_sha256":binding["patch_sha256"]}
    return {**result, "status":grade["status"], "grade":grade, "patch_sha256":binding["patch_sha256"],
            "combined_success":grade["full_pass"] is True, "clean_exit":True}
