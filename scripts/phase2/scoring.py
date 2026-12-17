"""Offline Phase 2 score arithmetic and receipt-shape qualification.

Only trusted grader-side observations may be passed here. Validation is not
authentication, proof of isolation or permission to dispatch. No candidate
code, provider, filesystem or network access occurs in these functions.
"""
import re

PROTOCOL = "phase2_heldout_candidate_v1"
GROUPS = ("correctness", "boundaries", "compatibility", "recovery_resources")
BINDINGS = ("task", "attempt_id", "fixture_sha256", "patch_sha256",
            "holdout_sha256", "grader_revision")
FAILURES = frozenset(("timeout", "grader_failure", "invalid_source",
                      "missing_evidence", "isolation_unverified"))

class ReviewPending(Exception):
    """Independent source evidence is not yet available; no terminal score."""


def validate_binding(binding):
    if type(binding) is not dict or set(binding) != set(BINDINGS):
        raise ValueError("invalid binding fields")
    for key, pattern in (
        ("task", r"phase2\.[a-z_]+"),
        ("attempt_id", r"[0-9a-f]{24}"),
        ("fixture_sha256", r"[0-9a-f]{64}"),
        ("patch_sha256", r"[0-9a-f]{64}"),
        ("holdout_sha256", r"[0-9a-f]{64}"),
        ("grader_revision", r"[0-9a-f]{40}"),
    ):
        if type(binding[key]) is not str or not re.fullmatch(pattern, binding[key]):
            raise ValueError("invalid binding value")
    return dict(binding)

def validate_counts(expected_counts):
    if type(expected_counts) is not dict or set(expected_counts) != set(GROUPS):
        raise ValueError("incomplete frozen group counts")
    if any(type(n) is not int or n <= 0 for n in expected_counts.values()):
        raise ValueError("invalid assertion count")

def score_observation(observation, expected_binding, expected_counts):
    """Return sanitised score or explicit ungradeable disposition.

    expected_binding and expected_counts must originate independently from
    the frozen release, not from an untrusted receipt or candidate patch.
    A malformed observation raises; the caller must retain that failure.
    """
    binding = validate_binding(expected_binding)
    validate_counts(expected_counts)
    if type(observation) is not dict or set(observation) != {
        "protocol", "binding", "status", "groups", "failure"
    }:
        raise ValueError("invalid observation fields")
    if observation["protocol"] != PROTOCOL or validate_binding(observation["binding"]) != binding:
        raise ValueError("observation identity mismatch")
    result = {"protocol": PROTOCOL, "binding": binding}
    if observation["status"] == "ungradeable":
        reason = observation["failure"]
        if type(reason) is not str or reason not in FAILURES or observation["groups"] is not None:
            raise ValueError("invalid failure observation")
        return {**result, "status": "ungradeable", "score": None,
                "full_pass": None, "groups": None, "failure": reason}
    if observation["status"] != "graded" or observation["failure"] is not None:
        raise ValueError("invalid graded observation")
    groups = observation["groups"]
    if type(groups) is not dict or set(groups) != set(GROUPS):
        raise ValueError("incomplete group evidence")
    outcomes = {}
    for group in GROUPS:
        counts = groups[group]
        if type(counts) is not dict or set(counts) != {"passed", "failed"}:
            raise ValueError("invalid group evidence")
        passed, failed = counts["passed"], counts["failed"]
        if any(type(n) is not int or n < 0 for n in (passed, failed)):
            raise ValueError("invalid group counts")
        if passed + failed != expected_counts[group]:
            raise ValueError("missing or excess assertion evidence")
        outcomes[group] = failed == 0
    score = 25 * sum(outcomes.values())
    return {**result, "status": "graded", "score": score,
            "full_pass": score == 100, "groups": outcomes, "failure": None}
