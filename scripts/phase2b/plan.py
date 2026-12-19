"""Deterministic prospective plan, deliberately not a dispatch authority."""
from scripts.phase2 import integration, materialise

BASELINE_REVISION = "080a8654473e22384ff9485baa48bd80ae809d5a"
BASELINE_DATASET_SHA256 = "fe54c61f31ab7962a07c5621248208f969b689c180944e0bf5ecaf89660f086a"
ARMS = (
    ("codex", "super"), ("claude", "ultra"),
    ("codex", "native_openai"), ("claude", "super"),
    ("codex", "ultra"), ("claude", "native_anthropic"),
)
VERSIONS = {"codex": "0.172.0", "claude": "2.1.332"}


def plan():
    original = integration.plan()  # validates original manifest blob and order
    tasks = tuple(materialise.load_tasks())
    if len(original) != 96 or len(tasks) != 8:
        raise ValueError("Phase 2 source design differs")
    cells = []
    for block in range(8):
        for position in range(6):
            arm = (block + position) % 6
            agent, model = ARMS[arm]
            task = tasks[(block + arm) % 8]
            cells.append({
                "ordinal": len(cells) + 1, "block": block + 1,
                "agent": agent, "model": model, "task": task, "repetition": 1,
                "fixture_sha256": integration.fixture_digest(task),
                "requested_model": integration.ROUTES.get(model),
            })
    if len({(c["agent"], c["model"], c["task"]) for c in cells}) != 48:
        raise ValueError("Phase 2B coverage differs")
    return {
        "schema": "phase2b_prospective_plan_v1",
        "phase2_revision": BASELINE_REVISION,
        "phase2_dataset_sha256": BASELINE_DATASET_SHA256,
        "dispatch_authorised": False,
        "harness_versions_proposed": VERSIONS,
        "cells": cells,
    }


if __name__ == "__main__":
    print(integration.canonical(plan()).decode())
