"""Owner-local serial controller for the separate Phase 2B hosted cohort.

Reuse Phase 2 GitHub reads, reconciliation, waits and bounded downloads. Write
a durable baseline before dispatch; on restart reconcile that run without
issuing another dispatch. A missing/inconsistent evidence receipt is a hold.
"""
import argparse
import json
import socket
import subprocess
from pathlib import Path

from scripts import llm_telemetry
from scripts.matrix110 import standalone as master
from scripts.phase2 import controller, integration
from scripts.phase2b import hosted, local_candidate, local_ledger, plan


def validate_private(config, acceptance, evidence, revision):
    digest = integration.digest(integration.canonical(config))
    eligible = hosted.validate(config, digest, revision)
    if (not evidence.is_dir() or evidence.is_symlink() or evidence.stat().st_mode & 0o077
            or evidence.resolve().is_relative_to(integration.ROOT)):
        raise ValueError("unsafe private release evidence")
    if (acceptance.get("release_sha256") != digest or acceptance.get("runner_revision") != revision
            or acceptance.get("technical") != "GO" or acceptance.get("scientific") != "GO"):
        raise ValueError("independent readiness acceptance absent")
    verify = lambda sha: local_candidate.verify_evidence(evidence, sha)
    verify(config["grader_release_sha256"])
    verify(acceptance["independent_evidence_sha256"])
    manifest = local_ledger.read(evidence / config["grader_release_sha256"])
    metadata = manifest.get("metadata", {})
    if (manifest.get("schema") != "phase2_private_evaluator_release_v1"
            or metadata.get("runner_revision") != revision
            or metadata.get("holdout_sha256") != local_candidate.HOLDOUT_SHA256
            or metadata.get("grader_revision") != config["grader_revision"] or not manifest.get("files")):
        raise ValueError("evaluator manifest mismatch")
    for agent, model in eligible:
        arm = config["arms"][local_candidate.arm_key(agent, model)]
        for field in ("environment_sha256", "synthetic_probe_sha256", "accepted_live_evidence_sha256", "free_eligibility_evidence_sha256"):
            verify(arm[field])
    return digest, eligible


def decode(raw):
    result = json.loads(raw)
    if integration.canonical(result) != raw:
        raise ValueError("noncanonical hosted receipt")
    return result


def intake(files, identity, config, run_id):
    if not {"terminal.json", "run.json"} <= set(files) <= {"terminal.json", "run.json", "telemetry.jsonl", "result.patch"}:
        raise ValueError("unexpected hosted artifact inventory")
    result, run = decode(files["terminal.json"]), decode(files["run.json"])
    cell = identity["cell"]
    arm = config["arms"][local_candidate.arm_key(cell["agent"], cell["model"])]
    expected = dict(identity=identity, agent=cell["agent"], task=cell["task"],
                    model_profile=cell["model"], run_id=str(run_id), source_revision=config["runner_revision"],
                    version=plan.VERSIONS[cell["agent"]], provider="NVIDIA", requested_model=arm["requested_model"])
    if any(run.get(k) != v for k, v in expected.items()):
        raise ValueError("candidate receipt provenance mismatch")
    if integration.digest(integration.canonical(run.get("environment"))) != arm["environment_sha256"]:
        raise ValueError("candidate environment mismatch")
    if (result.get("identity") != identity or result.get("attempted") is not True
            or type(result.get("hold")) is not bool or result.get("status") != run.get("status")
            or result.get("artefacts") != {k: integration.digest(v) for k, v in files.items() if k != "terminal.json"}):
        raise ValueError("candidate evidence binding mismatch")
    if "telemetry.jsonl" in files:
        events = llm_telemetry.validate(files["telemetry.jsonl"], run)
        if result["status"] == "candidate_ready_for_independent_grading":
            if (not run.get("clean_exit") or result["hold"] or "result.patch" not in files
                    or not any(e["status"] == 200 and e["error"] is None for e in events)
                    or any(e["served_model"] != arm["served_model"] for e in events if e["status"] == 200 and e["error"] is None)):
                raise ValueError("unverified successful candidate")
    elif not result["hold"]:
        raise ValueError("missing provider ledger")
    if "result.patch" in files:
        integration.validate_patch(files["result.patch"])
        if integration.digest(files["result.patch"]) != run.get("patch_sha256"):
            raise ValueError("source patch mismatch")
    return result


def launch(config, acceptance, evidence, ledger, ref):
    if socket.gethostname() != "nexus":
        raise ValueError("coordinator must be Nexus")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=integration.ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=integration.ROOT):
        raise ValueError("dirty controller checkout")
    digest, eligible = validate_private(config, acceptance, evidence, revision)
    repository = hosted.REPOSITORY
    def check_activation():
        if (master.gh("api", f"repos/{repository}/commits/{ref}", "--jq", ".sha") != revision
                or master.gh("api", f"repos/{repository}/actions/variables/PHASE2B_APPROVED_RELEASE_SHA256", "--jq", ".value") != digest):
            raise ValueError("hosted activation changed")
    def execute(identity, directory):
        check_activation()
        baseline_path = directory / "dispatch.json"
        binding_path = directory / "workflow.json"
        if not baseline_path.exists():
            baseline = max((x["databaseId"] for x in controller.list_runs(master, repository)), default=0)
            integration.persist(baseline_path, integration.canonical({"identity": identity, "dispatch_baseline": baseline}))
            payload = integration.canonical(dict(release_json=integration.canonical(config).decode(),
                release_sha256=digest, ordinal="b-" + str(identity["cell"]["ordinal"]), attempt_id=identity["attempt_id"]))
            # Never retry this mutation. A crash before issuing it is ambiguous.
            try:
                subprocess.run(["gh", "workflow", "run", controller.WORKFLOW_FILE, "-R", repository, "--ref", ref, "--json"],
                               input=payload, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
        state = local_ledger.read(baseline_path)
        if state["identity"] != identity:
            raise ValueError("dispatch binding mismatch")
        if binding_path.exists():
            binding = local_ledger.read(binding_path)
            if binding["identity"] != identity:
                raise ValueError("run binding mismatch")
            run = controller.run_provenance(master, repository, binding["run"]["id"], revision)
            if binding["run"] != run:
                raise ValueError("run provenance changed")
        else:
            run = controller.reconcile(master, repository, state, revision)
            integration.persist(binding_path, integration.canonical({"identity": identity, "run": run}))
        if run["event"] != "workflow_dispatch" or run["attempt"] != 1 or run["id"] <= state["dispatch_baseline"]:
            raise ValueError("run provenance mismatch")
        end = master.wait(repository, run["id"])
        if end["headSha"] != revision or end["event"] != "workflow_dispatch":
            raise ValueError("terminal provenance mismatch")
        files = master.required_download(repository, run["id"], f"phase2b-candidate-{run['id']}-1", "terminal.json")
        result = intake(files, identity, config, run["id"])
        if (end["conclusion"] != "success") != result["hold"]:
            raise ValueError("workflow disposition mismatch")
        for name, raw in files.items():
            if name != "terminal.json":
                integration.persist(directory / name, raw)
        print(identity["cell"]["ordinal"], result["status"], flush=True)
        return result
    check_activation()
    return local_ledger.run_serial(ledger, digest, plan.plan()["cells"], eligible, execute, resume=execute)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--acceptance", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--ref", required=True)
    args = parser.parse_args()
    if any(x.resolve().is_relative_to(integration.ROOT) for x in (args.release, args.acceptance, args.evidence_dir)):
        raise ValueError("private activation information must remain off repository")
    results = launch(local_ledger.read(args.release), local_ledger.read(args.acceptance), args.evidence_dir, args.ledger, args.ref)
    print({"terminal": len(results), "attempted": sum(r["attempted"] for r in results), "hold": any(r["hold"] for r in results)})


if __name__ == "__main__":
    main()
