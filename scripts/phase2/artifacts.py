"""Phase 2 runner artefact intake and resumable independent grading.

Only the trusted controller may bind a run and retrieve its artefacts. The
candidate cannot access this ledger or private grader. No dispatch occurs
here. Draft qualification and activated release ledgers are distinct.
"""
from contextlib import contextmanager
import fcntl
import json
import re
import tempfile
from pathlib import Path
from . import integration as p, release, scoring

SYNTHETIC = "phase2_offline_artifact_v1"
PRODUCTION = "phase2_candidate_v1"
WORKFLOW = "Phase 2 candidate evaluation"
TERMINAL = frozenset(("graded","ungradeable","execution_failed","telemetry_invalid","model_identity_unverified"))


@contextmanager
def lock(ledger):
    ledger=Path(ledger).resolve()
    if ledger.is_relative_to(p.ROOT):raise ValueError("Phase 2 ledger must remain owner-local")
    ledger.mkdir(mode=0o700,parents=True,exist_ok=True)
    if ledger.stat().st_mode & 0o077:raise ValueError("ledger must be private")
    with (ledger/".controller.lock").open("a") as stream:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield ledger


def context(config,cell,approved_digest):
    sha=release.validate(config,approved_digest=approved_digest)
    ident=release.attempt_id(config,cell,approved_digest=approved_digest)
    scope=PRODUCTION if config['dispatch_authorised'] else SYNTHETIC
    return {"release_sha256":sha,"cell":cell,"attempt_id":ident,"scope":scope,"repository":config['repository'],
            "runner_revision":config['runner_revision'],"fixture_sha256":config['task_revisions'][cell['task']],
            "holdout_sha256":config['holdout_sha256'],"grader_revision":config['grader_revision']}


def path_for(root,identity):
    return root/(identity['attempt_id']+'.json')


def load_record(root,identity):
    path=path_for(root,identity)
    if path.is_symlink() or not path.is_file():raise RuntimeError("HOLD: missing dispatch intent")
    raw=path.read_bytes();record=json.loads(raw)
    if p.canonical(record)!=raw or record.get('identity')!=identity or record.get('attempt_id')!=identity['attempt_id']:
        raise RuntimeError("HOLD: conflicting dispatch intent")
    return path,record


def verify_retained(root, identity, record):
    p.verify_evidence(record,p.evidence_paths(root,identity['attempt_id']))
    incoming=root/'incoming'/identity['attempt_id']
    expected=record.get('incoming_sha256')
    if (not isinstance(expected,dict) or not expected or incoming.is_symlink()
            or set(expected)!=set(f.name for f in incoming.iterdir())):
        raise ValueError("HOLD: prior artefact missing")
    for name,sha in expected.items():
        if name not in ('run.json','telemetry.jsonl','result.patch'):
            raise ValueError("HOLD: unknown prior artefact")
        f=incoming/name
        if f.is_symlink() or not f.is_file() or p.digest(f.read_bytes())!=sha:
            raise ValueError("HOLD: prior artefact changed")
    return incoming


def verify_timeout_failure(old, identity, record, incoming, failure):
    """Disposition of the original, already terminal, unscored attempt."""
    from scripts.matrix110 import standalone as master
    if (record.get('status')!='model_identity_unverified'
            or record.get('workflow_conclusion')!='failure'
            or record.get('run_id')!=failure['run_id']
            or record.get('model_identity_qualification')!='model_identity_unverified'
            or record.get('grade') is not None
            or record.get('termination_reason')!='request_budget_exhausted'
            or record.get('agent_exit')!=125
            or validate_run(record['run'],identity,record['dispatch_baseline'])!=record['run_id']):
        raise ValueError("HOLD: prior timeout not eligible")
    raw=(incoming/'run.json').read_bytes()
    telemetry=(incoming/'telemetry.jsonl').read_bytes()
    receipt=json.loads(raw)
    if (p.canonical(receipt)!=raw
            or p.digest(raw)!=record.get('runner_receipt_sha256')
            or p.digest(telemetry)!=record.get('telemetry_sha256')
            or p.digest(raw)!=failure['runner_receipt_sha256']
            or p.digest(telemetry)!=failure['telemetry_sha256']):
        raise ValueError("HOLD: timeout evidence differs")
    cell=identity['cell']
    expected={'scope':identity['scope'],'attempt_id':identity['attempt_id'],
              'run_id':record['run_id'],'run_attempt':'1','release_sha256':identity['release_sha256'],
              'source_revision':identity['runner_revision'],'fixture_sha256':identity['fixture_sha256'],
              'agent':cell['agent'],'task':cell['task'],'model_profile':cell['model'],
              'version':p.VERSIONS[cell['agent']],'provider':'NVIDIA','requested_model':p.ROUTES[cell['model']],
              'environment_sha256':old['harness_environment_receipts'][cell['agent']]['environment_sha256']}
    if any(receipt.get(k)!=v for k,v in expected.items()):
        raise ValueError("HOLD: timeout identity differs")
    events=master.validate_telemetry(telemetry,{'run_id':record['run_id'],
        'source_revision':identity['runner_revision'],'provider':'NVIDIA',
        'requested_model':expected['requested_model'],'llm_attempts':receipt['upstream_requests'],
        'hash':receipt['telemetry_sha256'],'events':receipt['telemetry_event_count']})
    if not p.first_request_timeout(receipt,events,old['limits']):
        raise ValueError("HOLD: unverified first-request timeout")


def verify_recovery(config, prior):
    """Verify initial-window recovery; retain each predecessor in place.

    A pre-inference setup failure can be retried at its ordinal. A verified
    terminal first-request upstream timeout is retained ungraded and skipped.
    A chained predecessor requires its own complete original proof.
    """
    recovery=config.get('recovery')
    if recovery is None:
        if prior is not None:raise ValueError("unexpected predecessor")
        return
    if not isinstance(prior,tuple) or len(prior) not in (3,4):
        raise ValueError("HOLD: original release and failure evidence required")
    old,old_ledger,proof=prior[:3]
    ancestor=prior[3] if len(prior)==4 else None
    digest=recovery['previous_release_sha256']
    release.validate(old,approved_digest=digest)
    start=recovery['first_ordinal']
    if old['runner_revision']==config['runner_revision'] or release.first_ordinal(old)>=start:
        raise ValueError("HOLD: invalid original release")
    verify_recovery(old,ancestor)
    changed={'runner_revision','grader_release_sha256','recovery'}
    if {k:v for k,v in config.items() if k not in changed}!={k:v for k,v in old.items() if k not in changed}:
        raise ValueError("HOLD: recovery changes frozen experimental inputs")
    if type(proof) is not bytes or p.digest(proof)!=recovery['failure_sha256']:
        raise ValueError("HOLD: failure proof changed")
    failure=json.loads(proof)
    if (p.canonical(failure)!=proof or type(failure) is not dict
            or failure.get('runner_revision')!=old['runner_revision']):
        raise ValueError("HOLD: invalid failure proof")
    setup=(failure.get('reason')=='pre_inference_environment_mismatch'
           and set(failure)=={'run_id','runner_revision','reason','job_log_sha256'}
           and release.hex_value(failure['job_log_sha256'],64) and 'recovery' not in old)
    timeout=(failure.get('reason')=='terminal_provider_timeout'
             and set(failure)=={'run_id','runner_revision','reason','runner_receipt_sha256','telemetry_sha256'}
             and all(release.hex_value(failure[k],64) for k in ('runner_receipt_sha256','telemetry_sha256')))
    if not (setup or timeout):raise ValueError("HOLD: unsupported failure proof")
    last=start if setup else start-1
    root=Path(old_ledger).resolve()
    if root.is_relative_to(p.ROOT) or not root.is_dir() or root.stat().st_mode & 0o077:
        raise ValueError("HOLD: invalid original ledger")
    hashes={}
    for ordinal in range(release.first_ordinal(old),last+1):
        identity=context(old,release.cell_at(ordinal),digest)
        path,record=load_record(root,identity)
        hashes[path.name]=p.digest(path.read_bytes())
        if ordinal<last:
            if not continuation_allowed(record):raise ValueError("HOLD: prior outcome unresolved")
            verify_retained(root,identity,record)
        elif timeout:
            incoming=verify_retained(root,identity,record)
            verify_timeout_failure(old,identity,record,incoming,failure)
        elif (record.get('status')!='running' or record.get('workflow_conclusion')!='failure'
                or record.get('run_id')!=failure['run_id'] or record.get('incoming_sha256') is not None
                or (root/'incoming'/identity['attempt_id']).exists()
                or any(f.exists() or f.is_symlink() for f in p.evidence_paths(root,identity['attempt_id']).values())):
            raise ValueError("HOLD: prior failure not eligible for pre-inference recovery")
    if set(hashes)!=set(f.name for f in root.glob('*.json')) or p.digest(p.canonical(hashes))!=recovery['ledger_sha256']:
        raise ValueError("HOLD: original ledger differs from approved recovery")


def reserve(config,cell,ledger,*,approved_digest=None,baseline=0,prior=None):
    identity=context(config,cell,approved_digest)
    verify_recovery(config,prior)
    if type(baseline) is not int or baseline<0:raise ValueError("invalid dispatch baseline")
    with lock(ledger) as root:
        path=path_for(root,identity)
        if path.exists():
            _,record=load_record(root,identity)
            return False,record
        # A previous unfinished intent must be reconciled, never skipped.
        for prior in root.glob('*.json'):
            existing=json.loads(prior.read_bytes())
            if existing.get('identity',{}).get('release_sha256')!=identity['release_sha256']:
                raise RuntimeError("HOLD: different release in ledger")
            if existing.get('status') not in TERMINAL:
                raise RuntimeError("HOLD: prior attempt unresolved")
            p.verify_evidence(existing,p.evidence_paths(root,existing['attempt_id']))
            if identity['scope']==PRODUCTION and not continuation_allowed(existing):
                raise RuntimeError("HOLD: prior attempt requires scientific/operational disposition")
        if identity['scope']==PRODUCTION:
            done={json.loads(x.read_bytes())['identity']['cell']['ordinal'] for x in root.glob('*.json')}
            if done!=set(range(release.first_ordinal(config),cell['ordinal'])):raise RuntimeError("HOLD: frozen ordering violation")
        record={'identity':identity,'attempt_id':identity['attempt_id'],'status':'dispatch_intent','dispatch_baseline':baseline}
        p.persist(path,p.canonical(record))
        return True,record


def continuation_allowed(record):
    return (record.get('status')=='graded' or
            record.get('status')=='ungradeable' and record.get('reason')=='source_rejected' or
            record.get('status')=='execution_failed' and record.get('reason')=='unclean_candidate_execution'
            and record.get('termination_reason') in (None,'agent_timeout','request_budget_exhausted','phase2_output_cap_exceeded') or
            record.get('status')=='execution_failed' and record.get('reason')=='provider_transport'
            and record.get('termination_reason')=='upstream_timeout_usage_incomplete'
            and record.get('runner_termination_reason')=='request_budget_exhausted'
            and record.get('workflow_conclusion')=='failure' and record.get('grade') is None
            and record.get('model_identity_qualification')=='model_identity_unverified')


def validate_run(run,identity,baseline):
    expected_event='workflow_dispatch' if identity['scope']==PRODUCTION else 'offline_synthetic'
    if (type(run) is not dict or set(run)!={'id','event','head_sha','workflow','attempt','repository'}
            or type(run['id']) is not int or run['id']<=baseline or type(run['attempt']) is not int or run['attempt']!=1
            or run['event']!=expected_event or run['head_sha']!=identity['runner_revision']
            or run['workflow']!=WORKFLOW or run['repository']!=identity['repository']):
        raise ValueError("invalid trusted run provenance")
    return str(run['id'])


def bind_run(config,cell,ledger,run,*,approved_digest=None):
    identity=context(config,cell,approved_digest)
    with lock(ledger) as root:
        path,record=load_record(root,identity)
        run_id=validate_run(run,identity,record['dispatch_baseline'])
        if 'run' in record:
            if record['run']!=run:raise RuntimeError("HOLD: conflicting run binding")
            return record
        if record['status']!='dispatch_intent':raise RuntimeError("HOLD: invalid dispatch state")
        record.update(run=run,run_id=run_id,status='running')
        p.persist(path,p.canonical(record),replace=True)
        return record


def record_terminal(config,cell,ledger,terminal,*,approved_digest=None):
    identity=context(config,cell,approved_digest)
    with lock(ledger) as root:
        path,record=load_record(root,identity)
        if (record.get('run_id')!=str(terminal.get('id')) or terminal.get('status')!='completed'
                or terminal.get('head_sha')!=identity['runner_revision'] or terminal.get('event')!='workflow_dispatch'
                or terminal.get('conclusion') not in ('success','failure','cancelled','timed_out','skipped','action_required','startup_failure','stale','neutral')):
            raise ValueError("invalid terminal workflow evidence")
        old=record.get('workflow_conclusion')
        if old is not None and old!=terminal['conclusion']:raise RuntimeError("HOLD: conflicting workflow terminal evidence")
        record['workflow_conclusion']=terminal['conclusion']
        p.persist(path,p.canonical(record),replace=True)
        return record


def candidate_artifact(receipt,telemetry,patch,identity,run_id):
    """Shared runner-side source/telemetry artefact envelope, no private data."""
    if type(receipt) is not dict or type(telemetry) is not bytes or len(telemetry)>160*1024:
        raise ValueError("invalid candidate artifact")
    p.validate_patch(patch)
    for marker in (b'nvapi-',b'sk-or-',b'github_pat_'):
        if marker in patch:raise ValueError("unsafe candidate artifact")
    updated={**receipt,'scope':identity['scope'],'release_sha256':identity['release_sha256'],
             'attempt_id':identity['attempt_id'],'run_id':str(run_id),'run_attempt':'1',
             'fixture_sha256':identity['fixture_sha256'],'patch_sha256':p.digest(patch),
             'telemetry_sha256':p.digest(telemetry)}
    return {'run.json':p.canonical(updated),'telemetry.jsonl':telemetry,'result.patch':patch}


def grade_cell(master,config,cell,ledger,counts,grader,*,artifact=None,approved_digest=None):
    """Grade only a bound run; no executor callback and no repeated dispatch.

    On review-pending, original artefacts stay immutable. Later calls use the
    same bytes and may finish grading once independent evidence is available.
    An already persisted observation is reconciled without regrading.
    """
    identity=context(config,cell,approved_digest)
    release.verify_evaluator(config, grader)
    scoring.validate_counts(counts)
    with lock(ledger) as root:
        path,record=load_record(root,identity)
        staging=root/'incoming'/identity['attempt_id']
        names={'run.json':65536,'telemetry.jsonl':160*1024,'result.patch':p.MAX_PATCH}
        def stored():
            expected=record.get('incoming_sha256')
            if type(expected) is not dict or 'run.json' not in expected or not set(expected)<=set(names):
                raise RuntimeError("HOLD: original runner artifact unavailable")
            data={}
            for name,digest in expected.items():
                f=staging/name
                if f.is_symlink() or not f.is_file() or f.stat().st_size>names[name]:raise RuntimeError("HOLD: invalid stored artifact")
                data[name]=f.read_bytes()
                if p.digest(data[name])!=digest:raise RuntimeError("HOLD: runner artifact changed")
            if set(x.name for x in staging.iterdir())!=set(expected):raise RuntimeError("HOLD: unbound incoming artifact")
            return data
        if record['status'] in TERMINAL:
            p.verify_evidence(record,p.evidence_paths(root,identity['attempt_id']))
            stored()
            return record
        if record['status'] not in ('running','grading_pending') or 'run_id' not in record:
            raise RuntimeError("HOLD: unresolved dispatch")
        if identity['scope']==PRODUCTION and 'workflow_conclusion' not in record:
            raise RuntimeError("HOLD: workflow terminal state unverified")
        if artifact is not None:
            if type(artifact) is not dict or 'run.json' not in artifact or not set(artifact)<=set(names):
                raise ValueError("invalid candidate artifact")
            for name,raw in artifact.items():
                if type(raw) is not bytes or len(raw)>names[name]:raise ValueError("oversized candidate artifact")
            receipt=json.loads(artifact['run.json'])
            if p.canonical(receipt)!=artifact['run.json']:raise ValueError("noncanonical runner receipt")
            if 'result.patch' in artifact:
                p.validate_patch(artifact['result.patch'])
                if any(marker in artifact['result.patch'] for marker in (b'nvapi-',b'sk-or-',b'github_pat_')):
                    raise ValueError("unsafe candidate artifact")
            elif receipt.get('clean_exit') is True and not receipt.get('patch_withheld'):
                raise ValueError("HOLD: expected source artifact missing")
            if 'telemetry.jsonl' not in artifact and not receipt.get('telemetry_error'):
                raise ValueError("HOLD: expected telemetry missing")
            hashes={name:p.digest(raw) for name,raw in artifact.items()}
            if 'incoming_sha256' in record and record['incoming_sha256']!=hashes:raise RuntimeError("HOLD: runner artifact changed")
            for name,raw in artifact.items():p.persist(staging/name,raw)
            record['incoming_sha256']=hashes
        data=stored()
        receipt=json.loads(data['run.json']);raw=data.get('telemetry.jsonl',b'');patch=data.get('result.patch')
        if p.canonical(receipt)!=data['run.json']:raise ValueError("noncanonical stored receipt")
        record['expected_counts']=dict(counts) if 'expected_counts' not in record else record['expected_counts']
        if record['expected_counts']!=counts:raise RuntimeError("HOLD: frozen assertion count changed")
        record['status']='grading_pending'
        p.persist(path,p.canonical(record),replace=True)
        binding=scoring.validate_binding({'task':cell['task'],'attempt_id':identity['attempt_id'],
            'fixture_sha256':identity['fixture_sha256'],'patch_sha256':'0'*64,
            'holdout_sha256':identity['holdout_sha256'],'grader_revision':identity['grader_revision']})
        paths=p.evidence_paths(root,identity['attempt_id'])
        extra={'release_sha256':identity['release_sha256'],'fixture_sha256':identity['fixture_sha256'],'run_attempt':'1'}
        route=None
        if identity['scope']==PRODUCTION:
            extra['environment_sha256']=config['harness_environment_receipts'][cell['agent']]['environment_sha256']
            route=config['route_identity_receipts'][cell['model']]
        if paths['observation_sha256'].is_symlink():raise RuntimeError('HOLD: unsafe stored observation')
        if paths['observation_sha256'].is_file():
            previous=json.loads(paths['observation_sha256'].read_bytes())
            evaluate=lambda *_:previous
        elif identity['scope']==PRODUCTION:
            def evaluate(binding, source):
                observation = grader(binding, source)
                release.verify_evaluator(config, grader)
                return observation
        else:evaluate=grader
        try:
            with tempfile.TemporaryDirectory(prefix='phase2-artifact-grade-') as tmp:
                result=p._collect(master,cell,receipt,raw,patch,Path(tmp),binding,counts,evaluate,
                    identity['runner_revision'],paths,record,scope=identity['scope'],run_id=record['run_id'],
                    extra_identity=extra,limits=config['limits'],route_receipt=route)
        except scoring.ReviewPending:
            # The grader has not decided an outcome. No new candidate execution.
            p.persist(path,p.canonical(record),replace=True)
            return record
        record.update(result)
        p.verify_evidence(record,paths)
        p.persist(path,p.canonical(record),replace=True)
        return record
