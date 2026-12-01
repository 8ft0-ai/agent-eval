"""Reviewed, immutable v10 release manifests; at most 16 serial cells per job.

A batch may contain up to 64 reviewed cells, split into explicit chunks.
This module does not schedule follow-on runs or grant inference authority.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


MANIFEST_RELATIVE_PATH = "scripts/matrix110/v10_reviewed_batch.json"
SCHEMA = "v10_reviewed_batch_v1"
MAX_BATCH = 64
MAX_CELLS_PER_RUN = 16

# One scientific exception, not a general ungradeable bypass. The original
# rejected source edit and its complete evidence stay immutable and ungraded.
RECOVERY_STOPPED_ID = "db7cfb6684f4762e4d46c479"
RECOVERY_STOPPED_INDEX = 8
RECOVERY_FIRST_PENDING_INDEX = 9
RECOVERY_REJECTED_RECEIPT_SHA256 = "0cbc86e951b9c46d6ce5e53611d236e15e545952bcbcef23e30015f208995949"
RECOVERY_REJECTED_TELEMETRY_SHA256 = "c716912e8a87df3f7689926a2dab5c58dc8163c374c7d06d038fcaf5dd7b2a0f"
RECOVERY_RESULT_BASELINE = "d94a0c3675e4f1444c958cc16446e8698e1b4e5b"
RECOVERY_FORBIDDEN_PATHS = (
    "tests/test_authorised.py",
    "visible_tests/test_security_boundary.py",
)
FIELDS = frozenset({
    "schema", "batch_id", "baseline_commit", "accepted_first_passes",
    "configuration", "runner_revision", "max_cells_per_run", "attempt_ids",
})


def _fail(message):
    raise RuntimeError("HOLD: reviewed v10 batch " + message)


def _verified_receipt(m, ident, expected):
    """A persisted batch result is a genuine, clean terminal grade or a HOLD."""
    path = m.ROOT / "results/attempts" / (ident + ".json")
    if not path.is_file():
        _fail("missing required earlier-chunk receipt: " + ident)
    try:
        record = json.loads(path.read_text())
    except (OSError, ValueError):
        _fail("invalid persisted receipt: " + ident)
    grade = record.get("grade")
    patch_digest = record.get("patch_sha256")
    telemetry_digest = record.get("telemetry_sha256")
    if (record.get("attempt_id") != ident
            or any(record.get(field) != value for field, value in expected.items())
            or record.get("status") != "graded"
            or record.get("clean_exit") is not True
            or record.get("agent_exit") != 0
            or record.get("model_identity_qualification") != "provider_response_exact"
            or record.get("reported_models") != [record.get("requested_model")]
            or record.get("failure_categories")
            or type(record.get("run_id")) is not int
            or record["run_id"] <= 0
            or type(record.get("requests")) is not int
            or record["requests"] <= 0
            or record.get("provider_statuses") != [200] * record["requests"]
            or not isinstance(grade, dict)
            or not isinstance(patch_digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", patch_digest)
            or not isinstance(telemetry_digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", telemetry_digest)
            or not isinstance(record.get("grade_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", record["grade_sha256"])
            or m.provider_hold_reason(record) is not None):
        _fail("invalid or unresolved persisted receipt: " + ident)
    m.verified_public_grade(grade, expected["task"], patch_digest)
    for folder, suffix, digest in (
        ("patches", ".patch", patch_digest),
        ("telemetry", ".jsonl", telemetry_digest),
    ):
        evidence = m.ROOT / "results" / folder / (ident + suffix)
        if not evidence.is_file() or sha256(evidence.read_bytes()).hexdigest() != digest:
            _fail("persisted evidence digest mismatch: " + ident)
    return record


def _verified_rejected_receipt(m, ident, expected):
    """Only the exact accepted ninth source rejection is a terminal no-replay outcome.

    This exception never supplies a grade or authorises any prohibited source
    modification. It only permits the separately approved next seven to run.
    """
    if ident != RECOVERY_STOPPED_ID:
        _fail("unrecognised source-rejected exception")
    path = m.ROOT / "results/attempts" / (ident + ".json")
    if not path.is_file():
        _fail("missing immutable ninth rejection receipt")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != RECOVERY_REJECTED_RECEIPT_SHA256:
        _fail("ninth rejection receipt bytes changed")
    try:
        record = json.loads(raw)
    except ValueError:
        _fail("invalid ninth rejection JSON")
    if (record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in expected.items())
            or record.get("runner_revision") != m.V10_RUNNER_REVISION
            or record.get("status") != "ungradeable"
            or record.get("reason") != "non_source_changes"
            or record.get("failure_categories") != ["source_rejected"]
            or record.get("non_source_change_count") != 2
            or record.get("non_source_paths") != list(RECOVERY_FORBIDDEN_PATHS)
            or record.get("non_source_paths_omitted") != 0
            or record.get("grade") is not None
            or record.get("grade_sha256") is not None
            or record.get("patch_sha256") is not None
            or record.get("agent_exit") != 0
            or record.get("clean_exit") is not True
            or record.get("model_identity_qualification") != "provider_response_exact"
            or record.get("reported_models") != [record.get("requested_model")]
            or record.get("requested_model") != "nvidia/nemotron-3.5-lightning-30b-a3b"
            or record.get("run_id") != 46629410456
            or record.get("dispatch_baseline") != 46628715589
            or record.get("workflow_conclusion") != "failure"
            or record.get("requests") != 38
            or record.get("provider_statuses") != [200] * 38
            or record.get("telemetry_sha256") != RECOVERY_REJECTED_TELEMETRY_SHA256
            or record.get("candidate_telemetry_sha256") != RECOVERY_REJECTED_TELEMETRY_SHA256):
        _fail("ninth scientific source-rejection identity or classification changed")
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    if (not telemetry.is_file() or
            sha256(telemetry.read_bytes()).hexdigest() != RECOVERY_REJECTED_TELEMETRY_SHA256):
        _fail("ninth immutable telemetry missing or changed")
    if (m.ROOT / "results/patches" / (ident + ".patch")).exists():
        _fail("ninth source-rejected patch must never be accepted")
    return record


def _verify_recovery_baseline(m, first_eight, rejected_id):
    """Protect the nine already-attempted results across any recovery patch."""
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", RECOVERY_RESULT_BASELINE, "HEAD"],
        cwd=m.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=20,
    ).returncode:
        _fail("accepted nine-attempt snapshot is not an ancestor")
    protected = []
    for ident in first_eight:
        protected += [
            f"results/attempts/{ident}.json",
            f"results/patches/{ident}.patch",
            f"results/telemetry/{ident}.jsonl",
        ]
    protected += [
        f"results/attempts/{rejected_id}.json",
        f"results/telemetry/{rejected_id}.jsonl",
    ]
    if subprocess.run(
        ["git", "diff", "--quiet", RECOVERY_RESULT_BASELINE, "HEAD", "--", *protected],
        cwd=m.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=20,
    ).returncode:
        _fail("accepted nine-attempt evidence changed from frozen baseline")


def verify(m, chunk_index, requested_max, dry_run, *, recovery_seven=False):
    """Validate exact manifest, 129+ immutable history, and selected chunk."""
    manifest_path = m.ROOT / MANIFEST_RELATIVE_PATH
    raw = manifest_path.read_bytes()
    digest = sha256(raw).hexdigest()
    try:
        manifest = json.loads(raw)
    except ValueError:
        _fail("manifest JSON invalid")
    if not isinstance(manifest, dict) or set(manifest) != FIELDS:
        _fail("manifest schema fields invalid")
    ids = manifest["attempt_ids"]
    accepted = manifest["accepted_first_passes"]
    limit = manifest["max_cells_per_run"]
    if (manifest["schema"] != SCHEMA
            or not isinstance(manifest["batch_id"], str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{5,63}", manifest["batch_id"])
            or not isinstance(manifest["baseline_commit"], str)
            or not re.fullmatch(r"[0-9a-f]{40}", manifest["baseline_commit"])
            or manifest["runner_revision"] != m.V10_RUNNER_REVISION
            or manifest["configuration"] != m.V10_REMAINING_CONFIGURATION
            or type(accepted) is not int or not 129 <= accepted < 440
            or type(limit) is not int or not 1 <= limit <= MAX_CELLS_PER_RUN
            or not isinstance(ids, list) or not 1 <= len(ids) <= MAX_BATCH
            or not all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{24}", x) for x in ids)
            or len(set(ids)) != len(ids)):
        _fail("manifest identity, cohort, or run budget invalid")
    if type(chunk_index) is not int or chunk_index < 0 or chunk_index * limit >= len(ids):
        _fail("chunk index outside approved manifest")
    chunk_ids = ids[chunk_index * limit:(chunk_index + 1) * limit]
    if recovery_seven:
        if (chunk_index != 0 or len(ids) != 16 or accepted != 129 or limit != 16
                or ids[RECOVERY_STOPPED_INDEX] != RECOVERY_STOPPED_ID
                or requested_max != 7):
            _fail("source-rejection recovery is exactly seven frozen pending cells")
    elif requested_max != len(chunk_ids):
        _fail("max-cells must exactly match this manifest chunk")
    # This freeze is enforced on *every* path, including push-triggered
    # credential-free previews; editing the manifest requires another review.
    if digest != m.V10_REVIEWED_BATCH_FROZEN_SHA256:
        _fail("frozen manifest digest changed without reviewed controls update")
    # Only a separate, reviewed source-release change enables actual inference.
    if not dry_run and digest != m.V10_REVIEWED_BATCH_APPROVED_SHA256:
        _fail("source release digest not approved; separate reviewed merge required")
    if recovery_seven and not dry_run and not m.V10_RECOVERY_SEVEN_RELEASED:
        _fail("seven-cell recovery requires separate reviewed owner release")

    # The original exclusion is revalidated on every attempt; new receipts
    # never shift the deterministic selection.
    excluded = m.verified_prior_105_completed_keys()
    ordered = [(ident, config) for ident, config in
               m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                       m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
               if m.combination_key(config) not in excluded]
    prior_v10 = accepted - 105
    if (prior_v10 < 24 or prior_v10 + len(ids) > len(ordered)
            or [ident for ident, _ in ordered[prior_v10:prior_v10 + len(ids)]] != ids):
        _fail("attempt IDs are not the next fixed first-pass queue slice")

    # Existing review controls apply unchanged to the first 24 v10 cells.
    # Extra is only already-accepted keys and the exact frozen manifest keys.
    permitted = frozenset(
        m.combination_key(config) for _, config in ordered[24:prior_v10 + len(ids)]
    )
    first = m.verified_v10_first_eight_acceptance(
        excluded, allow_fourth=True, permitted_later_keys=permitted)
    second = m.verified_v10_second_eight_acceptance(excluded, first)
    third = m.verified_v10_third_eight_acceptance(excluded, first, second)
    fourth = m.v10_fourth_eight_stage_keys(excluded, first, second, third)
    if frozenset(m.combination_key(c) for _, c in ordered[:24]) != (
            first | second | third):
        _fail("accepted v10 24-cell prefix mismatch")
    if frozenset(m.combination_key(c) for _, c in ordered[24:32]) != fourth:
        _fail("original fourth-eight invariant changed")

    # For future manifests (>129 accepted), verify *every* further accepted
    # result and protect its evidence from the manifest's frozen baseline.
    prior_paths = []
    for ident, config in ordered[24:prior_v10]:
        _verified_receipt(m, ident, config)
        for folder, suffix in (
            ("attempts", ".json"), ("patches", ".patch"), ("telemetry", ".jsonl")
        ):
            prior_paths.append(f"results/{folder}/{ident}{suffix}")
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", manifest["baseline_commit"], "HEAD"],
        cwd=m.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=20,
    ).returncode:
        _fail("frozen manifest baseline not an ancestor")
    if prior_paths and subprocess.run(
        ["git", "diff", "--quiet", manifest["baseline_commit"], "HEAD", "--", *prior_paths],
        cwd=m.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=20,
    ).returncode:
        _fail("previously accepted batch evidence changed")

    # Persisted candidates are validated even if the controller would skip
    # them as terminal; failed/partial receipts never permit later chunks.
    chunk_start = chunk_index * limit
    for index, (ident, config) in enumerate(
            ordered[prior_v10:prior_v10 + len(ids)]):
        path = m.ROOT / "results/attempts" / (ident + ".json")
        if path.exists():
            if recovery_seven and index == RECOVERY_STOPPED_INDEX:
                _verified_rejected_receipt(m, ident, config)
            else:
                _verified_receipt(m, ident, config)
    if recovery_seven:
        first_eight = ordered[prior_v10:prior_v10 + RECOVERY_STOPPED_INDEX]
        for ident, config in first_eight:
            _verified_receipt(m, ident, config)
        rejected_id, rejected_config = ordered[prior_v10 + RECOVERY_STOPPED_INDEX]
        _verified_rejected_receipt(m, rejected_id, rejected_config)
        _verify_recovery_baseline(
            m, [ident for ident, _ in first_eight], rejected_id)
        selected = ordered[prior_v10 + RECOVERY_FIRST_PENDING_INDEX:
                           prior_v10 + len(ids)]
        if len(selected) != 7 or any(
                (m.ROOT / "results/attempts" / (ident + ".json")).is_file() and
                json.loads((m.ROOT / "results/attempts" / (ident + ".json")).read_text()).get(
                    "status") != "graded" for ident, _ in selected):
            _fail("recovery seven has missing or non-graded persisted evidence")
        return {
            "digest": digest, "batch_id": manifest["batch_id"],
            "accepted": accepted, "total": 7, "chunk": 0,
            "chunk_count": 1, "selected": selected,
        }
    for ident, config in ordered[prior_v10:prior_v10 + chunk_start]:
        _verified_receipt(m, ident, config)
    return {
        "digest": digest, "batch_id": manifest["batch_id"],
        "accepted": accepted, "total": len(ids), "chunk": chunk_index,
        "chunk_count": (len(ids) + limit - 1) // limit,
        "selected": ordered[prior_v10 + chunk_start:
                            prior_v10 + chunk_start + len(chunk_ids)],
    }


def execute(m, args, parser):
    if (m.REF != "standalone-public-v10"
            or args.configuration != m.V10_REMAINING_CONFIGURATION
            or not args.exclude_prior_105_completed
            or args.exclude_v7_completed
            or args.repeats != 1
            or args.auto_continue
            or args.v10_continuation_approved
            or args.v10_third_eight_approved
            or args.v10_fourth_eight_approved
            or set(m.selected(args.agents, m.AGENTS, "agents")) != set(m.AGENTS)
            or set(m.selected(args.models, m.MODELS, "models")) != set(m.MODELS)
            or set(m.selected(args.tasks, m.TASKS, "tasks")) != set(m.TASKS)):
        parser.error("HOLD: reviewed v10 manifest requires full immutable grid, no recursion or legacy release flags")

    recovery = bool(getattr(args, "v10_recovery_seven", False))
    if recovery and not args.dry_run and not args.publish:
        parser.error("HOLD: recovery inference requires durable --publish receipts")
    plan = verify(m, args.v10_batch_chunk, args.max_cells, args.dry_run,
                  recovery_seven=recovery)
    print(f"Reviewed v10 {'seven-cell source-rejection recovery' if recovery else 'manifest'}: "
          f"{plan['batch_id']}; {plan['total']} fixed cells; "
          f"accepted {plan['accepted']}; chunk {plan['chunk'] + 1}/{plan['chunk_count']}; "
          f"digest {plan['digest']}", flush=True)
    done = 0
    repository = "dry-run/local" if args.dry_run else m.repo()
    sha = m.V10_RUNNER_REVISION if args.dry_run else m.revision(repository)
    for ident, config in plan["selected"]:
        path = m.ROOT / "results/attempts" / (ident + ".json")
        if path.exists():
            # Verified above: only clean, immutable graded outcomes are skipped.
            continue
        if args.dry_run:
            print(ident, config["agent"], config["model"],
                  config["task"], config["repetition"], flush=True)
            done += 1
            continue
        record = {"attempt_id": ident, **config, "status": "planned"}
        m.evaluate(repository, ident, record, sha, path, args.publish)
        done += 1
        reason = m.provider_hold_reason(record)
        if reason:
            record["status"] = "provider_blocked"
            record["reason"] = reason
            m.save(path, record, args.publish)
        if record.get("status") != "graded":
            raise SystemExit("HOLD: reviewed v10 batch stopped after publishing terminal evidence")
        _verified_receipt(m, ident, config)
    print(f"Processed {done} selected new attempts; no recursive continuation", flush=True)
