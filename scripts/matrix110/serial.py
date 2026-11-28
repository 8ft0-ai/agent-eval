#!/usr/bin/env python3
"""Resumable, strictly serial GitHub-hosted agent/model benchmark (#110).

Uses existing gh authentication, public runner workflow and private grader.
Never reads NVIDIA credentials or executes candidate patches on this host.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

PUBLIC = "8ft0-ai/agent-eval"
PRIVATE = "8ft0-ai/opencode-eval"
RUNNER = ""  # Frozen to current public main on the first dispatch; then journal-pinned.
PUBLIC_WORKFLOW = "hosted-nemotron.yml"
PUBLIC_REF = "runner-110-v1"  # Immutable tag: publishing new results on main cannot change the runner.
PRIVATE_WORKFLOW = "grade-candidate.yml"
AGENTS = ("opencode", "mini", "cline", "goose", "pi", "copilot",
          "claude", "continue", "qwen", "codex", "aider")
MODELS = ("ultra", "lightning", "bolt", "super", "minimax")
TASKS = (
    "root_cause.relay_request_correlation_001",
    "feature.minimal_report_format_001",
    "review.unsigned_observer_token_001",
    "recovery.stale_handover_001",
    "diagnostics.ci_failure_investigation_001",
    "refactor.backwards_compatible_api_001",
    "security.auth_boundary_repair_001",
    "performance.incremental_regression_001",
)
TERMINAL = {"graded", "ungradeable", "grade_failed", "held"}


def gh(*args, json_result=False):
    proc = subprocess.run(("gh", *args), capture_output=True, text=True, timeout=60)
    if proc.returncode:
        raise RuntimeError(f"GitHub operation failed (exit={proc.returncode}): {args[0:3]}")
    return json.loads(proc.stdout) if json_result else proc.stdout.strip()


def head(repo):
    ref = PUBLIC_REF if repo == PUBLIC else "main"
    return gh("api", f"repos/{repo}/commits/{ref}", "--jq", ".sha")


def runs(repo, workflow):
    return gh("run", "list", "-R", repo, "--workflow", workflow,
              "--limit", "50", "--json", "databaseId,event,headSha,status,conclusion",
              json_result=True)


def current_run_id(repo, workflow, baseline, sha):
    candidates = sorted(
        [r["databaseId"] for r in runs(repo, workflow)
         if r["databaseId"] > baseline and r["event"] == "workflow_dispatch"
         and r["headSha"] == sha]
    )
    if len(candidates) > 1:
        raise RuntimeError(f"Ambiguous new workflow runs: {len(candidates)}")
    return candidates[0] if candidates else None


def render(state):
    """Public-safe coverage and evidence links from the resumable journal."""
    records = state.get("cells", {})
    lines = [
        "# Engineering matrix #110",
        "",
        "Governing issue: https://github.com/8ft0-ai/opencode-eval/issues/110",
        "Historical model-only scores: https://github.com/8ft0-ai/opencode-eval/blob/main/reports/issue104/results.md",
        "",
        "Runner SHA: " + state.get("runner_sha", "not set"),
        "Private grader SHA: " + state.get("grader_sha", "not set"),
        "Mechanical points /90; ungradeable is not zero. Single attempts do not establish rankings.",
        "",
        "## Agent by model: gradeable / attempted",
        "",
        "| Agent | " + " | ".join(MODELS) + " |",
        "|---|" + "|".join("---:" for _ in MODELS) + "|",
    ]
    for agent in AGENTS:
        cols = []
        for model in MODELS:
            group = [v for v in records.values() if v.get("agent") == agent and v.get("model") == model]
            cols.append(str(sum(v.get("status") == "graded" for v in group)) + "/" +
                        str(sum(v.get("status") in {"graded", "ungradeable", "grade_failed"} for v in group)))
        lines.append("| " + agent + " | " + " | ".join(cols) + " |")
    lines.extend(["", "## Individual attempts", "",
                   "| Model | Agent | Task | Grade | Clean | Identity | Provider codes | Public run | Private grade |",
                  "|---|---|---|---:|---|---|---|---|---|"])
    for key in sorted(records):
        r = records[key]
        if not r.get("public_id"):
            continue
        score = (str(r["score"]) + "/90" if r.get("status") == "graded"
                 else "UG" if r.get("status") == "ungradeable" else "pending")
        statuses = r.get("provider_statuses") or []
        provider = ",".join(map(str, sorted(set(statuses), key=str))) if statuses else "unknown"
        clean = "yes" if r.get("clean_exit") is True else "no" if r.get("clean_exit") is False else "unknown"
        public = "[run](https://github.com/" + PUBLIC + "/actions/runs/" + str(r["public_id"]) + ")"
        private = ("[grade](https://github.com/" + PRIVATE + "/actions/runs/" + str(r["grade_id"]) + ")"
                   if r.get("grade_id") else "—")
        lines.append("| " + " | ".join((r["model"], r["agent"], r["task"], score,
                                         clean, r.get("model_identity") or "unknown", provider, public, private)) + " |")
    lines.extend(["", "Absent combinations remain unscored. Historical cohorts are not combined."])
    for model, why in sorted(state.get("model_holds", {}).items()):
        lines.append("Provider hold: " + model + " — " + why)
    lines.append("")
    return "\n".join(lines)


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)
    report = path.with_suffix(".md")
    report_tmp = report.with_suffix(".md.pending")
    report_tmp.write_text(render(state))
    os.replace(report_tmp, report)


def wait_for_run(repo, run_id):
    # Existing hosted job limits: 20 minutes public, 35 minutes private.
    start = time.monotonic()
    while time.monotonic() - start < 40 * 60:
        record = gh("run", "view", str(run_id), "-R", repo,
                    "--json", "status,conclusion,headSha,event", json_result=True)
        if record["status"] == "completed":
            return record
        time.sleep(12)
    raise RuntimeError(f"Workflow run did not complete within the 40-minute readback limit: {run_id}")


def submit(state, path, cell, prefix, repo, workflow, sha, fields):
    id_key, base_key, phase_key = prefix + "_id", prefix + "_baseline", "status"
    if cell.get(id_key):
        return cell[id_key]
    if base_key not in cell:
        cell[base_key] = max((r["databaseId"] for r in runs(repo, workflow)), default=0)
        cell[phase_key] = prefix + "_dispatch_intent"
        save(path, state)
        gh("workflow", "run", workflow, "-R", repo, "--ref", PUBLIC_REF if repo == PUBLIC else "main",
           *(arg for key, value in fields.items() for arg in ("-f", f"{key}={value}")))
        cell[phase_key] = prefix + "_dispatched"
        save(path, state)
    # A resumed intent is never dispatched a second time. Reconcile its GitHub run.
    start = time.monotonic()
    while time.monotonic() - start < 150:
        run_id = current_run_id(repo, workflow, cell[base_key], sha)
        if run_id:
            cell[id_key] = run_id
            cell[phase_key] = prefix + "_running"
            save(path, state)
            return run_id
        time.sleep(8)
    raise RuntimeError(f"Dispatch unresolved; no retry sent. Cell requires run reconciliation: {prefix}")


def public_receipt(cell, public_id):
    with tempfile.TemporaryDirectory(prefix="matrix110-public-") as folder:
        gh("run", "download", str(public_id), "-R", PUBLIC, "-D", folder,
           "-n", f"screen-{cell['agent']}-{public_id}-1")
        root = Path(folder)
        receipt = json.loads((root / "run.json").read_text())
        expected = dict(run_id=str(public_id), source_revision=RUNNER,
                        task=cell["task"], agent=cell["agent"],
                        model_profile=cell["model"], mode="score",
                        provider="NVIDIA", request_limit=128,
                        execution_policy="circuit_breakers_v1")
        for key, value in expected.items():
            if receipt.get(key) != value:
                raise RuntimeError(f"Public receipt rejected: {key}")
        fields = ("version", "requested_model", "reported_models", "upstream_requests",
                  "provider_statuses", "agent_exit", "clean_exit", "patch_withheld",
                  "failure_categories", "agent_duration_seconds", "usage_by_request",
                  "local_budget_rejections", "agent_step_limit")
        for field in fields:
            cell[field] = receipt.get(field)
        return (root / "result.patch").is_file()


def private_grade(cell, grade_id):
    with tempfile.TemporaryDirectory(prefix="matrix110-grade-") as folder:
        gh("run", "download", str(grade_id), "-R", PRIVATE, "-D", folder,
           "-n", f"private-grading-{grade_id}-1")
        grade_file = Path(folder) / str(cell["public_id"]) / "grade.json"
        receipt = json.loads(grade_file.read_text())
        if (str(receipt.get("run_id")) != str(cell["public_id"])
                or receipt.get("task") != cell["task"]
                or receipt.get("agent") != cell["agent"]
                or receipt.get("runner_revision") != RUNNER):
            raise RuntimeError("Private grader receipt identity mismatch")
        return {
            "score": receipt.get("mechanical_points"),
            "mechanical_max": receipt.get("mechanical_max"),
            "model_identity": receipt.get("model_identity"),
            "grade_run": grade_id,
        }


def execute(state, path, cell, grader_sha):
    public_id = submit(state, path, cell, "public", PUBLIC, PUBLIC_WORKFLOW, RUNNER,
                       dict(task=cell["task"], screen_agent=cell["agent"],
                            screen_phase="score", screen_model=cell["model"],
                            provider="NVIDIA"))
    result = wait_for_run(PUBLIC, public_id)
    if result["headSha"] != RUNNER or result["event"] != "workflow_dispatch":
        raise RuntimeError("Public workflow provenance mismatch")
    cell["public_conclusion"] = result["conclusion"]
    save(path, state)
    admissible = public_receipt(cell, public_id)
    if not admissible:
        cell["status"] = "ungradeable"
        cell["reason"] = cell.get("patch_withheld") or "missing_source_patch"
        save(path, state)
        return
    grade_id = submit(state, path, cell, "grade", PRIVATE, PRIVATE_WORKFLOW, grader_sha,
                      dict(run_id=public_id, task_id=cell["task"], source_repo=PUBLIC))
    result = wait_for_run(PRIVATE, grade_id)
    if result["headSha"] != grader_sha or result["event"] != "workflow_dispatch":
        raise RuntimeError("Private workflow provenance mismatch")
    if result["conclusion"] != "success":
        cell["status"] = "grade_failed"
        cell["reason"] = f"private_workflow_{result['conclusion']}"
    else:
        cell.update(private_grade(cell, grade_id))
        cell["status"] = "graded"
    save(path, state)


def cells(agents, models, pilot):
    tasks = TASKS[:1] if pilot else TASKS
    for model in models:
        for agent in agents:
            for task in tasks:
                yield model + "/" + agent + "/" + task, model, agent, task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--agents", default=",".join(AGENTS))
    parser.add_argument("--models", default="ultra,lightning,bolt")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--max-cells", type=int, default=0,
                        help="New cells to process; 0 = all selected eligible cells")
    args = parser.parse_args()
    agents, models = args.agents.split(","), args.models.split(",")
    if not agents or not models or any(a not in AGENTS for a in agents) or any(m not in MODELS for m in models):
        parser.error("unsupported agent/model (fixed allowlists only)")
    if len(set(agents)) != len(agents) or len(set(models)) != len(models):
        parser.error("duplicate agent/model")
    if args.max_cells < 0:
        parser.error("max-cells must be non-negative")
    global RUNNER
    state = json.loads(args.state.read_text()) if args.state.exists() else {"schema": 1, "cells": {}}
    RUNNER = state.get("runner_sha") or head(PUBLIC)
    if head(PUBLIC) != RUNNER:
        raise RuntimeError("Public runner tag changed; freeze a new policy cohort before dispatch")
    grader_sha = head(PRIVATE)
    if state.get("runner_sha", RUNNER) != RUNNER:
        raise RuntimeError("Existing journal belongs to another runner cohort")
    if state.get("grader_sha", grader_sha) != grader_sha:
        raise RuntimeError("Private grader changed; verify before continuing")
    state["runner_sha"], state["grader_sha"] = RUNNER, grader_sha
    save(args.state, state)
    processed = 0
    for key, model, agent, task in cells(agents, models, args.pilot):
        if model in state.get("model_holds", {}):
            continue
        cell = state["cells"].setdefault(key, dict(agent=agent, model=model, task=task))
        if cell.get("status") in TERMINAL:
            continue
        if args.max_cells and processed >= args.max_cells:
            break
        save(args.state, state)
        print(f"RUN {key}", flush=True)
        try:
            execute(state, args.state, cell, grader_sha)
        except Exception as exc:
            cell["last_error"] = str(exc)[:250]
            save(args.state, state)
            raise  # fail closed; never repeat an ambiguous dispatch
        processed += 1
        # Persistent model-route throttling pauses that model, not other models.
        statuses = cell.get("provider_statuses") or []
        if cell.get("status") != "graded" and sum(s in (429, 503) for s in statuses) >= 3:
            state.setdefault("model_holds", {})[model] = (
                "three or more upstream 429/503 outcomes without a grade; "
                "review model route before resuming")
            save(args.state, state)
        print(f"END {key}: {cell.get('status')} {cell.get('score','—')}/90", flush=True)
    print(f"Processed {processed} new cells; journal {args.state}", flush=True)


if __name__ == "__main__":
    main()
