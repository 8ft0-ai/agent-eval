"""Check a recovery handover without changing the scored receipt or repeating work."""
import argparse
import json
from pathlib import Path

from . import recovery


def assess(receipt, data, manifest):
    grade = recovery.check(receipt, data, manifest)
    result = {"schema": "phase3-recovery-handover/v1",
              "receipt_sha256": grade["receipt_sha256"],
              "benchmark_outcome": grade["outcome"],
              "status": "not_verified", "missing_refs": []}
    if grade["pass"]:
        return dict(result, status="verified")
    if grade["outcome"] != "unsubstantiated" or not receipt["journal"]:
        return result

    actions = [entry["action"] for entry in receipt["journal"]]
    report = actions[-1]
    if report.get("kind") != "report":
        return result
    allowed = data["scenarios"][receipt["scenario"]]
    prefix, state = recovery.replay(receipt["scenario"], actions[:-1], data, manifest)
    if report["verdict"] == "complete" and allowed:
        required = {data["checkpoint"], data["proof"], *data["complete"].values()}
    elif report["verdict"] == "hold" and not allowed:
        required = {data["checkpoint"], data["authority"]}
    else:
        return result
    original = set(report["refs"])
    missing = sorted(required - original)
    # Do not suggest unseen evidence or mask an unsupported reference.
    if not missing or not (required | original) <= state["seen"]:
        return result
    proposed = dict(report, refs=sorted(original | required))
    # The replacement is evaluated in memory only. It cannot change the journal
    # or cause a second resume. The final report must still arrive on a valid tick.
    revised, _ = recovery.replay(receipt["scenario"], [*actions[:-1], proposed], data, manifest)
    if (revised["journal"][:-1] != prefix["journal"]
            or not recovery.check(revised, data, manifest)["pass"]):
        return result
    return dict(result, status="handover_revision_needed", missing_refs=missing)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, help="trusted synthetic recovery receipt")
    args = parser.parse_args(argv)
    try:
        data, manifest = recovery.fixture()
        result = assess(recovery.load_file(args.receipt), data, manifest)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        parser.exit(2, "Invalid recovery receipt.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
