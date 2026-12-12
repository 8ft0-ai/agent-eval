"""Candidate-specific, owner-local independent source-review evidence.

The reviewer sees reconstructed public source and the private fixed rubric in
an independent context. The candidate never receives either the rubric or the
review receipt. This validates recorded provenance, not reviewer identity by
cryptography; owner-local review storage remains the trust boundary.
"""
import json
import re
from pathlib import Path
from . import integration, scoring

SCHEMA = "phase2_independent_source_review_v1"
HEX = re.compile(r"[0-9a-f]{64}\Z")


def review_key(binding, case_digest):
    scoring.validate_binding(binding)
    if type(case_digest) is not str or not HEX.fullmatch(case_digest):
        raise ValueError("invalid case digest")
    return integration.digest(integration.canonical({"binding": binding, "case_sha256": case_digest}))


def validate_review(receipt, binding, case_digest, *, reviewer, rubric_sha256, evidence):
    review_key(binding, case_digest)
    if (type(reviewer) is not str or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", reviewer)
            or type(rubric_sha256) is not str or not HEX.fullmatch(rubric_sha256)
            or type(evidence) is not bytes or not 0 < len(evidence) <= 256*1024):
        raise ValueError("invalid independent review configuration")
    expected = {"schema": SCHEMA, "binding": binding, "case_sha256": case_digest,
                "rubric_sha256": rubric_sha256, "reviewer": reviewer,
                "evidence_sha256": integration.digest(evidence)}
    if (type(receipt) is not dict or set(receipt) != set(expected)|{"passed"}
            or any(receipt[k] != v for k,v in expected.items())
            or type(receipt["passed"]) is not bool):
        raise ValueError("invalid independent source-review receipt")
    return receipt["passed"]


class ObservationUnverified(RuntimeError):
    """A candidate-process observation lacks independent corroboration."""


def require_observation_reviews(store, binding, cases):
    """Require an independent affirmative receipt for each affected sealed case."""
    for case in cases:
        decision = store.read(binding, case) if store is not None else None
        if decision is None:
            raise scoring.ReviewPending
        if decision is not True:
            raise ObservationUnverified("callback provenance not independently verified")


class Store:
    def __init__(self, root, *, reviewer, rubric_sha256):
        self.root = Path(root).resolve()
        if self.root.is_relative_to(integration.ROOT):
            raise ValueError("review evidence must remain owner-local")
        self.reviewer = reviewer
        self.rubric_sha256 = rubric_sha256

    def read(self, binding, case_digest):
        key = review_key(binding, case_digest)
        path = self.root/key
        rp, ep = path/"review.json", path/"evidence.txt"
        if not rp.exists() or not ep.exists():
            return None
        if (path.is_symlink() or self.root.is_symlink() or rp.is_symlink() or ep.is_symlink()
                or any(not x.is_file() or x.stat().st_mode & 0o077 for x in (rp,ep))
                or path.stat().st_mode & 0o077 or self.root.stat().st_mode & 0o077
                or rp.stat().st_size > 16384 or ep.stat().st_size > 256*1024):
            raise ValueError("unsafe review evidence")
        raw = rp.read_bytes()
        receipt = json.loads(raw)
        if integration.canonical(receipt) != raw:
            raise ValueError("noncanonical review receipt")
        return validate_review(receipt,binding,case_digest,reviewer=self.reviewer,
                               rubric_sha256=self.rubric_sha256,evidence=ep.read_bytes())

    def retain(self, receipt, evidence, binding, case_digest):
        # Called only by the trusted owner-side independent review import;
        # never by the candidate executor or scoring path.
        result = validate_review(receipt,binding,case_digest,reviewer=self.reviewer,
                                 rubric_sha256=self.rubric_sha256,evidence=evidence)
        key = review_key(binding, case_digest)
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        path = self.root/key
        path.mkdir(mode=0o700,exist_ok=True)
        if (path.is_symlink() or self.root.stat().st_mode & 0o077
                or path.stat().st_mode & 0o077):
            raise ValueError("unsafe review store")
        integration.persist(path/"evidence.txt",evidence)
        integration.persist(path/"review.json",integration.canonical(receipt))
        if self.read(binding,case_digest) is not result:
            raise RuntimeError("review readback failed")
        return result
