"""Small prospective measurement helpers; no change to frozen Phase 2 scoring.

The trusted evaluator owns operation classification and the transcript.
The candidate never sees the case, review decisions or these receipts.
"""
import re

from scripts.phase2 import callbacks, integration

# These are host-side operations, not candidate callback opportunities.
_HOST_ONLY = frozenset((
    "trusted_source_review", "trusted_callback_trace",
    "trusted_callback_multiset", "reset_trusted_callback_trace",
))
_CALLBACK_TASKS = frozenset((
    "phase2.plugin_lifecycle", "phase2.incremental_pipeline_regression",
))


def requires_callback_review(task, steps):
    """Source-only cases cannot corroborate a candidate callback.

    Retain independent source corroboration for all callback-task cases
    which execute candidate operations, including negative callback tests.
    """
    if task not in _CALLBACK_TASKS:
        return False
    if not steps or any(type(s) is not dict or type(s.get("op")) is not str
                        for s in steps):
        raise ValueError("invalid sealed operation list")
    return any(s["op"] not in _HOST_ONLY and not s["op"].startswith("trusted_fs:")
               for s in steps)


def replay_exchange(task, op, request_id, messages):
    """Replay a trusted recorded exchange through the same strict protocol.

    Return a content-addressed observation and callback trace. This is not
    Python-level callback attestation; source corroboration remains required.
    """
    if not isinstance(request_id, str) or re.fullmatch(r"[0-9a-f]{32}", request_id) is None:
        raise ValueError("invalid request identity")
    exchange = callbacks.Exchange(task, op)
    exchange.request_id = request_id
    traces = {"lifecycle": [], "transform": []}
    result = None
    for message in messages:
        kind, value = exchange.accept(message, traces)
        if kind == "observation":
            result = value
    if not exchange.done or result is None:
        raise ValueError("incomplete observation exchange")
    record = {"task": task, "op": op, "request_id": request_id,
              "observation": result, "traces": traces}
    return record, integration.digest(integration.canonical(record))


def adjudicate(validated_decisions, *, adjudicator=None):
    """Combine only independently validated receipts.

    Missing, contradictory or unverifiable evidence remains unresolved
    unless a designated independent adjudicator resolves the same criterion.
    No automatic majority votes or resampling of rejected assessments.
    """
    decisions = tuple(validated_decisions)
    if any(d is not None and type(d) is not bool for d in decisions):
        raise ValueError("invalid independent decision")
    if adjudicator is not None and type(adjudicator) is not bool:
        raise ValueError("invalid adjudicator decision")
    if decisions and all(d is True for d in decisions):
        return True
    if decisions and all(d is False for d in decisions):
        return False
    return adjudicator


class IndependentReviewStore:
    """Read already validated independent receipts under a frozen reviewer set.

    One independent definitive assessment is sufficient; contradictory actual
    receipts require a designated, distinct adjudicator. Missing receipts do
    not count as votes and all available receipt identities are retained.
    """
    def __init__(self, root, *, reviewers, adjudicator, rubric_sha256):
        from pathlib import Path
        from scripts.phase2 import source_review
        if not reviewers or len(set(reviewers)) != len(reviewers) or adjudicator in reviewers:
            raise ValueError("reviewer independence configuration")
        self.rubric_sha256 = rubric_sha256
        self.stores = [source_review.Store(Path(root)/r, reviewer=r, rubric_sha256=rubric_sha256)
                       for r in reviewers]
        self.adjudicator = source_review.Store(Path(root)/adjudicator, reviewer=adjudicator,
                                                rubric_sha256=rubric_sha256)
        self.receipts = {}

    def read(self, binding, case_digest):
        from scripts.phase2 import source_review
        key = source_review.review_key(binding, case_digest)
        decisions, provenance = [], []
        for store in [*self.stores, self.adjudicator]:
            val = store.read(binding, case_digest)
            if val is None:
                continue
            receipt = (store.root / key / "review.json").read_bytes()
            provenance.append({"reviewer": store.reviewer, "passed": val,
                               "receipt_sha256": integration.digest(receipt)})
            if store is not self.adjudicator:
                decisions.append(val)
        adjudication = self.adjudicator.read(binding, case_digest)
        result = adjudicate(decisions, adjudicator=adjudication)
        # An adjudicator resolves conflicts or unavailable primary evidence;
        # if contradicting a unanimous primary verdict, keep all evidence pending.
        if decisions and len(set(decisions)) == 1 and adjudication is not None and adjudication != decisions[0]:
            result = None
        self.receipts[key] = {"case_sha256": case_digest, "receipts": provenance, "decision": result}
        return result
