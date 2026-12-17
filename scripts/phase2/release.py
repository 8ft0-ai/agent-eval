"""Immutable Phase 2 release contract, deliberately unactivated in this PR.

The release is owner-side data (not part of the runner commit, avoiding a
self-referential revision). The owner-approved digest is an independent
activation input. Neither a draft nor a workflow input grants live authority.
"""
import json
import re
from pathlib import Path
from . import integration as p, materialise
from .capacity import CAPACITIES

SCHEMA = "phase2_release_v1"
LIMITS = {"max_unique_cells": 96, "max_cells_per_release": 12,
          "max_concurrent_cells": 1, "provider_request_cap": 128,
          "reported_token_cap": 3100000, "agent_timeout_seconds": 900,
          "workflow_timeout_minutes": 25, "additional_expenditure_aud": 0,
          "max_transient_retries": 2}
# The prospective aggregate accounting breaker cannot bind before all allowed
# requests at the largest published context plus output. This is an anomaly
# ceiling, not a workload target; request, wall-clock and financial gates stay.
CONTINUATION_LIMITS = dict(LIMITS, reported_token_cap=LIMITS["provider_request_cap"] *
                          max(context + output for context, output in CAPACITIES.values()))
ALIAS = "private/nvidia/nemotron-3.5-super-120b-a12b"
CONTAINED_FAILURE_POLICY = "contained_provider_failure_v1"
REJECTION_FAILURE_POLICY = "contained_provider_failure_v2"
RESILIENT_FAILURE_POLICY = "contained_provider_failure_v3"
CONTAINMENT_POLICY = "verified_containment_v4"
CONTAINED_FAILURE_POLICIES = (CONTAINED_FAILURE_POLICY, REJECTION_FAILURE_POLICY, RESILIENT_FAILURE_POLICY, CONTAINMENT_POLICY)
RESUME_POLICIES = (RESILIENT_FAILURE_POLICY, CONTAINMENT_POLICY)
# Retry service pressure and gateway/server failures, not authentication,
# payment, route/configuration, or unknown protocol errors.
SERVICE_TRANSIENT_STATUSES = frozenset((408, 429, 500, 502, 503, 504))
REQUEST_REJECTION_STATUSES = frozenset((400, 413, 422))
REJECTION_FAILURE_POLICIES = (REJECTION_FAILURE_POLICY, RESILIENT_FAILURE_POLICY)
TRANSIENT_STATUSES = frozenset((429, 503))


def missing_transient_usage(event, statuses=TRANSIENT_STATUSES):
    """Trusted relay observation only; no synthetic token or model receipt."""
    return (event.get('status') in statuses and event.get('error')=='http'
            and all(k in event and event[k] is None for k in
                ('served_model','finish_reason','prompt_tokens','completion_tokens',
                 'total_tokens','cached_tokens','reasoning_tokens','tool_calls')))


class SealedEvaluator:
    """Owner-selected grader with independently pinned release inputs."""

    def __init__(self, grade, files, metadata, *, verify_inputs):
        self._grade = grade
        self._files = {name: Path(path) for name, path in files.items()}
        self._metadata = p.canonical(metadata)
        self._verify_inputs = verify_inputs
        self._loaded_manifest = p.canonical(self.manifest())

    def manifest(self):
        self._verify_inputs()
        return {
            "schema": "phase2_private_evaluator_release_v1",
            "metadata": json.loads(self._metadata),
            "files": {name: p.digest(path.read_bytes()) for name, path in self._files.items()},
        }

    def verify(self, config):
        manifest = self.manifest()
        metadata = manifest["metadata"]
        if (any(metadata.get(key) != config[key]
                for key in ("grader_revision", "runner_revision", "holdout_sha256"))
                or p.canonical(manifest) != self._loaded_manifest
                or p.digest(self._loaded_manifest) != config["grader_release_sha256"]):
            raise ValueError("HOLD: private evaluator release mismatch")
        reviewer = metadata.get("reviewer")
        if type(reviewer) is not str or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", reviewer):
            raise ValueError("HOLD: owner-authorised reviewer required")

    def __call__(self, binding, source):
        return self._grade(binding, source)


def verify_evaluator(config, grader):
    if config["dispatch_authorised"]:
        if type(grader) is not SealedEvaluator:
            raise ValueError("HOLD: sealed private evaluator required")
        grader.verify(config)


def hex_value(value, width):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{"+str(width)+r"}",value) is not None


def draft(runner, holdout, grader, repository="8ft0-ai/agent-eval"):
    return {"schema": SCHEMA, "status": "draft", "dispatch_authorised": False, "repository": repository,
            "design_revision": p.DESIGN, "manifest_blob": p.MANIFEST_BLOB,
            "ordered_cells_sha256": p.digest(p.canonical(p.plan())),
            "runner_revision": runner,
            "task_revisions": {t:p.fixture_digest(t) for t in materialise.load_tasks()},
            "holdout_sha256": holdout, "grader_revision": grader,
            "grader_release_sha256": None, "harness_environment_receipts": None,
            "route_identity_receipts": None, "limits": dict(LIMITS)}


def first_ordinal(config):
    return config.get('execution_continuation', config.get('continuation', config.get('recovery', {}))).get('first_ordinal', 1)


def validate(config, *, runner=None, approved_digest=None):
    fields=set(draft(None,None,None))
    if type(config) is not dict or set(config) not in (fields, fields|{'recovery'}, fields|{'continuation'}, fields|{'execution_continuation'}):
        raise ValueError("invalid release fields")
    if 'execution_continuation' in config:
        continuation=config['execution_continuation']
        binding_fields={'previous_release_sha256','ledger_sha256','first_ordinal','max_ordinal'}
        if (type(continuation) is not dict or set(continuation) not in (binding_fields,binding_fields|{'failure_policy'})
                or ('failure_policy' in continuation and continuation['failure_policy'] not in CONTAINED_FAILURE_POLICIES)
                or any(not hex_value(continuation[k],64) for k in ('previous_release_sha256','ledger_sha256'))
                or type(continuation['first_ordinal']) is not int
                or type(continuation['max_ordinal']) is not int
                or not ((continuation['first_ordinal'] in (15,17) and continuation['max_ordinal']==24)
                        or (25<=continuation['first_ordinal']<=85
                            and (continuation['first_ordinal']-1)%12==0
                            and continuation['max_ordinal']==continuation['first_ordinal']+11)
                        or (continuation.get('failure_policy') in CONTAINED_FAILURE_POLICIES
                            and 25<=continuation['first_ordinal']<=continuation['max_ordinal']<=96
                            and continuation['max_ordinal']%12==0
                            and continuation['max_ordinal']-11<=continuation['first_ordinal']))
                or ('failure_policy' in continuation and continuation['first_ordinal']<25)):
            raise ValueError('invalid execution continuation binding')
    if 'continuation' in config:
        continuation=config['continuation']
        if (type(continuation) is not dict or set(continuation)!={'previous_release_sha256','ledger_sha256','first_ordinal'}
                or any(not hex_value(continuation[k],64) for k in ('previous_release_sha256','ledger_sha256'))
                or type(continuation['first_ordinal']) is not int or continuation['first_ordinal']!=13):
            raise ValueError("invalid prospective continuation binding")
    if 'recovery' in config:
        recovery=config['recovery']
        if (type(recovery) is not dict or set(recovery)!={'previous_release_sha256','ledger_sha256','failure_sha256','first_ordinal'}
                or any(not hex_value(recovery[k],64) for k in ('previous_release_sha256','ledger_sha256','failure_sha256'))
                or type(recovery['first_ordinal']) is not int or not 2<=recovery['first_ordinal']<=12):
            raise ValueError("invalid initial-window recovery binding")
    d=draft(config['runner_revision'],config['holdout_sha256'],config['grader_revision'],config['repository'])
    if type(config['repository']) is not str or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",config['repository']):raise ValueError("invalid owning repository")
    if 'continuation' in config or 'execution_continuation' in config:
        d['limits']=dict(CONTINUATION_LIMITS)
    for key in ("schema","design_revision","manifest_blob","ordered_cells_sha256","task_revisions","limits"):
        if config[key]!=d[key]:raise ValueError("release differs from reviewed design or proposed ceilings")
    # Bool is not a valid integer resource ceiling.
    if any(type(config['limits'][k]) is not int for k in LIMITS):raise ValueError("invalid limits")
    for name,width in (("runner_revision",40),("holdout_sha256",64),("grader_revision",40)):
        if not hex_value(config[name],width):raise ValueError("invalid release revision")
    if runner is not None and config['runner_revision']!=runner:raise ValueError("runner revision mismatch")
    if config['status']=="draft" and config['dispatch_authorised'] is False:
        if approved_digest is not None:raise ValueError("draft cannot activate dispatch")
        return p.digest(p.canonical(config))
    if config['status']!="frozen" or config['dispatch_authorised'] is not True:
        raise ValueError("invalid release state")
    if not hex_value(config['grader_release_sha256'],64):raise ValueError("missing grader release")
    h=config['harness_environment_receipts'];routes=config['route_identity_receipts']
    if type(h) is not dict or set(h)!=set(p.AGENTS):raise ValueError("incomplete harness environment")
    for agent,entry in h.items():
        if (type(entry) is not dict or set(entry)!={"version","environment_sha256"}
                or entry['version']!=p.VERSIONS[agent] or not hex_value(entry['environment_sha256'],64)):
            raise ValueError("invalid harness environment")
    if type(routes) is not dict or set(routes)!=set(p.MODELS):raise ValueError("incomplete route evidence")
    for profile,entry in routes.items():
        if (type(entry) is not dict or set(entry)!={"requested_model","served_model","qualification","evidence_sha256"}
                or entry['requested_model']!=p.ROUTES[profile] or not hex_value(entry['evidence_sha256'],64)):
            raise ValueError("invalid route evidence")
        exact=entry['served_model']==p.ROUTES[profile] and entry['qualification']=="provider_response_exact"
        alias=profile=="super" and entry['served_model']==ALIAS and entry['qualification']=="provider_route_alias_checkpoint_unverified"
        if not (exact or alias):raise ValueError("unverified route identity")
    digest=p.digest(p.canonical(config))
    if not hex_value(approved_digest,64) or approved_digest!=digest:
        raise ValueError("HOLD: no exact owner-approved release digest")
    return digest


def cell_at(ordinal):
    if type(ordinal) is not int or not 1<=ordinal<=96:raise ValueError("invalid ordinal")
    return p.plan()[ordinal-1]


def attempt_id(config, cell, *, approved_digest=None):
    digest=validate(config,approved_digest=approved_digest)
    if (cell not in p.plan() or cell["ordinal"]<first_ordinal(config)
            or cell["ordinal"]>config.get("execution_continuation",{}).get("max_ordinal",96)):
        raise ValueError("invalid release cell")
    return p.digest(p.canonical({"release_sha256":digest,"cell":cell}))[:24]


def load(raw, *, approved_digest=None, runner=None):
    if type(raw) is not bytes or not 0<len(raw)<=32768:raise ValueError("invalid release bytes")
    value=json.loads(raw)
    if p.canonical(value)!=raw:raise ValueError("release must be canonical JSON")
    validate(value,approved_digest=approved_digest,runner=runner)
    return value


class ReportedBudget:
    """Reported-token ceiling: stop admission after an incomplete/over-cap receipt.

    Provider usage arrives after a request; a single in-flight request can
    cross the threshold. Such a run is not accepted as a within-budget grade.
    No claim is made about billing or a strict pre-request token estimate.
    """
    def __init__(self, limit=LIMITS['reported_token_cap'], *, unknown_attempt_cap=None, transient_statuses=TRANSIENT_STATUSES):
        if type(limit) is not int or limit<=0:raise ValueError("invalid token cap")
        if unknown_attempt_cap is not None and (type(unknown_attempt_cap) is not int
                or unknown_attempt_cap<=0 or unknown_attempt_cap>limit):
            raise ValueError("invalid unknown attempt reservation")
        self.limit=limit;self.total=0;self.reason=None
        self.unknown_attempt_cap=unknown_attempt_cap
        self.transient_statuses=transient_statuses
        # Accounting upper bound, not reported usage and never emitted as such.
        self.reserved_unknown=0

    def admit(self):
        if self.reason is None and self.unknown_attempt_cap is not None:
            if self.total+self.reserved_unknown+self.unknown_attempt_cap>self.limit:
                self.reason='token_cap_headroom'
        return self.reason is None

    def observe(self,event):
        value=event.get('total_tokens')
        if type(value) is not int or value<0:
            if self.unknown_attempt_cap is not None and missing_transient_usage(event,self.transient_statuses):
                self.reserved_unknown+=self.unknown_attempt_cap
            else:
                self.reason=self.reason or 'usage_incomplete'
        else:
            self.total+=value
            if self.unknown_attempt_cap is not None and value>self.unknown_attempt_cap:
                self.reason=self.reason or 'route_capacity_exceeded'
        upper=self.total+self.reserved_unknown
        if upper>self.limit:self.reason=self.reason or 'token_cap_exceeded'
        elif upper==self.limit:self.reason=self.reason or 'token_cap_reached'
        return self.reason
