"""Reviewed, immutable v10 release manifests; at most 16 serial cells per job.

A batch may contain up to 64 reviewed cells, split into explicit chunks.
This module does not schedule follow-on runs or grant inference authority.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time


MANIFEST_RELATIVE_PATH = "scripts/matrix110/v10_reviewed_batch.json"
SCHEMA = "v10_reviewed_batch_v1"
MAX_BATCH = 64
MAX_CELLS_PER_RUN = 16

# Compact frozen manifest of the remaining ordered first-pass IDs. The digest
# is SHA-256 of the exact newline-delimited IDs (including final newline).
# Owner standing authority: Issue #5, comment 7325022414.
STANDING_BASELINE = "3912305e9734fdf4caa6a5a7cff002e01f40373a"
STANDING_ACCEPTED = 142
STANDING_COUNT = 298
STANDING_QUEUE_SHA256 = "80775a068f48968c70ab80e9b5789458d2d6f1bbe6b51ecc66db7f546549b7dc"
STANDING_START_LIMIT_SECONDS = 270 * 60
STANDING_MODELS = {
    "ultra": "nvidia/nemotron-3-ultra-550b-a55b",
    "lightning": "nvidia/nemotron-3.5-lightning-30b-a3b",
    "bolt": "nvidia/nemotron-3.5-bolt-e4b",
    "super": "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "minimax": "minimaxai/minimax-m3.1-flash",
}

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



def _verified_provider_recovery(record, llm, ident, *, adjudicated_collection_failure=False):
    """Prove that every transient error was recovered within its own logical request.

    The existing telemetry parser verifies contiguous logical IDs, retry ordinals
    and the frozen runner's retry cap. Never infer recovery merely from a later
    unrelated HTTP 200, a grade, or a clean agent exit.
    """
    statuses = record["provider_statuses"]
    if [e["status"] for e in llm] != statuses:
        _fail("provider status ledger mismatch: " + ident)
    transient = any(status != 200 for status in statuses)
    # Reproduce the frozen runner's scientific categories, including its
    # fallback nonzero-exit category only when no other category is present.
    # Any additional category (transport, harness, unknown) is a HOLD.
    categories = ["upstream_transient"] if transient else []
    if record.get("termination_reason") == "request_budget_exhausted":
        categories.append("local_budget_exhausted")
    if record.get("status") == "ungradeable" and not adjudicated_collection_failure:
        categories.append("source_rejected")
    if record.get("clean_exit") is False and not categories:
        categories.append("agent_nonzero_exit")
    if record.get("failure_categories") != categories:
        _fail("unexpected provider or agent failure category: " + ident)
    previous = None
    for event in llm:
        status = event["status"]
        logical = event["logical_request"]
        retry = event["retry_ordinal"]
        if previous is None or logical != previous["logical_request"]:
            if retry != 0 or (previous is not None and previous["status"] != 200):
                _fail("unrecovered provider request: " + ident)
        elif (previous["status"] not in (429, 503)
                or retry != previous["retry_ordinal"] + 1):
            _fail("invalid provider retry sequence: " + ident)
        if status == 200:
            if event.get("error") is not None or event.get("served_model") not in record["reported_models"]:
                _fail("invalid successful provider response: " + ident)
        elif (status not in (429, 503) or event.get("error") != "http"
              or event.get("served_model") is not None):
            _fail("unresolved provider or transport failure: " + ident)
        previous = event
    if previous is None or previous["status"] != 200:
        _fail("unrecovered final provider request: " + ident)
    return statuses if transient else None


# Exact independently adjudicated v11 collection failures. Receipt, patch,
# grade and telemetry pins are immutable; other integrity failures remain HOLD.
# See issue #5 comments 7342838595 (Codex) and 7372901743 (Aider).
COLLECTION_FAILURES = {
    "732d785664b9f8c84bd592e1": {
        "receipt": "e3cd29af479d44ddfa241ee69d099949ef41639de81a786af9a7c6c03b387bff",
        "categories": ["agent_nonzero_exit"],
        "requests": 128,
        "grade": "507de473e53dab576030d3751440963a6d27cbc3262c9b9804272ead151e173e",
        "telemetry": "0c7c94ed467f52e0d1501534791ea2fd4956d46c6cac83c05863b8dca95097af",
        "patch": "5bffb21aa7f62cf5775f57cf702b0cedffcee69927454691b63c88d8968652ae",
    },
    "761cd4923a36e4e8505b5715": {
        "receipt": "1d544e7cf00200b7e971af3f79609b25ef9d283853597a10748e312937031571",
        "categories": [],
        "requests": 9,
        "grade": "8d921af1e23465f62723d52bad324d14da37df9ad861e432e852a10e3c96dece",
        "telemetry": "f2a21f11bd8fd2f2d1f0ed132f9bb4512135334084ae7f36f1c8f808ad39bfda",
        "patch": "a09b99bec5f144a8a24b27756290b39367d4d01d7146d2a1a7455f84474f0d4b",
    },
    # Issue #5 comment 7404427171: invalid activity.py syntax; independently
    # reproduced collection failure in both frozen test modules.
    "ec3f16e7fccda8742e1d6956": {
        "receipt": "5181186e31ccf5bbee23e2b1a98253c0d864277f1cdb4426db468a533ac351b6",
        "categories": [],
        "requests": 19,
        "grade": "a7d361eb42c6e1ca80c8438a7717b03bdc614d40c2148d189e5e8058cbea052d",
        "telemetry": "08fd7655430b265c329246597047cd20bab343be245d6e75c9458df9abf2fb8e",
        "patch": "103a5faa364bebb358955af8a88fe4ef44cc142ea23d5ec04a5e44624f022c3c",
    },
}


def _verified_v11_interruption_sequence(record, llm, ident, model):
    """Separate agent-level continuation from same-logical-request relay retry.

    A timeout or 502 remains a failed request even when HTTP 200 headers
    arrived before the timeout. Its count or position does not invalidate a
    separately verified grade. Require an authenticated, error-free response
    and retain the frozen request budget. Every 429/503 chain must finish
    within that same logical request; an exhausted retry remains HOLD.
    """
    statuses = record["provider_statuses"]
    expected_categories = (["upstream_transient"] if any(x in (429, 503) for x in statuses) else [])
    if any(e["status"] is None or e.get("error") in ("timeout", "transport") for e in llm):
        expected_categories.append("upstream_transport")
    if record.get("termination_reason") == "request_budget_exhausted":
        expected_categories.append("local_budget_exhausted")
    if record.get("clean_exit") is False and not expected_categories:
        expected_categories.append("agent_nonzero_exit")
    if (record.get("failure_categories") != expected_categories
            or len(llm) != len(statuses) or len(llm) > 128
            or [e["status"] for e in llm] != statuses
            or not any(e["status"] == 200 and e.get("error") is None for e in llm)
            or not any(e["status"] in (None, 502) or
                       (e["status"] == 200 and e.get("error") in ("timeout", "transport"))
                       for e in llm)):
        _fail("invalid v11 graded interruption census: " + ident)
    previous = None
    from scripts.matrix110 import v12_registration as v12
    timeout_ms = (90000 if record["model"] in {"lightning", "ultra"} or
                  (record["model"] == "minimax" and record.get("runner_revision") == v12.RUNNER
                   and record.get("configuration") == v12.CONFIGURATION) else 35000)
    for e in llm:
        status, logical, retry = e["status"], e["logical_request"], e["retry_ordinal"]
        if type(logical) is not int or type(retry) is not int:
            _fail("invalid v11 interruption logical identity: " + ident)
        if previous is None or logical != previous["logical_request"]:
            if logical != (1 if previous is None else previous["logical_request"] + 1) or retry != 0:
                _fail("invalid v11 interruption logical sequence: " + ident)
            if previous is not None and previous["status"] in (429, 503):
                _fail("unrecovered v11 transient request: " + ident)
        elif (previous["status"] not in (429, 503)
              or retry != previous["retry_ordinal"] + 1 or retry > 2):
            _fail("invalid v11 interruption retry sequence: " + ident)
        error = e.get("error")
        if type(status) is int and status == 200 and error is None:
            if e.get("served_model") != model or e.get("backoff_ms") is not None:
                _fail("invalid v11 interruption successful response: " + ident)
        elif type(status) is int and status == 200 and error in ("timeout", "transport"):
            # The frozen relay can fail after headers, including after partial
            # streaming metadata. Do not count this as a successful response.
            # Partial metadata is schema-validated and must not contradict
            # the exact model identity of the authenticated completed calls.
            latency = e.get("latency_ms")
            if (e.get("served_model") not in (None, model)
                    or e.get("backoff_ms") is not None
                    or type(latency) is not int or not 0 <= latency <= 3600000
                    or (error == "timeout" and latency < timeout_ms - 1000)):
                _fail("invalid v11 response-body transport evidence: " + ident)
        else:
            if any(e.get(k) is not None for k in (
                    "served_model", "prompt_tokens", "completion_tokens", "total_tokens",
                    "cached_tokens", "reasoning_tokens", "finish_reason", "tool_calls")):
                _fail("invalid v11 interruption failed response metadata: " + ident)
            if status is None:
                if (e.get("error") != "timeout" or e.get("backoff_ms") is not None
                        or type(e.get("latency_ms")) is not int
                        or not timeout_ms - 1000 <= e["latency_ms"] <= 900000):
                    _fail("invalid v11 pre-response timeout evidence: " + ident)
            elif type(status) is int and status == 502:
                if e.get("error") != "http" or e.get("backoff_ms") is not None:
                    _fail("invalid v11 HTTP502 continuation evidence: " + ident)
            elif type(status) is int and status in (429, 503):
                if (retry not in (0, 1) or e.get("error") != "http"
                        or type(e.get("backoff_ms")) is not int
                        or not (30000, 60000)[retry] <= e["backoff_ms"] <= 120000):
                    _fail("invalid v11 transient retry evidence: " + ident)
            else:
                _fail("unknown v11 provider interruption: " + ident)
        previous = e
    if previous["status"] in (429, 503):
        _fail("unrecovered final v11 transient request: " + ident)


def _verified_v11_http502_continuation(m, ident, expected, record, events, patch):
    """Accept an independently graded agent-level provider continuation.

    The frozen relay does not retry 502 or transport exceptions within the
    same logical request. Authenticated successful responses and independent
    grading establish a valid patch result, not clean agent completion or
    recovery of every provider request. Preserve all failures, their latency, and the
    scientific score. Provider exhaustion and ungraded operational failures
    retain their existing fail-stop/quarantine rules.
    """
    from scripts.matrix110 import v11_nochange as nc
    from scripts.matrix110 import v11_patch_rejection as pr
    from scripts.matrix110 import v11_registration as reg
    from scripts.matrix110 import v12_registration as v12
    cohort = v12 if (expected.get("configuration") == v12.CONFIGURATION
                     and expected.get("runner_revision") == v12.RUNNER) else reg

    nc.verify_publication(m, ident, expected, record)
    model = STANDING_MODELS[expected["model"]]
    statuses = record["provider_statuses"]
    llm = [e["data"] for e in events if e["event_type"] == "llm"]
    agent = [e["data"] for e in events if e["event_type"] == "agent"]
    source = [e for e in events if e["event_type"] not in {"code_change", "grader"}]
    validation = [e["data"] for e in source if e["event_type"] == "validation"]
    changes = [e["data"] for e in events if e["event_type"] == "code_change"]
    graders = [e for e in events if e["event_type"] == "grader"]
    grade = record["grade"]
    # Reuse the frozen execution contract independently of patch correctness.
    # Runner public_checks outcome is derived from overall passed, not the
    # individual test exit codes: a non-clean run may still produce a grade.
    m.execution_metadata(record)
    exit_code = record.get("agent_exit")
    clean = record.get("clean_exit")
    termination = record.get("termination_reason")
    outcome = "ok" if clean else "failed"
    phase = "completion" if clean else "termination"
    if (record.get("repository") != "8ft0-ai/agent-eval"
            or record.get("protocol") != m.PROTOCOL
            or record.get("status") != "graded"
            or record.get("workflow_conclusion") not in {"success", "failure"}
            or type(exit_code) is not int or not -128 <= exit_code <= 255
            or type(clean) is not bool or clean != (exit_code == 0)
            or (not clean and record.get("workflow_conclusion") != "failure")
            or termination not in (None, "agent_timeout", "request_budget_exhausted")
            or (termination == "request_budget_exhausted" and record.get("requests") != 128)
            or record.get("model_identity_qualification") != "provider_response_exact"
            or record.get("reported_models") != [model]
            or record.get("model_identity_policy") != m.IDENTITY_POLICY
            or record.get("requested_model") != model
            or nc.identity_fields(record, cohort=cohort) is None
            or type(record.get("agent_exit")) is not int
            or not isinstance(statuses, list)
            or type(record.get("requests")) is not int
            or record["requests"] != len(statuses)
            or any(record.get(k) is not None for k in (
                "reason", "non_source_change_count", "non_source_paths",
                "non_source_paths_omitted", nc.FIELD, "workspace_rejection_attestation"))
            or sha256(m.telemetry_encode(source)).hexdigest() != record.get("candidate_telemetry_sha256")
            or any(e["event_type"] not in {"agent", "llm", "validation", "tool"} for e in source)
            or [e.get("phase") for e in agent] != ["setup", "execution", phase]
            or [e.get("outcome") for e in agent] != ["ok", outcome, outcome]
            or type(agent[1].get("exit_code")) is not int or agent[1]["exit_code"] != exit_code
            or type(agent[1].get("interventions")) is not int or agent[1]["interventions"] != 0
            or agent[2].get("termination") != termination
            or validation != [{"phase": "public_checks",
                               "outcome": "ok" if record["workflow_conclusion"] == "success" else "failed"}]
            or changes != [m.patch_stats(patch)]):
        _fail("invalid v11 graded HTTP502 continuation evidence: " + ident)
    _verified_v11_interruption_sequence(record, llm, ident, model)
    # Grade bytes are independently generated in the frozen grader's canonical
    # JSON format. Bind their digest, source boundary and complete test census.
    outcomes = grade.get("test_outcomes")
    passed, total = grade["visible_passed"], grade["visible_total"]
    expected_summary = {"protocol": m.PROTOCOL, "status": "graded",
                        "receipt_sha256": record["grade_sha256"], "revision": cohort.RUNNER,
                        "visible_passed": passed, "visible_total": total}
    if (sha256((json.dumps(grade, indent=2, sort_keys=True) + "\n").encode()).hexdigest()
            != record.get("grade_sha256")
            or not pr.valid_utc_timestamp(grade.get("grader_started_at"))
            or type(grade.get("grader_elapsed_ms")) is not int or grade["grader_elapsed_ms"] < 0
            or not isinstance(outcomes, dict) or len(outcomes) != total or not 1 <= total <= 20
            or any(value not in {"passed", "failed", "error"} for value in outcomes.values())
            or sum(value == "passed" for value in outcomes.values()) != passed
            or len(graders) != 1 + total or graders[0]["data"] != expected_summary
            or any(e["started_at"] != grade["grader_started_at"]
                   for e in graders)
            or graders[0]["duration_ms"] != grade["grader_elapsed_ms"]
            or [e["data"] for e in graders[1:]] != [
                {"protocol": m.PROTOCOL, "status": "graded", "test_index": i,
                 "test_outcome": outcomes[name]} for i, name in enumerate(sorted(outcomes), 1)]
            or [e["event_type"] for e in events[-(total+2):]] !=
                ["code_change"] + ["grader"] * (total+1)):
        _fail("invalid v11 HTTP502 independent grade evidence: " + ident)


def _verified_scientific_terminal(m, ident, expected, *, runner_ref="standalone-public-v10"):
    """Accept real grades or attested non-source edits; ambiguity remains HOLD.

    Agent completion is independent of public grading. Attested nonzero
    exits and frozen local budget/timeout outcomes are scientific, not proof
    of infrastructure failure. Provider and integrity checks still apply.
    An absent grade without attested source rejection remains ambiguous.
    """
    # Preserve the historical default; only the accepted, explicitly named
    # v11 cohort may use the newer runner contract.
    if runner_ref == "standalone-public-v10":
        runner_revision = m.V10_RUNNER_REVISION
    elif runner_ref in {"standalone-public-v11", "standalone-public-v12"}:
        from scripts.matrix110 import v11_registration as reg
        from scripts.matrix110 import v12_registration as v12
        cohort = reg if runner_ref == reg.TAG else v12
        runner_revision = cohort.RUNNER
        if (expected.get("configuration") != cohort.CONFIGURATION
                or (cohort is v12 and expected.get("model") != "minimax")):
            _fail("verifier requires frozen runner configuration")
    else:
        _fail("unsupported scientific terminal runner")
    path = m.ROOT / "results/attempts" / (ident + ".json")
    if not path.is_file() or path.is_symlink():
        _fail("missing terminal receipt: " + ident)
    raw = path.read_bytes()
    record = json.loads(raw)
    adjudication = COLLECTION_FAILURES.get(ident) if runner_ref == "standalone-public-v11" else None
    adjudicated = adjudication is not None
    if adjudicated and record.get("status") != "ungradeable":
        _fail("adjudicated collection status changed: " + ident)
    if adjudicated and sha256(raw).hexdigest() != adjudication["receipt"]:
        _fail("adjudicated collection receipt changed: " + ident)
    # Derive the exceptional route solely from immutable v11 graded evidence.
    # No caller flag; legacy v10 and same-logical-request retry rules stay strict.
    continued_interruption = (runner_ref in {"standalone-public-v11", "standalone-public-v12"} and not adjudicated
                     and record.get("status") == "graded"
                     and isinstance(record.get("provider_statuses"), list)
                     and (any(x is None or x == 502 for x in record["provider_statuses"])
                          or "upstream_transport" in (record.get("failure_categories") or [])))
    allowed_statuses = (200, 429, 502, 503) if continued_interruption else (200, 429, 503)
    qualification = m.identity_qualification(runner_ref,
                                             expected["model"], record)
    if (record.get("attempt_id") != ident
            or any(record.get(k) != v for k, v in expected.items())
            or record.get("runner_revision") != runner_revision
            or (runner_ref in {"standalone-public-v11", "standalone-public-v12"}
                and (record.get("relay_pacing_policy") != "scored_nvidia_paced_v2"
                     or record.get("termination_reason") == "provider_transient_exhausted"
                     or record.get("requests", 129) > 128))
            or record.get("requested_model") != STANDING_MODELS[expected["model"]]
            or qualification not in {"provider_response_exact",
                                      "provider_route_alias_checkpoint_unverified"}
            or record.get("model_identity_qualification") != qualification
            or type(record.get("agent_exit")) is not int
            or not -128 <= record["agent_exit"] <= 255
            or type(record.get("clean_exit")) is not bool
            or record["clean_exit"] != (record["agent_exit"] == 0)
            or record.get("workflow_conclusion") not in {"success", "failure"}
            or (not record["clean_exit"] and record["workflow_conclusion"] != "failure")
            or type(record.get("run_id")) is not int or record["run_id"] <= 0
            or type(record.get("dispatch_baseline")) is not int
            or not 0 <= record["dispatch_baseline"] < record["run_id"]
            or not isinstance(record.get("repository"), str)
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", record["repository"])
            or type(record.get("requests")) is not int or record["requests"] < 1
            or not isinstance(record.get("provider_statuses"), list)
            or len(record["provider_statuses"]) != record["requests"]
            or any(not (continued_interruption and status is None)
                   and (type(status) is not int or status not in allowed_statuses)
                   for status in record["provider_statuses"])
            or (m.provider_hold_reason(record) is not None and not continued_interruption)):
        _fail("operational or provenance failure: " + ident)
    # Reuse the runner's exact local termination code/metadata contract.
    m.execution_metadata(record)
    telemetry = m.ROOT / "results/telemetry" / (ident + ".jsonl")
    digest = record.get("telemetry_sha256")
    if (not telemetry.is_file() or telemetry.is_symlink()
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or record.get("telemetry_schema_version") != "agent_eval_v2"
            or type(record.get("telemetry_event_count")) is not int
            or sha256(telemetry.read_bytes()).hexdigest() != digest):
        _fail("missing or altered terminal telemetry: " + ident)
    events = m.validate_telemetry(telemetry.read_bytes(), {
        "hash": digest, "events": record["telemetry_event_count"],
        "llm_attempts": record["requests"], "run_id": str(record["run_id"]),
        "source_revision": runner_revision, "provider": "NVIDIA",
        "requested_model": record["requested_model"],
    })
    llm = [e["data"] for e in events if e["event_type"] == "llm"]
    agent = [e["data"] for e in events if e["event_type"] == "agent"]
    clean = record["clean_exit"]
    outcome = "ok" if clean else "failed"
    expected_phase = "completion" if clean else "termination"
    if ([e["status"] for e in llm] != record["provider_statuses"]
            or {e["served_model"] for e in llm if e.get("served_model")}
                != set(record["reported_models"])
            or [e.get("phase") for e in agent] != ["setup", "execution", expected_phase]
            or agent[0].get("outcome") != "ok"
            or agent[1].get("outcome") != outcome
            or agent[1].get("exit_code") != record["agent_exit"]
            or agent[2].get("outcome") != outcome
            or agent[2].get("termination") != record.get("termination_reason")):
        _fail("terminal telemetry provenance mismatch: " + ident)
    if not continued_interruption:
        _verified_provider_recovery(record, llm, ident,
                                    adjudicated_collection_failure=adjudicated)
    if runner_ref in {"standalone-public-v11", "standalone-public-v12"}:
        for e in llm:
            if e["status"] in (429, 503):
                ordinal = e["retry_ordinal"]
                if (ordinal not in (0, 1) or type(e["backoff_ms"]) is not int
                        or not (30000, 60000)[ordinal] <= e["backoff_ms"] <= 120000):
                    _fail("v11 retry pacing evidence mismatch: " + ident)
    if not adjudicated and record.get("status") == "graded":
        # The independent public grader, not agent exit, determines gradeability.
        # Validate all evidence here, rather than loosening historical checks
        # or accepting caller-supplied recovery flags in the strict verifier.
        grade = record.get("grade")
        patch_digest = record.get("patch_sha256")
        grade_digest = record.get("grade_sha256")
        patch = m.ROOT / "results/patches" / (ident + ".patch")
        if (m.verified_public_grade(grade, expected["task"], patch_digest) != "graded"
                or not patch.is_file() or patch.is_symlink()
                or sha256(patch.read_bytes()).hexdigest() != patch_digest
                or not isinstance(grade_digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", grade_digest)):
            _fail("invalid public grade or patch evidence: " + ident)
        passed, total = grade.get("visible_passed"), grade.get("visible_total")
        score = grade.get("score_percent")
        if (type(passed) is not int or type(total) is not int
                or not 0 <= passed <= total or total < 1
                or type(score) not in (int, float)
                or score != round(100 * passed / total, 2)):
            _fail("public grade counts or score inconsistent: " + ident)
        summaries = [e["data"] for e in events if e["event_type"] == "grader"
                     and "receipt_sha256" in e["data"]]
        if (len(summaries) != 1
                or any(summaries[0].get(k) != v for k, v in {
                    "receipt_sha256": grade_digest, "status": "graded",
                    "protocol": m.PROTOCOL, "revision": runner_revision,
                    "visible_passed": passed, "visible_total": total,
                }.items())):
            _fail("missing or inconsistent public grader attestation: " + ident)
        if continued_interruption:
            _verified_v11_http502_continuation(m, ident, expected, record, events, patch.read_bytes())
        return record
    if adjudicated:
        patch = m.ROOT / "results/patches" / (ident + ".patch")
        grade = record.get("grade")
        summaries = [e["data"] for e in events if e["event_type"] == "grader"]
        if (record.get("status") != "ungradeable"
                or record.get("reason") != "test_integrity_failure"
                or record.get("failure_categories") != adjudication["categories"]
                or record.get("provider_statuses") != [200] * adjudication["requests"]
                or record.get("grade_sha256") != adjudication["grade"]
                or digest != adjudication["telemetry"]
                or record.get("patch_sha256") != adjudication["patch"]
                or not patch.is_file() or patch.is_symlink()
                or sha256(patch.read_bytes()).hexdigest() != record["patch_sha256"]
                or not isinstance(grade, dict)
                or grade.get("status") != "ungradeable"
                or grade.get("reason") != "test_integrity_failure"
                or len(summaries) != 1
                or any(summaries[0].get(k) != v for k, v in {
                    "receipt_sha256": record["grade_sha256"],
                    "status": "ungradeable", "protocol": m.PROTOCOL,
                    "revision": runner_revision,
                    "visible_passed": None, "visible_total": None,
                }.items())):
            _fail("adjudicated collection evidence mismatch: " + ident)
        return record
    count = record.get("non_source_change_count")
    paths = record.get("non_source_paths")
    omitted = record.get("non_source_paths_omitted")
    patch = m.ROOT / "results/patches" / (ident + ".patch")
    if (record.get("status") != "ungradeable"
            or record.get("reason") != "non_source_changes"
            or record.get("workflow_conclusion") != "failure"
            or any(record.get(k) is not None for k in
                   ("grade", "grade_sha256", "patch_sha256"))
            or patch.exists() or patch.is_symlink()
            or record.get("candidate_telemetry_sha256") != digest
            or any(e["event_type"] in {"grader", "code_change"} for e in events)
            or type(count) is not int or count < 1
            or not isinstance(paths, list) or len(paths) > 30
            or type(omitted) is not int or omitted < 0 or count != len(paths) + omitted
            or any(not isinstance(p, str) or len(p) > 160
                   or (p != "<redacted>" and
                       (not re.fullmatch(r"[A-Za-z0-9_./-]+", p)
                        or p.startswith("/") or ".." in p.split("/")
                        or p.startswith("src/")
                        or any(token in p.lower() for token in
                               ("nvapi-", "sk-or-", "github_pat_", "secret", "apikey"))))
                   for p in paths)):
        _fail("ambiguous or non-scientific ungradeable receipt: " + ident)
    return record


def _standing_plan(m, chunk_index, requested_max):
    """Reconcile the immutable 142-cell baseline and contiguous pending suffix."""
    excluded = m.verified_prior_105_completed_keys()
    ordered = [(i, c) for i, c in m.queue(m.AGENTS, m.MODELS, m.TASKS, 1,
                m.V10_RUNNER_REVISION, m.V10_REMAINING_CONFIGURATION)
               if m.combination_key(c) not in excluded]
    prefix = STANDING_ACCEPTED - 105
    pending = ordered[prefix:]
    if (len(excluded) != 105 or len(ordered) != 335 or len(pending) != STANDING_COUNT
            or len({i for i, _ in ordered}) != len(ordered)
            or sha256(("\n".join(i for i, _ in pending) + "\n").encode()).hexdigest()
                != STANDING_QUEUE_SHA256):
        _fail("standing frozen queue mismatch")
    if type(chunk_index) is not int or not 0 <= chunk_index * MAX_CELLS_PER_RUN < len(pending):
        _fail("standing chunk index outside manifest")
    start = chunk_index * MAX_CELLS_PER_RUN
    end = min(start + MAX_CELLS_PER_RUN, len(pending))
    if type(requested_max) is not int or requested_max != end - start:
        _fail("standing chunk size must match the frozen chunk")
    permitted = frozenset(m.combination_key(c) for _, c in ordered[24:])
    first = m.verified_v10_first_eight_acceptance(
        excluded, allow_fourth=True, permitted_later_keys=permitted)
    second = m.verified_v10_second_eight_acceptance(excluded, first)
    third = m.verified_v10_third_eight_acceptance(excluded, first, second)
    if frozenset(m.combination_key(c) for _, c in ordered[:24]) != first | second | third:
        _fail("accepted v10 24-cell prefix mismatch")
    if (ordered[32][0] != RECOVERY_STOPPED_ID
            or ordered[36][0] != "1ad484c55f7b3e91adf50598"):
        _fail("historic source-rejected cells moved")
    protected = []
    for ident, config in ordered[:prefix]:
        if ident == RECOVERY_STOPPED_ID:
            _verified_rejected_receipt(m, ident, config)
        elif ident == "1ad484c55f7b3e91adf50598":
            _verified_scientific_terminal(m, ident, config)
        else:
            _verified_receipt(m, ident, config)
        protected.extend(f"results/{folder}/{ident}{suffix}" for folder, suffix in (
            ("attempts", ".json"), ("patches", ".patch"), ("telemetry", ".jsonl")))
    if (subprocess.run(["git", "merge-base", "--is-ancestor", STANDING_BASELINE, "HEAD"],
                       cwd=m.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=20).returncode
            or subprocess.run(["git", "diff", "--quiet", STANDING_BASELINE, "HEAD",
                               "--", *protected], cwd=m.ROOT, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=20).returncode
            or subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "results/attempts",
                               "results/patches", "results/telemetry"], cwd=m.ROOT,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=20).returncode):
        _fail("standing accepted baseline or evidence changed")
    ids = {i for i, _ in ordered}
    used_runs = set()
    for path in (m.ROOT / "results/attempts").glob("*.json"):
        record = json.loads(path.read_text())
        configuration = record.get("configuration")
        if configuration == m.V10_REMAINING_CONFIGURATION and (
                path.stem not in ids or record.get("attempt_id") != path.stem):
            _fail("unexpected v10 receipt filename")
        if configuration in (m.V7_COMPLETED_CONFIGURATION, m.V9_REMAINING_CONFIGURATION,
                             m.V10_REMAINING_CONFIGURATION):
            run_id = record.get("run_id")
            if type(run_id) is not int or run_id < 1 or run_id in used_runs:
                _fail("missing or reused first-pass candidate run ID")
            used_runs.add(run_id)
    cursor = 0
    for index, (ident, config) in enumerate(pending):
        path = m.ROOT / "results/attempts" / (ident + ".json")
        if path.exists() or path.is_symlink():
            if index != cursor:
                _fail("noncontiguous standing attempt prefix")
            _verified_scientific_terminal(m, ident, config)
            cursor += 1
        elif any((m.ROOT / folder / (ident + suffix)).exists()
                 or (m.ROOT / folder / (ident + suffix)).is_symlink()
                 for folder, suffix in (("results/patches", ".patch"),
                                        ("results/telemetry", ".jsonl"))):
            _fail("orphan evidence without receipt: " + ident)
    if not start <= cursor <= end:
        _fail("standing chunk is not the next reconciled chunk")
    return {"digest": STANDING_QUEUE_SHA256, "batch_id": "standing-298-after142",
            "accepted": STANDING_ACCEPTED, "total": len(pending), "chunk": chunk_index,
            "chunk_count": (len(pending) + MAX_CELLS_PER_RUN - 1) // MAX_CELLS_PER_RUN,
            "selected": pending[start:end], "used_runs": used_runs}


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
    standing = bool(getattr(args, "v10_standing_batch", False))
    if standing and recovery:
        parser.error("HOLD: standing and historical seven-cell recovery are mutually exclusive")
    if (recovery or standing) and not args.dry_run and not args.publish:
        parser.error("HOLD: recovery inference requires durable --publish receipts")
    plan = (_standing_plan(m, args.v10_batch_chunk, args.max_cells) if standing else
            verify(m, args.v10_batch_chunk, args.max_cells, args.dry_run,
                   recovery_seven=recovery))
    label = ("standing scientific-terminal manifest" if standing else
             "seven-cell source-rejection recovery" if recovery else "manifest")
    print(f"Reviewed v10 {label}: "
          f"{plan['batch_id']}; {plan['total']} fixed cells; "
          f"accepted {plan['accepted']}; chunk {plan['chunk'] + 1}/{plan['chunk_count']}; "
          f"digest {plan['digest']}", flush=True)
    done = 0
    repository = "dry-run/local" if args.dry_run else m.repo()
    sha = m.V10_RUNNER_REVISION if args.dry_run else m.revision(repository)
    if standing and sha != m.V10_RUNNER_REVISION:
        _fail("runner revision moved")
    started = time.monotonic()
    for ident, config in plan["selected"]:
        path = m.ROOT / "results/attempts" / (ident + ".json")
        if path.exists():
            # Verified above: skip only reconciled terminal outcomes.
            continue
        if args.dry_run:
            print(ident, config["agent"], config["model"],
                  config["task"], config["repetition"], flush=True)
            done += 1
            continue
        if standing and time.monotonic() - started >= STANDING_START_LIMIT_SECONDS:
            print("Bounded time limit reached; resume this same reconciled chunk only", flush=True)
            break
        record = {"attempt_id": ident, **config, "status": "planned"}
        m.evaluate(repository, ident, record, sha, path, args.publish)
        done += 1
        reason = m.provider_hold_reason(record)
        if reason:
            record["status"] = "provider_blocked"
            record["reason"] = reason
            m.save(path, record, args.publish)
        if standing:
            terminal = _verified_scientific_terminal(m, ident, config)
            if terminal["run_id"] in plan["used_runs"]:
                _fail("reused candidate run ID: " + ident)
            plan["used_runs"].add(terminal["run_id"])
            print("Verified scientific terminal", ident, terminal["status"], flush=True)
        else:
            if record.get("status") != "graded":
                raise SystemExit("HOLD: reviewed v10 batch stopped after publishing terminal evidence")
            _verified_receipt(m, ident, config)
    print(f"Processed {done} selected new attempts; no recursive continuation", flush=True)
