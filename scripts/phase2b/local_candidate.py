"""Nexus-only prospective candidate runner, reusing the Phase 2 fixed relay.

This entry point will not activate the draft plan. It requires an exact frozen,
independently accepted release, verified local CLI bytes and qualified free
route receipts. Authentication and private grading remain owner-local.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import tempfile

from scripts.phase2 import integration, release
from scripts.phase2b import local_ledger, plan

ROOT = integration.ROOT
SCHEMA = "phase2b_nexus_release_v1"
HOLDOUT_SHA256 = "554a122e4e1e93379b55c4dc0d2a2c381ed971784700a34cb92ad58c6883280f"
SHA = re.compile(r"[0-9a-f]{64}\Z")


def arm_key(agent, model):
    return agent + ":" + model


def verify_evidence(evidence_dir, digest):
    if not isinstance(digest, str) or not SHA.fullmatch(digest):
        raise ValueError("HOLD: invalid evidence digest")
    path = evidence_dir / digest
    if (path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077
            or integration.digest(path.read_bytes()) != digest):
        raise ValueError("HOLD: qualification evidence missing or changed")


def validate(config, acceptance, revision, cli_root, evidence_dir):
    """Fail closed until an independently reviewed exact release exists."""
    if (type(config) is not dict or type(acceptance) is not dict
            or re.fullmatch(r"[0-9a-f]{40}", revision) is None
            or config.get("dispatch_authorised") is not True
            or config.get("paid_fallback") is not False
            or type(config.get("additional_expenditure_aud")) is not int
            or evidence_dir.resolve().is_relative_to(ROOT)
            or not evidence_dir.is_dir() or evidence_dir.stat().st_mode & 0o077):
        raise ValueError("HOLD: invalid private activation input")
    expected_plan = integration.digest(integration.canonical(plan.plan()))
    expected = {
        "schema": SCHEMA, "repository": "8ft0-ai/agent-eval", "issue": 101,
        "runner_revision": revision, "plan_sha256": expected_plan,
        "dispatch_authorised": True, "additional_expenditure_aud": 0,
        "paid_fallback": False, "holdout_sha256": HOLDOUT_SHA256,
    }
    if any(config.get(k) != v for k, v in expected.items()):
        raise ValueError("HOLD: release identity or authority mismatch")
    if not isinstance(config.get("grader_release_sha256"), str) or not SHA.fullmatch(config["grader_release_sha256"]):
        raise ValueError("HOLD: private evaluator not bound")
    digest = integration.digest(integration.canonical(config))
    if (acceptance.get("release_sha256") != digest
            or acceptance.get("runner_revision") != revision
            or acceptance.get("technical") != "GO"
            or acceptance.get("scientific") != "GO"
            or not isinstance(acceptance.get("independent_evidence_sha256"), str)
            or not SHA.fullmatch(acceptance["independent_evidence_sha256"])):
        raise ValueError("HOLD: independent exact release acceptance missing")
    verify_evidence(evidence_dir, config["grader_release_sha256"])
    grader = json.loads((evidence_dir / config["grader_release_sha256"]).read_bytes())
    metadata = grader.get("metadata", {})
    if (grader.get("schema") != "phase2_private_evaluator_release_v1"
            or metadata.get("runner_revision") != revision
            or metadata.get("holdout_sha256") != HOLDOUT_SHA256
            or re.fullmatch(r"[0-9a-f]{40}", str(metadata.get("grader_revision"))) is None
            or not grader.get("files")):
        raise ValueError("HOLD: evaluator manifest identity mismatch")
    verify_evidence(evidence_dir, acceptance["independent_evidence_sha256"])
    arms = config.get("arms")
    if type(arms) is not dict or set(arms) != {arm_key(*a) for a in plan.ARMS}:
        raise ValueError("HOLD: incomplete arm disposition")
    eligible = set()
    for agent, model in plan.ARMS:
        arm = arms[arm_key(agent, model)]
        if arm.get("status") == "unavailable":
            if not isinstance(arm.get("reason"), str) or not arm["reason"].strip():
                raise ValueError("HOLD: missingness reason absent")
            continue
        if model not in ("super", "ultra") or arm.get("status") != "qualified":
            raise ValueError("HOLD: native or unqualified route cannot use NVIDIA relay")
        requested = integration.ROUTES[model]
        allowed = {requested, release.ALIAS} if model == "super" else {requested}
        if (arm.get("requested_model") != requested or arm.get("served_model") not in allowed
                or arm.get("free_only") is not True or arm.get("paid_fallback") is not False
                or any(not isinstance(arm.get(k), str) or not SHA.fullmatch(arm[k])
                       for k in ("synthetic_probe_sha256", "authenticated_preflight_sha256",
                                 "free_eligibility_evidence_sha256"))):
            raise ValueError("HOLD: route qualification incomplete")
        for name in ("synthetic_probe_sha256", "authenticated_preflight_sha256",
                     "free_eligibility_evidence_sha256"):
            verify_evidence(evidence_dir, arm[name])
        cli = cli_root / agent
        files = {"binary_sha256": cli / "bin" / agent,
                 "bridge_sha256": cli / "nvidia_build_bridge.py",
                 "socat_sha256": cli / "bin" / "socat"}
        if agent == "claude":
            files["dependency_lock_sha256"] = cli / "package-lock.json"
        if any(not f.is_file() or integration.digest(f.read_bytes()) != arm.get(k)
               for k, f in files.items()):
            raise ValueError("HOLD: CLI environment differs from qualification")
        eligible.add((agent, model))
    if not eligible:
        raise ValueError("HOLD: no qualified live configuration")
    return digest, eligible


@contextmanager
def environment(values):
    original = {key: os.environ.get(key) for key in values}
    try:
        os.environ.update(values)
        yield
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _candidate(identity, directory, config, cli_root, key, *, run_id=None, environment_receipt=None):
    """Run one activated cell. Retain only source patch, content-free telemetry and receipt."""
    cell = identity["cell"]
    agent, model = cell["agent"], cell["model"]
    arm = config["arms"][arm_key(agent, model)]
    revision = config["runner_revision"]
    run_id = run_id or identity["attempt_id"]
    record = {"identity": identity, "task": cell["task"], "model_profile": model,
              "agent": agent, "requested_model": arm["requested_model"], "provider": "NVIDIA",
              "run_id": run_id, "source_revision": revision,
              "version": plan.VERSIONS[agent], "environment": environment_receipt,
              "clean_exit": False, "actual_cost": None}
    artefacts = {}
    status, hold = "execution_failed", False
    with tempfile.TemporaryDirectory(prefix="ae2b-") as tmp:
        temp = Path(tmp)
        root, evidence = temp / "work", temp / "evidence"
        root.mkdir()
        evidence.mkdir()
        values = {"SCREEN_PHASE": "score", "SCREEN_AGENT": agent,
                  "PILOT_MODEL_PROFILE": model, "RUNNER_TEMP": str(temp),
                  "GITHUB_RUN_ID": run_id, "GITHUB_SHA": revision}
        try:
            with environment(values):
                screen = runpy.run_path(str(ROOT / "scripts/hosted-screen.py"))
                limits = dict(release.CONTINUATION_LIMITS)
                relay_config = {
                    "execution_continuation": {"failure_policy": release.CONTAINMENT_POLICY},
                    "limits": limits,
                    "route_identity_receipts": {model: {"requested_model": arm["requested_model"]}},
                }
                screen["run_phase2_score"](root, cli_root / agent, agent, "NVIDIA", key,
                                           evidence, record, relay_config)
            record["phase2_context_configuration"] = "native_context_unverified_relay_capacity_configured"
            # Validate exact raw relay telemetry before recording a result. Aliases
            # remain route-level evidence, not checkpoint equivalence claims.
            from scripts import llm_telemetry
            raw = (evidence / "telemetry.jsonl").read_bytes()
            events = llm_telemetry.validate(raw, record)
            integration.persist(directory / "telemetry.jsonl", raw)
            artefacts["telemetry.jsonl"] = integration.digest(raw)
            success = [e for e in events if e["status"] == 200 and e["error"] is None]
            record["telemetry_metrics"] = llm_telemetry.aggregate(events)
            if any(e["status"] in (401, 402, 403) for e in events):
                status, hold = "provider_authorisation_unverified", True
            elif any(e["served_model"] != arm["served_model"] for e in success):
                status, hold = "model_identity_unverified", True
            elif record.get("phase2_budget_reason") not in (None, "token_cap_reached", "token_cap_headroom"):
                status, hold = "accounting_unverified", True
            elif record.get("patch_withheld"):
                status = "source_rejected"
                hold = record.get("source_rejection_code") not in integration.CONTAINED_SOURCE_CODES
            elif success and record["clean_exit"]:
                patch = (evidence / "result.patch").read_bytes()
                integration.validate_patch(patch)
                if integration.digest(patch) != record.get("patch_sha256"):
                    raise ValueError("patch identity mismatch")
                integration.persist(directory / "result.patch", patch)
                artefacts["result.patch"] = integration.digest(patch)
                status = "candidate_ready_for_independent_grading"
        except Exception as exc:
            # Never publish provider exceptions, tokens, prompts or candidate stdout.
            record["runner_error"] = type(exc).__name__
            status, hold = "evidence_unverified", True
    record["status"] = status
    raw = integration.canonical(record)
    integration.persist(directory / "run.json", raw)
    artefacts["run.json"] = integration.digest(raw)
    return {"identity": identity, "attempted": True, "status": status,
            "artefacts": artefacts, "hold": hold}


def launch(config, acceptance, cli_root, evidence_dir, ledger):
    if socket.gethostname() != "nexus":
        raise ValueError("HOLD: Nexus only")
    revision = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"]):
        raise ValueError("HOLD: dirty runner checkout")
    digest, eligible = validate(config, acceptance, revision, cli_root, evidence_dir)
    key = os.environ.pop("NVIDIA_API_KEY", "")
    if not key:
        raise ValueError("HOLD: approved free credential not provisioned")
    return local_ledger.run_serial(ledger, digest, plan.plan()["cells"], eligible,
        lambda identity, directory: _candidate(identity, directory, config, cli_root, key))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--acceptance", required=True, type=Path)
    parser.add_argument("--cli-root", required=True, type=Path)
    parser.add_argument("--evidence-dir", required=True, type=Path)
    parser.add_argument("--ledger", required=True, type=Path)
    args = parser.parse_args()
    for path in (args.release, args.acceptance, args.evidence_dir):
        if path.resolve().is_relative_to(ROOT):
            raise ValueError("HOLD: activation evidence must remain private")
    results = launch(local_ledger.read(args.release), local_ledger.read(args.acceptance),
                     args.cli_root.resolve(), args.evidence_dir.resolve(), args.ledger)
    print({"terminal": len(results), "attempted": sum(r["attempted"] for r in results),
           "hold": any(r["hold"] for r in results)})


if __name__ == "__main__":
    main()
