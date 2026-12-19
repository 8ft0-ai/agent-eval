"""Phase 2B on the established public-repository Actions candidate route.

The only public release data are identities and digests. The owner-local
evaluator, review evidence and credentials are never uploaded. No candidate
runs on a PR. The original Phase 2 activation variables are not used.
"""
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

from scripts.phase2 import integration, release
from scripts.phase2b import local_candidate, local_ledger, plan

SCHEMA = "phase2b_hosted_release_v1"
REPOSITORY = "8ft0-ai/agent-eval"
SHA = re.compile(r"[0-9a-f]{64}\Z")


def environment(cli, agent):
    exe = cli / "bin" / agent
    ver = subprocess.check_output([str(exe), "--version"], text=True, timeout=15).strip()
    if not re.search(r"(?<![0-9])" + re.escape(plan.VERSIONS[agent]) + r"(?![0-9])", ver):
        raise ValueError("harness version differs")
    files = {"binary": exe, "bridge": cli / "nvidia_build_bridge.py",
             "socat": Path(shutil.which("socat") or "/missing"),
             "bwrap": Path(shutil.which("bwrap") or "/missing")}
    if agent == "claude":
        files["dependency_lock"] = cli / "package-lock.json"
    hashes = {k: integration.digest(v.read_bytes()) for k, v in files.items()}
    if hashes["bridge"] != "684e419f3b334abf885dd014740977f2133e669d475d17b5b575e570e95d4afd":
        raise ValueError("unqualified bridge")
    return {"agent": agent, "version": plan.VERSIONS[agent], "hashes": hashes,
            "system": platform.system(), "machine": platform.machine(),
            "python": platform.python_version()}


def validate(config, digest, revision):
    if (not SHA.fullmatch(digest) or integration.digest(integration.canonical(config)) != digest
            or not re.fullmatch(r"[0-9a-f]{40}", revision)):
        raise ValueError("release identity differs")
    expected = dict(schema=SCHEMA, repository=REPOSITORY, issue=101,
                    runner_revision=revision, dispatch_authorised=True,
                    additional_expenditure_aud=0, paid_fallback=False,
                    holdout_sha256=local_candidate.HOLDOUT_SHA256,
                    plan_sha256=integration.digest(integration.canonical(plan.plan())))
    if type(config.get("additional_expenditure_aud")) is not int or any(config.get(k) != v for k, v in expected.items()):
        raise ValueError("unapproved release")
    if (not SHA.fullmatch(config.get("grader_release_sha256", ""))
            or not re.fullmatch(r"[0-9a-f]{40}", config.get("grader_revision", ""))):
        raise ValueError("evaluator not bound")
    arms = config["arms"]
    if set(arms) != {local_candidate.arm_key(*a) for a in plan.ARMS}:
        raise ValueError("incomplete arm dispositions")
    eligible = set()
    for agent, model in plan.ARMS:
        arm = arms[local_candidate.arm_key(agent, model)]
        if arm.get("status") == "unavailable":
            if not arm.get("reason"):
                raise ValueError("missingness reason absent")
            continue
        requested = integration.ROUTES.get(model)
        if (model not in ("super", "ultra") or arm.get("status") != "qualified"
                or arm.get("requested_model") != requested
                or arm.get("served_model") not in ({requested, release.ALIAS} if model == "super" else {requested})
                or arm.get("free_only") is not True or arm.get("paid_fallback") is not False
                or any(not SHA.fullmatch(arm.get(k, "")) for k in
                       ("environment_sha256", "synthetic_probe_sha256", "accepted_live_evidence_sha256", "free_eligibility_evidence_sha256"))):
            raise ValueError("arm qualification differs")
        eligible.add((agent, model))
    if not eligible:
        raise ValueError("no eligible hosted arms")
    return eligible


def activation(env):
    raw = env["PHASE2B_RELEASE_JSON"].encode()
    config = json.loads(raw)
    if integration.canonical(config) != raw:
        raise ValueError("noncanonical release")
    digest = env["PHASE2B_APPROVED_RELEASE_SHA256"]
    eligible = validate(config, digest, env["GITHUB_SHA"])
    if (env["GITHUB_REPOSITORY"] != REPOSITORY or env["GITHUB_RUN_ATTEMPT"] != "1"
            or not re.fullmatch(r"[1-9][0-9]*", env["GITHUB_RUN_ID"])
            or not re.fullmatch(r"b-(?:[1-9]|[1-4][0-9])", env["PHASE2B_ORDINAL"])):
        raise ValueError("hosted activation mismatch")
    ordinal = int(env["PHASE2B_ORDINAL"][2:])
    if ordinal > 48:
        raise ValueError("ordinal out of range")
    cell = plan.plan()["cells"][ordinal-1]
    ident = local_ledger.identity(digest, cell)
    if (cell["agent"], cell["model"]) not in eligible or ident["attempt_id"] != env["PHASE2B_ATTEMPT_ID"]:
        raise ValueError("cell not authorised")
    return config, ident


def main():
    op = sys.argv[1]
    cli = Path(os.environ["RUNNER_TEMP"]) / "cli"
    if op == "environment":
        receipt = environment(cli, os.environ["SCREEN_AGENT"])
        print(integration.canonical(receipt).decode())
        return
    config, ident = activation(os.environ)
    cell = ident["cell"]
    agent, model = cell["agent"], cell["model"]
    if op == "preflight":
        with Path(os.environ["GITHUB_ENV"]).open("a") as f:
            f.write("SCREEN_AGENT=" + agent + "\n")
        return
    if op != "candidate":
        raise ValueError("unknown runner operation")
    receipt = environment(cli, agent)
    if integration.digest(integration.canonical(receipt)) != config["arms"][local_candidate.arm_key(agent, model)]["environment_sha256"]:
        raise ValueError("HOLD: hosted environment differs")
    key = os.environ.pop("PILOT_API_KEY", "")
    if not key:
        raise ValueError("HOLD: approved free NVIDIA secret missing")
    # Match the existing per-agent CLI layout without copying the executable.
    cli_root = cli.parent / "phase2b-cli"
    cli_root.mkdir()
    (cli_root / agent).symlink_to(cli, target_is_directory=True)
    evidence = Path(os.environ["RUNNER_TEMP"]) / "phase2b-evidence"
    evidence.mkdir(mode=0o700)
    result = local_candidate._candidate(ident, evidence, config, cli_root, key,
                                        run_id=os.environ["GITHUB_RUN_ID"], environment_receipt=receipt)
    integration.persist(evidence / "terminal.json", integration.canonical(result))
    print(result["status"])
    if result["hold"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
