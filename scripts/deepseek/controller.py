"""Fixed 24-cell DeepSeek cohort; reuse trusted standalone collector and master lock."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.matrix110 import standalone as m

TAG = "standalone-deepseek-v1"
CONFIG = "deepseek-24-v1-20261208"
MODELS = ("lightning", "ultra", "super")

def plan(sha):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("invalid runner SHA")
    return list(m.queue(("deepseek",), MODELS, m.TASKS, 1, sha, CONFIG))

def run(sha, dry_run=False):
    cells = plan(sha)
    if dry_run:
        for ident, config in cells:
            print(ident, config["model"], config["task"])
        return
    if (m.REF != TAG or os.environ.get("DEEPSEEK_RUNNER_SHA") != sha
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("DEEPSEEK_SCORED_AUTHORISED") != "true"):
        raise RuntimeError("HOLD: exact first-attempt main authority required")
    repository = m.repo()
    if m.revision(repository) != sha:
        raise RuntimeError("HOLD: runner pin missing or moved")
    m.WORKFLOW = "deepseek-scored.yml"
    # Check complete cohort before making any dispatch, including foreign IDs.
    expected = dict(cells)
    for path in (ROOT / "results/attempts").glob("*.json"):
        record = json.loads(path.read_text())
        if record.get("configuration") != CONFIG:
            continue
        ident = path.stem
        if (ident not in expected or record.get("attempt_id") != ident
                or any(record.get(k) != v for k,v in expected[ident].items())):
            raise RuntimeError("HOLD: inconsistent cohort receipt")
        if record.get("status") not in {"graded", "ungradeable"}:
            raise RuntimeError("HOLD: unresolved or blocked cohort receipt; no replay")
    for ident, config in cells:
        path = ROOT / "results/attempts" / (ident + ".json")
        if path.exists():
            continue
        if m.revision(repository) != sha:
            raise RuntimeError("HOLD: moved runner tag")
        record = {"attempt_id": ident, **config, "status": "planned"}
        m.evaluate(repository, ident, record, sha, path, publish=True)
        hold = m.provider_hold_reason(record)
        if record.get("termination_reason") == "provider_transient_exhausted":
            hold = "upstream_transient_exhausted"
        if hold:
            record["status"] = "provider_blocked"
            record["reason"] = hold
            m.save(path, record, True)
        if record["status"] not in {"graded", "ungradeable"}:
            raise RuntimeError("HOLD: " + record["status"])
        print(ident, record["status"], flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sha", required=True)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    run(a.sha, a.dry_run)
