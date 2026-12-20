"""Prospective offline closeout for an explicitly sealed next benchmark.

Inputs must come from the owner-local collector and a separately validated
evaluator/reviewer; the candidate, workflow success and JSON alone are not
authority. No I/O, dispatch, replay of candidates or historical mutation.
"""
import json
import re

from scripts.phase2 import integration
from scripts.phase2b import observation

READY = "candidate_ready_for_independent_grading"
NO_SCORE = {
    "accounting_unverified": {"accounting_unverified"},
    "observation_unverified": {READY},
    "evaluator_unverified": {READY},
    "ungradeable": {READY},
    "execution_failed": {"execution_failed"},
}
SCORES = frozenset((0, 25, 50, 75, 100))
_BASIS = {"attempt_id", "release_sha256", "runner_revision", "evaluator_sha256"}
_TERMINAL = _BASIS | {"workflow_id", "workflow_attempt", "workflow_status",
                    "terminal_status", "terminal_sha256"}
_OUTCOME = _TERMINAL | {"status", "score", "evidence_sha256"}


def _valid_hex(value, size):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % size, value) is not None


def _index(records, expected_ids):
    index = {}
    for row in records:
        if type(row) is not dict or type(row.get("attempt_id")) is not str:
            raise ValueError("invalid closeout row")
        key = row["attempt_id"]
        if key in index or key not in expected_ids:
            raise ValueError("duplicate or foreign attempt")
        index[key] = row
    return index


def _receipt_sha(raw):
    if type(raw) is not bytes or not raw:
        raise ValueError("missing exact evidence bytes")
    return integration.digest(raw)


def check_closeout(expected, terminals, outcomes, *, terminal_receipts,
                   independent_evidence, verify_independent):
    """Reconcile one sealed prospective campaign.

    expected is the exact eligible attempt set from the trusted release.
    terminals are normalised attestations from the verified workflow intake;
    terminal_receipts maps attempt ID to the exact canonical terminal bytes.
    outcomes are single grade/no-score dispositions. independent_evidence maps
    attempt ID to exact detached evidence bytes. verify_independent(row, bytes)
    must validate provenance, independence and substantive disposition (including
    the grade arithmetic/auditable missingness) against the sealed rubric.
    It does not run a grader or candidate. Return blockers without imputation.
    Duplicate/foreign records and campaign ambiguity are invalid input.
    """
    expected = tuple(expected)
    if not expected or not callable(verify_independent):
        raise ValueError("missing sealed cells or independent verifier")
    ids = set()
    identity = set()
    for row in expected:
        if (type(row) is not dict or set(row) != _BASIS
                or not _valid_hex(row["attempt_id"], 24)
                or not _valid_hex(row["release_sha256"], 64)
                or not _valid_hex(row["runner_revision"], 40)
                or not _valid_hex(row["evaluator_sha256"], 64)
                or row["attempt_id"] in ids):
            raise ValueError("invalid sealed attempt identity")
        ids.add(row["attempt_id"])
        identity.add(tuple(row[k] for k in ("release_sha256", "runner_revision",
                                          "evaluator_sha256")))
    if len(identity) != 1:
        raise ValueError("mixed release, runner or evaluator")
    if set(terminal_receipts) - ids or set(independent_evidence) - ids:
        raise ValueError("foreign evidence")
    terminal_by_id = _index(terminals, ids)
    outcome_by_id = _index(outcomes, ids)
    workflow_ids = [x.get("workflow_id") for x in terminal_by_id.values()
                    if type(x.get("workflow_id")) is int]
    if len(workflow_ids) != len(set(workflow_ids)):
        raise ValueError("workflow reused across attempts")
    resolved, blocked = [], []
    for sealed in expected:
        aid = sealed["attempt_id"]
        terminal = terminal_by_id.get(aid)
        if terminal is None:
            blocked.append((aid, "missing_terminal"))
            continue
        if (set(terminal) != _TERMINAL or any(terminal[k] != v for k, v in sealed.items())
                or type(terminal["workflow_id"]) is not int or terminal["workflow_id"] <= 0
                or type(terminal["workflow_attempt"]) is not int
                or terminal["workflow_attempt"] != 1
                or terminal["workflow_status"] != "completed"
                or type(terminal["terminal_status"]) is not str
                or terminal["terminal_status"] not in {READY, "accounting_unverified", "execution_failed"}
                or not _valid_hex(terminal["terminal_sha256"], 64)):
            blocked.append((aid, "unbound_terminal"))
            continue
        try:
            raw = terminal_receipts[aid]
            receipt = json.loads(raw)
            ident = receipt["identity"]
            if (_receipt_sha(raw) != terminal["terminal_sha256"]
                    or integration.canonical(receipt) != raw
                    or receipt["attempted"] is not True
                    or receipt["status"] != terminal["terminal_status"]
                    or ident["attempt_id"] != aid
                    or ident["release_sha256"] != sealed["release_sha256"]):
                raise ValueError("receipt binding")
        except (KeyError, TypeError, ValueError):
            blocked.append((aid, "unbound_terminal"))
            continue
        outcome = outcome_by_id.get(aid)
        if outcome is None or outcome.get("status") == "pending_independent_review":
            blocked.append((aid, "pending_independent_review"))
            continue
        if set(outcome) != _OUTCOME or any(outcome[k] != v for k, v in terminal.items()):
            blocked.append((aid, "unbound_disposition"))
            continue
        status, score = outcome["status"], outcome["score"]
        if not isinstance(status, str) or not (
            status == "graded" and terminal["terminal_status"] == READY
            and type(score) is int and score in SCORES
            or status in NO_SCORE and score is None
            and terminal["terminal_status"] in NO_SCORE[status]
        ):
            blocked.append((aid, "invalid_disposition"))
            continue
        try:
            evidence = independent_evidence[aid]
            if (_receipt_sha(evidence) != outcome["evidence_sha256"]
                    or verify_independent(dict(outcome), evidence) is not True):
                raise ValueError("unverified independent evidence")
        except (KeyError, TypeError, ValueError):
            blocked.append((aid, "unverified_independent_evidence"))
            continue
        resolved.append((aid, status, score))
    return {"campaign_grading_resolved": not blocked, "resolved": resolved,
            "blocked": blocked}


def qualify_callback_controls(replay=observation.replay_exchange):
    """Offline trusted-receiver positive, empty, wrong identity and sequence controls.

    Evidence is local protocol qualification only: the eventual sealed evaluator
    must also run its own task-specific controls and obtain source corroboration.
    """
    request = "9" * 32
    task = "phase2.incremental_pipeline_regression"
    op = "run"
    outcome = {"request_id": request, "observation": {"value": 7}}
    positive = {"request_id": request, "callback_seq": 1, "callback": "transform",
                "args": ["x", 2]}
    wrong_id = {**positive, "request_id": "8" * 32}
    wrong_seq = {**positive, "callback_seq": 2}
    digests = {}
    for label, messages, trace in (
        ("positive", [positive, outcome], [["x", 2]]),
        ("empty", [outcome], []),
    ):
        expected = {"task": task, "op": op, "request_id": request,
                    "observation": {"value": 7},
                    "traces": {"lifecycle": [], "transform": trace}}
        observed, digest = replay(task, op, request, messages)
        if observed != expected or digest != integration.digest(integration.canonical(expected)):
            raise ValueError("callback control mismatch: " + label)
        digests[label] = digest
    for label, messages in (("wrong_identity", [wrong_id, outcome]),
                            ("wrong_sequence", [wrong_seq, outcome]),
                            ("incomplete", [positive])):
        try:
            replay(task, op, request, messages)
        except (ValueError, RuntimeError):
            continue
        raise ValueError("callback control accepted " + label)
    return {"status": "offline_callback_controls_passed", "record_sha256": digests}


if __name__ == "__main__":
    print(json.dumps(qualify_callback_controls(), sort_keys=True))
