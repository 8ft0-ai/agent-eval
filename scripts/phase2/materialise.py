"""Prospective fixture materialisation only; no candidate execution or dispatch."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = ROOT / "tasks/phase2/candidate-fixtures.json"

def load_tasks():
    data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    if data["schema"] != "phase2_public_fixture_candidates_v1" or data["status"] != "not_frozen":
        raise ValueError("unsupported fixture catalogue")
    tasks = {}
    for task in data["tasks"]:
        ident = task["id"]
        if not re.fullmatch(r"phase2\.[a-z_]+", ident) or ident in tasks:
            raise ValueError("invalid task identity")
        files = task["files"]
        if not task["instructions"].strip() or "test_smoke.py" not in files or len(files) < 3:
            raise ValueError("incomplete fixture")
        for name, source in files.items():
            if not re.fullmatch(r"[a-z_]+\.py", name) or not isinstance(source, str):
                raise ValueError("invalid source file")
            compile(source, name, "exec")
        tasks[ident] = task
    if len(tasks) != 8:
        raise ValueError("incomplete portfolio")
    return tasks

def materialise(task_id, destination):
    """Write one public starter into a new directory; never include grader data."""
    task = load_tasks()[task_id]
    target = Path(destination)
    target.mkdir(parents=False, exist_ok=False)
    (target / "README.md").write_text(task["instructions"] + "\n", encoding="utf-8")
    for name, source in task["files"].items():
        (target / name).write_text(source, encoding="utf-8")
    return target

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=sorted(load_tasks()))
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    materialise(args.task, args.destination)
