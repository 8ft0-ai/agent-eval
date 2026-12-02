"""Read-only v11 cohort registration. No candidate dispatch or receipt writes."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v10_reviewed_batch as v10

RUNNER = "20525640c5379226e89f4e39feb2ce91114692c6"
TAG = "standalone-public-v11"
CONFIGURATION = "full-440-v11-remaining-20261202"
ATTEMPTED = 152
PENDING = 288
QUEUE_SHA256 = "fe6ce8225237e92cb4f6934447c99e93b1c85f033a97c290fa2a005870ef6d7b"
HELD_ID = "1872c07d2e5e0837b94c72e6"

def hold(message):
    raise RuntimeError("HOLD: v11 registration " + message)

def frozen_queue():
    """Verify the original 152 first-pass dispositions and derive the v11 suffix."""
    prior = m.verified_prior_105_completed_keys()
    ordered = [(i, c) for i, c in m.queue(
        m.AGENTS, m.MODELS, m.TASKS, 1, m.V10_RUNNER_REVISION,
        m.V10_REMAINING_CONFIGURATION) if m.combination_key(c) not in prior]
    prefix = ordered[:ATTEMPTED - 105]
    if len(prior) != 105 or len(ordered) != 335 or prefix[-1][0] != HELD_ID:
        hold("historical queue mismatch")
    root = m.ROOT
    if subprocess.run(["git", "merge-base", "--is-ancestor", RUNNER, "HEAD"],
                      cwd=root, capture_output=True, timeout=20).returncode:
        hold("accepted runner baseline not an ancestor")
    protected = [f"results/{folder}/{ident}{suffix}"
                 for ident, _ in prefix
                 for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                        ("telemetry", ".jsonl"))]
    if subprocess.run(["git", "diff", "--quiet", RUNNER, "HEAD", "--", *protected],
                      cwd=root, capture_output=True, timeout=20).returncode:
        hold("accepted v10 evidence changed")
    if subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *protected],
                      cwd=root, capture_output=True, timeout=20).returncode:
        hold("working evidence differs from committed baseline")
    expected = dict(prefix)
    seen = set()
    statuses = Counter()
    for path in (root / "results/attempts").glob("*.json"):
        record = json.loads(path.read_text())
        if record.get("configuration") != m.V10_REMAINING_CONFIGURATION:
            continue
        ident = path.stem
        if ident not in expected or path.is_symlink() or record.get("attempt_id") != ident:
            hold("unexpected v10 attempt")
        if any(record.get(k) != v for k, v in expected[ident].items()):
            hold("v10 configuration mismatch")
        if ident == HELD_ID:
            # Preserve the valid grade and the *unresolved* operational failure.
            # No scientific-terminal exception is granted to the old controller.
            telemetry = root / "results/telemetry" / (ident + ".jsonl")
            patch = root / "results/patches" / (ident + ".patch")
            if (record.get("status") != "graded" or record.get("agent_exit") != 125
                    or record.get("termination_reason") != "request_budget_exhausted"
                    or record.get("failure_categories") != ["upstream_transient", "local_budget_exhausted"]
                    or record.get("requests") != 128
                    or Counter(record.get("provider_statuses", [])) != {200: 15, 429: 113}
                    or record.get("model_identity_qualification") != "provider_response_exact"
                    or record.get("requested_model") != v10.STANDING_MODELS["lightning"]
                    or record.get("reported_models") != [record.get("requested_model")]
                    or record.get("clean_exit") is not False
                    or record.get("workflow_conclusion") != "failure"
                    or not telemetry.is_file() or telemetry.is_symlink()
                    or not patch.is_file() or patch.is_symlink()
                    or sha256(telemetry.read_bytes()).hexdigest() != record.get("telemetry_sha256")
                    or sha256(patch.read_bytes()).hexdigest() != record.get("patch_sha256")
                    or m.verified_public_grade(record.get("grade"), record["task"],
                                               record["patch_sha256"]) != "graded"
                    or record["grade"].get("score_percent") != 100):
                hold("unresolved provider-held receipt changed")
            events = m.validate_telemetry(telemetry.read_bytes(), {
                "hash": record["telemetry_sha256"], "events": record["telemetry_event_count"],
                "llm_attempts": 128, "run_id": str(record["run_id"]),
                "source_revision": m.V10_RUNNER_REVISION, "provider": "NVIDIA",
                "requested_model": record["requested_model"]})
            llm = [e["data"] for e in events if e["event_type"] == "llm"]
            if [e["status"] for e in llm] != record["provider_statuses"]:
                hold("held provider ledger mismatch")
            final_by_request = {e["logical_request"]: e["status"] for e in llm}
            if len(final_by_request) != 49 or sum(s != 200 for s in final_by_request.values()) != 34:
                hold("held logical request census mismatch")
        elif ident == v10.RECOVERY_STOPPED_ID:
            v10._verified_rejected_receipt(m, ident, expected[ident])
        else:
            v10._verified_scientific_terminal(m, ident, expected[ident])
        statuses[record["status"]] += 1
        seen.add(ident)
    if seen != set(expected) or statuses != {"graded": 45, "ungradeable": 2}:
        hold("v10 historical disposition census mismatch")
    accepted = prior | {m.combination_key(c) for _, c in prefix}
    pending = [(i, c) for i, c in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
               RUNNER, CONFIGURATION) if m.combination_key(c) not in accepted]
    if (len(accepted) != ATTEMPTED or len(pending) != PENDING
            or len({i for i, _ in pending}) != PENDING
            or sha256(("\n".join(i for i, _ in pending) + "\n").encode()).hexdigest() != QUEUE_SHA256):
        hold("frozen remaining queue mismatch")
    return pending

if __name__ == "__main__":
    pending = frozen_queue()
    print("PASS: 152 immutable prior dispositions, 288 untouched v11 combinations")
    print("QUEUE_SHA256", QUEUE_SHA256)
    print("ROUTES", dict(Counter(c["model"] for _, c in pending)))
    print("NEXT", pending[0][0], pending[0][1]["agent"], pending[0][1]["task"])
