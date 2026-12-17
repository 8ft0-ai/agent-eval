"""Phase 2 runner artefact intake and resumable independent grading.

Only the trusted controller may bind a run and retrieve its artefacts. The
candidate cannot access this ledger or private grader. No dispatch occurs
here. Draft qualification and activated release ledgers are distinct.
"""
from contextlib import contextmanager
import fcntl
import json
import re
import socket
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


def _private_read(path, limit=262144):
    path=Path(path)
    if (path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077
            or not 0 < path.stat().st_size <= limit):
        raise ValueError("HOLD: missing or unsafe recovery evidence")
    raw=path.read_bytes()
    obj=json.loads(raw)
    if p.canonical(obj)!=raw:
        raise ValueError("HOLD: noncanonical recovery evidence")
    return raw,obj


def supplemental_directory(old_ledger, attempt_id):
    """One owner-local supplemental ledger per original attempt, across releases."""
    if not isinstance(attempt_id,str) or not re.fullmatch(r'[0-9a-f]{24}',attempt_id):
        raise ValueError("HOLD: invalid original attempt")
    return Path(old_ledger).resolve().parent/('recovery-'+attempt_id)/'recovered-grading'


def _original_worker_disposition(receipt, attempt_id):
    def evidence_text(value):
        return isinstance(value,str) and bool(value.strip())
    if (type(receipt) is not dict or receipt.get('attempt_id')!=attempt_id
            or not evidence_text(receipt.get('host'))):
        raise ValueError("HOLD: invalid original worker disposition")
    common={'schema','attempt_id','host','confirmed','evidence'}
    if (receipt.get('schema')=='phase2_grader_cleanup_v1' and set(receipt)==common
            and receipt['confirmed'] is True and evidence_text(receipt['evidence'])):
        return {'status':'cleanup_confirmed','host':receipt['host']}
    # This records an unresolved original cleanup, not a cleanup success.
    # The owner's exact release approval binds the evidence in the receipt.
    if (receipt.get('schema')=='phase2_grader_abandonment_v1'
            and set(receipt)==common|{'recovery_host'}
            and receipt['confirmed'] is False
            and evidence_text(receipt['recovery_host'])
            and receipt['host'].strip().casefold()!=receipt['recovery_host'].strip().casefold()
            and type(receipt['evidence']) is dict
            and set(receipt['evidence'])=={'runtime_isolation','retained_evidence_isolation','dispatch_isolation'}
            and all(evidence_text(v) for v in receipt['evidence'].values())):
        return {'status':'isolated_abandonment','host':receipt['host'],
                'recovery_host':receipt['recovery_host']}
    raise ValueError("HOLD: original worker cleanup or isolated abandonment not established")


def _grader_recovery_context(config, old, identity, record, incoming, failure, directory, record_sha):
    """Only a clean retained run with an infrastructure grading failure qualifies."""
    if (record.get('status')!='ungradeable' or record.get('reason')!='cleanup_unconfirmed'
            or record.get('evaluation_timed_out') is not True
            or record.get('workflow_conclusion')!='success'
            or record.get('agent_exit')!=0 or record.get('grade') is not None
            or record.get('observation_sha256') is not None
            or record.get('run_id')!=failure['run_id']
            or record_sha!=failure['terminal_record_sha256']
            or record.get('model_identity_qualification') not in
                ('provider_response_exact','provider_route_alias_checkpoint_unverified')
            or validate_run(record['run'],identity,record['dispatch_baseline'])!=record['run_id']
            or set(record['incoming_sha256'])!={'run.json','telemetry.jsonl','result.patch'}):
        raise ValueError("HOLD: prior grading failure not eligible")
    scoring.validate_counts(record['expected_counts'])
    for name,key in (('run.json','runner_receipt_sha256'),('telemetry.jsonl','telemetry_sha256'),
                     ('result.patch','patch_sha256')):
        if record['incoming_sha256'][name]!=record.get(key):
            raise ValueError("HOLD: original grading evidence differs")
    directory=Path(directory)
    expected=supplemental_directory(incoming.parent.parent,identity['attempt_id'])
    if (failure['recovery_directory']!=str(expected) or directory.resolve()!=expected
            or directory.is_symlink() or directory.parent.is_symlink()
            or not directory.is_dir() or directory.stat().st_mode & 0o077
            or directory.parent.stat().st_mode & 0o077
            or expected.is_relative_to(p.ROOT) or expected.is_relative_to(incoming.parent.parent.resolve())):
        raise ValueError("HOLD: invalid supplemental recovery directory")
    directory=expected
    raw,cleanup=_private_read(directory/'cleanup.json')
    if p.digest(raw)!=failure['cleanup_sha256']:
        raise ValueError("HOLD: original worker disposition changed")
    disposition=_original_worker_disposition(cleanup,identity['attempt_id'])
    binding=scoring.validate_binding({'task':identity['cell']['task'],'attempt_id':identity['attempt_id'],
        'fixture_sha256':identity['fixture_sha256'],'patch_sha256':record['patch_sha256'],
        'holdout_sha256':identity['holdout_sha256'],'grader_revision':config['grader_revision']})
    context={'schema':'phase2_recovered_grading_v1','original_identity':identity,
             'original_record_sha256':record_sha,'recovery_release_sha256':p.digest(p.canonical(config)),
             'grader_release_sha256':config['grader_release_sha256'],'binding':binding,
             'cleanup_sha256':failure['cleanup_sha256'],'original_worker_disposition':disposition,
             'expected_counts':record['expected_counts']}
    return directory, context, record, incoming


def _verify_recovered_grade(recovery):
    directory,ctx,old,_=recovery
    _,record=_private_read(directory/'result.json')
    if (record.get('recovery')!=ctx or record.get('status')!='graded'
            or record.get('run_id')!=old['run_id'] or record.get('workflow_conclusion')!='success'
            or record.get('model_identity_qualification')!=old['model_identity_qualification']
            or record.get('telemetry_metrics')!=old['telemetry_metrics']
            or any(record.get(k)!=old.get(k) for k in
                   ('runner_receipt_sha256','telemetry_sha256','patch_sha256'))):
        raise ValueError("HOLD: recovered grade not established")
    paths=p.evidence_paths(directory,ctx['binding']['attempt_id'])
    p.verify_evidence(record,paths)
    _,observation=_private_read(paths['observation_sha256'])
    if scoring.score_observation(observation,ctx['binding'],ctx['expected_counts'])!=record.get('grade'):
        raise ValueError("HOLD: recovered grade differs from observation")
    return record


def verify_continuation(config, prior):
    """Bind the completed initial window and its original recovery chain.

    The exact owner-approved release accepts the frozen Cell 12 observation
    failure as unknown, not a score. No original record is edited or regraded.
    """
    if not isinstance(prior,tuple) or len(prior)!=3:
        raise ValueError("HOLD: completed initial ledger and recovery chain required")
    old, old_ledger, ancestor=prior
    binding=config['continuation']
    digest=binding['previous_release_sha256']
    release.validate(old,approved_digest=digest)
    if ('continuation' in old or old['runner_revision']==config['runner_revision']
            or not 1<=release.first_ordinal(old)<=12):
        raise ValueError("HOLD: invalid continuation predecessor")
    changed={'runner_revision','grader_release_sha256','recovery','continuation','limits'}
    if {k:v for k,v in config.items() if k not in changed}!={k:v for k,v in old.items() if k not in changed}:
        raise ValueError("HOLD: continuation changes frozen experimental inputs")
    verify_recovery(old,ancestor)
    root=Path(old_ledger)
    if root.is_symlink() or root.resolve().is_relative_to(p.ROOT) or not root.is_dir() or root.stat().st_mode & 0o077:
        raise ValueError("HOLD: invalid predecessor ledger")
    if isinstance(ancestor,tuple) and len(ancestor)==5 and Path(ancestor[4]).resolve().parent!=root.resolve():
        raise ValueError("HOLD: predecessor ledger differs from supplemental recovery")
    hashes={}
    for ordinal in range(release.first_ordinal(old),13):
        identity=context(old,release.cell_at(ordinal),digest)
        path,record=load_record(root,identity)
        observation_unknown=(ordinal==12 and record.get('status')=='ungradeable'
                             and record.get('reason')=='observation_unverified'
                             and record.get('grade') is None)
        if not (continuation_allowed(record) or observation_unknown):
            raise ValueError("HOLD: initial outcome unresolved")
        if (record.get('workflow_conclusion') not in ('success','failure')
                or type(record.get('dispatch_baseline')) is not int
                or validate_run(record.get('run'),identity,record['dispatch_baseline'])!=record.get('run_id')):
            raise ValueError("HOLD: invalid initial run provenance")
        verify_retained(root,identity,record)
        hashes[path.name]=p.digest(path.read_bytes())
    if set(hashes)!=set(f.name for f in root.glob('*.json')) or p.digest(p.canonical(hashes))!=binding['ledger_sha256']:
        raise ValueError("HOLD: initial ledger differs from approved continuation")


def verify_recovery(config, prior, *, pending_grade=False):
    """Verify initial-window recovery; retain each predecessor in place.

    A pre-inference setup failure can be retried at its ordinal. A verified
    terminal first-request upstream timeout is retained ungraded and skipped.
    A chained predecessor requires its own complete original proof.
    """
    if 'execution_continuation' in config:
        if pending_grade:raise ValueError('HOLD: execution continuation cannot recover a grade')
        return verify_execution_continuation(config,prior)
    if 'continuation' in config:
        if pending_grade:raise ValueError("HOLD: continuation cannot recover a grade")
        return verify_continuation(config,prior)
    recovery=config.get('recovery')
    if recovery is None:
        if prior is not None:raise ValueError("unexpected predecessor")
        return
    if not isinstance(prior,tuple) or len(prior) not in (3,4,5):
        raise ValueError("HOLD: original release and failure evidence required")
    old,old_ledger,proof=prior[:3]
    ancestor=prior[3] if len(prior)>=4 else None
    digest=recovery['previous_release_sha256']
    release.validate(old,approved_digest=digest)
    start=recovery['first_ordinal']
    if old['runner_revision']==config['runner_revision'] or release.first_ordinal(old)>start:
        raise ValueError("HOLD: invalid original release")
    verify_recovery(old,ancestor)
    if type(proof) is not bytes or p.digest(proof)!=recovery['failure_sha256']:
        raise ValueError("HOLD: failure proof changed")
    failure=json.loads(proof)
    if (p.canonical(failure)!=proof or type(failure) is not dict
            or failure.get('runner_revision')!=old['runner_revision']):
        raise ValueError("HOLD: invalid failure proof")
    legacy_setup=(failure.get('reason')=='pre_inference_environment_mismatch'
           and set(failure)=={'run_id','runner_revision','reason','job_log_sha256'}
           and release.hex_value(failure['job_log_sha256'],64) and 'recovery' not in old)
    # A later release may fail before inference at its very first ordinal.
    # The owner-approved proof binds the exact job's observed steps, log and
    # absence of artifacts; the original dispatch remains in its old ledger.
    harness_setup=(failure.get('reason')=='pre_inference_harness_setup_failure'
           and set(failure)=={'run_id','runner_revision','reason','job_log_sha256',
                              'job_id','job_steps','artifact_count'}
           and 'recovery' in old and len(prior)==4
           and release.hex_value(failure['job_log_sha256'],64)
           and type(failure['job_id']) is int and failure['job_id']>0
           and type(failure['artifact_count']) is int and failure['artifact_count']==0
           and failure['job_steps']=={'preflight':'success','install':'failure',
                                      'candidate':'skipped','upload':'success'})
    setup=legacy_setup or harness_setup
    if release.first_ordinal(old)==start and not harness_setup:
        raise ValueError("HOLD: invalid original release")
    timeout=(failure.get('reason')=='terminal_provider_timeout'
             and set(failure)=={'run_id','runner_revision','reason','runner_receipt_sha256','telemetry_sha256'}
             and all(release.hex_value(failure[k],64) for k in ('runner_receipt_sha256','telemetry_sha256')))
    grader_failure=(failure.get('reason')=='terminal_grader_failure'
                   and set(failure)=={'run_id','runner_revision','reason','terminal_record_sha256','cleanup_sha256','recovery_directory'}
                   and isinstance(failure['recovery_directory'],str)
                   and Path(failure['recovery_directory']).is_absolute()
                   and all(release.hex_value(failure[k],64) for k in ('terminal_record_sha256','cleanup_sha256')))
    if not (setup or timeout or grader_failure):raise ValueError("HOLD: unsupported failure proof")
    if grader_failure != (len(prior)==5):
        raise ValueError("HOLD: supplemental grading evidence scope mismatch")
    changed={'runner_revision','grader_release_sha256','recovery'}
    if grader_failure:
        changed.add('grader_revision')
        if config['grader_revision']==old['grader_revision']:
            raise ValueError("HOLD: versioned grader required")
    if {k:v for k,v in config.items() if k not in changed}!={k:v for k,v in old.items() if k not in changed}:
        raise ValueError("HOLD: recovery changes frozen experimental inputs")
    last=start if setup else start-1
    grading=None
    root=Path(old_ledger).resolve()
    if root.is_relative_to(p.ROOT) or not root.is_dir() or root.stat().st_mode & 0o077:
        raise ValueError("HOLD: invalid original ledger")
    if harness_setup and isinstance(ancestor,tuple) and len(ancestor)==5:
        if root!=Path(ancestor[4]).resolve().parent:
            raise ValueError("HOLD: setup failure outside original supplemental ledger")
    hashes={}
    for ordinal in range(release.first_ordinal(old),last+1):
        identity=context(old,release.cell_at(ordinal),digest)
        path,record=load_record(root,identity)
        hashes[path.name]=p.digest(path.read_bytes())
        if ordinal<last:
            if not continuation_allowed(record):raise ValueError("HOLD: prior outcome unresolved")
            verify_retained(root,identity,record)
        elif grader_failure:
            incoming=verify_retained(root,identity,record)
            grading=_grader_recovery_context(config,old,identity,record,incoming,failure,prior[4],hashes[path.name])
        elif timeout:
            incoming=verify_retained(root,identity,record)
            verify_timeout_failure(old,identity,record,incoming,failure)
        elif (record.get('status')!='running' or record.get('workflow_conclusion')!='failure'
                or record.get('run_id')!=failure['run_id'] or record.get('incoming_sha256') is not None
                or (root/'incoming'/identity['attempt_id']).exists()
                or any(f.exists() or f.is_symlink() for f in p.evidence_paths(root,identity['attempt_id']).values())):
            raise ValueError("HOLD: prior failure not eligible for pre-inference recovery")
        elif harness_setup:
            if (record.get('grade') is not None or record.get('observation_sha256') is not None
                    or type(record.get('dispatch_baseline')) is not int
                    or validate_run(record.get('run'),identity,record['dispatch_baseline'])!=record['run_id']):
                raise ValueError("HOLD: invalid pre-inference harness setup provenance")
    if set(hashes)!=set(f.name for f in root.glob('*.json')) or p.digest(p.canonical(hashes))!=recovery['ledger_sha256']:
        raise ValueError("HOLD: original ledger differs from approved recovery")
    if grading is not None:
        if pending_grade:return grading
        _verify_recovered_grade(grading)
    elif pending_grade:
        raise ValueError("HOLD: no terminal grading recovery")


def recover_grade(master,config,prior,grader,*,approved_digest):
    """One supplemental grading attempt from original, immutable candidate bytes."""
    release.validate(config,approved_digest=approved_digest)
    release.verify_evaluator(config,grader)
    recovery=verify_recovery(config,prior,pending_grade=True)
    directory,ctx,old,incoming=recovery
    disposition=ctx['original_worker_disposition']
    if (disposition['status']=='isolated_abandonment'
            and disposition['recovery_host']!=socket.gethostname()):
        raise ValueError("HOLD: recovery host differs from approved abandonment")
    with lock(directory) as locked:
        result_path=locked/'result.json'
        record={'recovery':ctx,'status':'grading_intent','run_id':old['run_id'],
                'workflow_conclusion':old['workflow_conclusion']}
        if result_path.exists() or result_path.is_symlink():
            _,previous=_private_read(result_path)
            if previous.get('recovery')!=ctx:
                raise ValueError("HOLD: conflicting supplemental grading")
            if previous.get('status')=='graded':
                return _verify_recovered_grade(recovery)
            if previous.get('status')!='grading_pending':
                raise RuntimeError("HOLD: supplemental grading already attempted or unresolved")
            record.update(previous)
            record['status']='grading_intent'
            p.persist(result_path,p.canonical(record),replace=True)
        else:
            p.persist(result_path,p.canonical(record))
        identity=ctx['original_identity'];cell=identity['cell'];binding=ctx['binding']
        previous_release=prior[0]
        receipt=json.loads((incoming/'run.json').read_bytes())
        raw=(incoming/'telemetry.jsonl').read_bytes();patch=(incoming/'result.patch').read_bytes()
        if any(p.digest(data)!=old['incoming_sha256'][name] for name,data in
               (('run.json',p.canonical(receipt)),('telemetry.jsonl',raw),('result.patch',patch))):
            raise ValueError("HOLD: retained evidence changed before supplemental grading")
        extra={'release_sha256':identity['release_sha256'],'fixture_sha256':identity['fixture_sha256'],
               'run_attempt':'1','environment_sha256':previous_release['harness_environment_receipts'][cell['agent']]['environment_sha256']}
        paths=p.evidence_paths(locked,identity['attempt_id'])
        def evaluate(bound,source):
            observation=grader(bound,source)
            release.verify_evaluator(config,grader)
            return observation
        try:
            with tempfile.TemporaryDirectory(prefix='phase2-recovered-grade-') as tmp:
                result=p._collect(master,cell,receipt,raw,patch,Path(tmp),binding,ctx['expected_counts'],
                    evaluate,identity['runner_revision'],paths,record,scope=identity['scope'],run_id=old['run_id'],
                    extra_identity=extra,limits=previous_release['limits'],route_receipt=previous_release['route_identity_receipts'][cell['model']])
        except scoring.ReviewPending:
            record['status']='grading_pending'
            p.persist(result_path,p.canonical(record),replace=True)
            return record
        record.update(result)
        p.verify_evidence(record,paths)
        p.persist(result_path,p.canonical(record),replace=True)
        if record['status']=='graded':
            verify_recovery(config,prior)
        return record


def reserve(config,cell,ledger,*,approved_digest=None,baseline=0,prior=None):
    identity=context(config,cell,approved_digest)
    verify_recovery(config,prior)
    if isinstance(prior,tuple) and len(prior)==5 and Path(prior[4]).resolve()!=(Path(ledger).resolve()/'recovered-grading'):
        raise ValueError("HOLD: supplemental grade outside this release ledger")
    if type(baseline) is not int or baseline<0:raise ValueError("invalid dispatch baseline")
    with lock(ledger) as root:
        path=path_for(root,identity)
        if path.exists():
            _,record=load_record(root,identity)
            return False,record
        # New opt-in execution continuation keeps assessment missingness separate.
        # Historical release reservation behaviour is unchanged.
        if 'execution_continuation' in config:
            expected={path_for(root,context(config,release.cell_at(n),approved_digest))
                      for n in range(release.first_ordinal(config),cell['ordinal'])}
            if set(root.glob('*.json'))!=expected:
                raise RuntimeError('HOLD: frozen ordering violation')
            run_ids=set()
            for n in range(release.first_ordinal(config),cell['ordinal']):
                _,existing=load_record(root,context(config,release.cell_at(n),approved_digest))
                if not execution_continuation_allowed(config,root,existing):
                    raise RuntimeError('HOLD: prior attempt requires scientific/operational disposition')
                if existing['run_id'] in run_ids:
                    raise RuntimeError('HOLD: duplicate bound run')
                run_ids.add(existing['run_id'])
            record={'identity':identity,'attempt_id':identity['attempt_id'],'status':'dispatch_intent','dispatch_baseline':baseline}
            p.persist(path,p.canonical(record))
            return True,record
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


def _verify_bound_terminal(config, root, record):
    """Read and bind the canonical record and actual first-attempt provenance."""
    if root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o077:
        raise ValueError("HOLD: unsafe execution ledger")
    digest=release.validate(config,approved_digest=p.digest(p.canonical(config)))
    cell=record.get('identity',{}).get('cell')
    identity=context(config,cell,digest)
    _,stored=load_record(root,identity)
    if (stored!=record or identity['scope']!=PRODUCTION
            or type(record.get('dispatch_baseline')) is not int
            or record['dispatch_baseline']<0
            or validate_run(record.get('run'),identity,record['dispatch_baseline'])!=record.get('run_id')
            or record.get('workflow_conclusion') not in ('success','failure')):
        raise ValueError("HOLD: invalid execution provenance")
    return identity


def verify_review_only(config,root,record,*,historical=False):
    """Re-run frozen intake on scratch bytes, stopping before private grading.

    A status string or hash alone is insufficient. Preserve actual identity,
    usage, resource, clean-exit and source gates. Never execute candidate code.
    """
    from scripts.matrix110 import standalone as master
    identity=_verify_bound_terminal(config,root,record)
    pending=(record.get('status')=='grading_pending'
             and record.get('review_pending_verified') is True
             and record.get('reason') is None and not historical)
    unknown=(record.get('status')=='ungradeable'
             and record.get('reason')=='observation_unverified'
             and 'review_pending_verified' not in record)
    timeout=(not historical and config.get('execution_continuation',{}).get('failure_policy') in release.RESUME_POLICIES
             and record.get('status')=='ungradeable' and record.get('reason')=='timeout'
             and record.get('grader_cleanup_verified') is True and 'review_pending_verified' not in record)
    if (not (pending or unknown or timeout) or record.get('workflow_conclusion')!='success'
            or record.get('grade') is not None or record.get('observation_sha256') is not None):
        raise ValueError("HOLD: not review-only missingness")
    scoring.validate_counts(record.get('expected_counts'))
    names={'run.json':'runner_receipt_sha256','telemetry.jsonl':'telemetry_sha256','result.patch':'patch_sha256'}
    expected=record.get('incoming_sha256')
    incoming=root/'incoming'/identity['attempt_id']
    paths=p.evidence_paths(root,identity['attempt_id'])
    if (type(expected) is not dict or set(expected)!=set(names)
            or incoming.is_symlink() or not incoming.is_dir()
            or set(f.name for f in incoming.iterdir())!=set(names)
            or paths['observation_sha256'].exists() or paths['observation_sha256'].is_symlink()):
        raise ValueError("HOLD: incomplete review-only evidence")
    data={}
    bounds={'run.json':65536,'telemetry.jsonl':160*1024,'result.patch':p.MAX_PATCH}
    for name,key in names.items():
        f=incoming/name;retained=paths[key]
        if any(x.is_symlink() or not x.is_file() or x.stat().st_size>bounds[name]
               for x in (f,retained)):
            raise ValueError("HOLD: unsafe retained review evidence")
        raw=f.read_bytes()
        if (p.digest(raw)!=expected[name] or expected[name]!=record.get(key)
                or retained.read_bytes()!=raw):
            raise ValueError("HOLD: retained review evidence changed")
        data[name]=raw
    receipt=json.loads(data['run.json'])
    if (p.canonical(receipt)!=data['run.json'] or
            any(x in data['result.patch'] for x in (b'nvapi-',b'sk-or-',b'github_pat_'))):
        raise ValueError("HOLD: invalid review-only artefact")
    cell=identity['cell']
    binding=scoring.validate_binding({'task':cell['task'],'attempt_id':identity['attempt_id'],
        'fixture_sha256':identity['fixture_sha256'],'patch_sha256':'0'*64,
        'holdout_sha256':identity['holdout_sha256'],'grader_revision':identity['grader_revision']})
    extra={'release_sha256':identity['release_sha256'],'fixture_sha256':identity['fixture_sha256'],
           'run_attempt':'1','environment_sha256':config['harness_environment_receipts'][cell['agent']]['environment_sha256']}
    def stop_before_grading(*_):
        raise scoring.ReviewPending
    with tempfile.TemporaryDirectory(prefix='phase2-review-only-') as tmp:
        scratch=Path(tmp)
        try:
            p._collect(master,cell,receipt,data['telemetry.jsonl'],data['result.patch'],scratch,
                binding,record['expected_counts'],stop_before_grading,identity['runner_revision'],
                p.evidence_paths(scratch,identity['attempt_id']),dict(record),scope=PRODUCTION,
                run_id=record['run_id'],extra_identity=extra,limits=config['limits'],
                route_receipt=config['route_identity_receipts'][cell['model']])
        except scoring.ReviewPending:
            return True
    raise ValueError("HOLD: frozen intake failed before independent grading")


def verify_deadline_interruption(config,root,record):
    return verify_interrupted_request(config,root,record)


def verify_interrupted_request(config,root,record,*,contained=False):
    """Accept only a verified terminal provider interruption with an accounted prefix.

    Keep the original telemetry_invalid disposition and unknown usage. Re-run
    the unchanged intake on scratch evidence; this is not a grading attempt.
    """
    from datetime import datetime, timedelta
    from scripts.matrix110 import standalone as master
    root=Path(root)
    identity=_verify_bound_terminal(config,root,record)
    deadline_stop=record.get('agent_exit')==124 and record.get('termination_reason')=='agent_timeout'
    accounting_stop=(contained and record.get('agent_exit')==125
                     and record.get('termination_reason')=='request_budget_exhausted')
    if (record.get('status')!='telemetry_invalid' or record.get('reason')!='usage_incomplete'
            or record.get('workflow_conclusion')!='failure' or not (deadline_stop or accounting_stop)
            or record.get('grade') is not None or record.get('review_pending_verified') is not None
            or record.get('patch_sha256') is not None or record.get('observation_sha256') is not None):
        raise ValueError("HOLD: not a terminal deadline interruption")
    incoming=verify_retained(root,identity,record)
    names={'run.json':65536,'telemetry.jsonl':160*1024,'result.patch':p.MAX_PATCH}
    if set(record['incoming_sha256'])!=set(names):
        raise ValueError("HOLD: incomplete interruption evidence")
    if any((incoming/n).stat().st_size>size for n,size in names.items()):
        raise ValueError("HOLD: oversized interruption evidence")
    data={n:(incoming/n).read_bytes() for n in names}
    receipt=json.loads(data['run.json']); raw=data['telemetry.jsonl']; patch=data['result.patch']
    if (p.canonical(receipt)!=data['run.json']
            or p.digest(data['run.json'])!=record.get('runner_receipt_sha256')
            or p.digest(raw)!=record.get('telemetry_sha256')
            or receipt.get('patch_sha256')!=p.digest(patch)
            or any(m in patch for m in (b'nvapi-',b'sk-or-',b'github_pat_'))):
        raise ValueError("HOLD: interruption artefact mismatch")
    p.validate_patch(patch)
    cell=identity['cell'];limits=config['limits'];route=config['route_identity_receipts'][cell['model']]
    binding=scoring.validate_binding({'task':cell['task'],'attempt_id':identity['attempt_id'],
        'fixture_sha256':identity['fixture_sha256'],'patch_sha256':'0'*64,
        'holdout_sha256':identity['holdout_sha256'],'grader_revision':identity['grader_revision']})
    scoring.validate_counts(record['expected_counts'])
    extra={'release_sha256':identity['release_sha256'],'fixture_sha256':identity['fixture_sha256'],
           'run_attempt':'1','environment_sha256':config['harness_environment_receipts'][cell['agent']]['environment_sha256']}
    def forbidden(*_):
        raise AssertionError("interrupted execution must never reach grading")
    with tempfile.TemporaryDirectory(prefix='phase2-deadline-evidence-') as tmp:
        scratch=Path(tmp)
        result=p._collect(master,cell,receipt,raw,patch,scratch,binding,record['expected_counts'],
            forbidden,identity['runner_revision'],p.evidence_paths(scratch,identity['attempt_id']),
            dict(record),scope=PRODUCTION,run_id=record['run_id'],extra_identity=extra,
            limits=limits,route_receipt=route)
    if any(record.get(k)!=v for k,v in result.items()) or result.get('status')!='telemetry_invalid' or result.get('reason')!='usage_incomplete':
        raise ValueError("HOLD: original intake disposition differs")
    events=master.validate_telemetry(raw,{'run_id':record['run_id'],'source_revision':identity['runner_revision'],
        'provider':'NVIDIA','requested_model':route['requested_model'],'llm_attempts':receipt['upstream_requests'],
        'hash':receipt['telemetry_sha256'],'events':receipt['telemetry_event_count']})
    execution=[e for e in events if e['event_type']=='agent' and e['data'].get('phase')=='execution']
    end=[e for e in events if e['event_type']=='agent' and e['data'].get('phase')=='termination']
    llm=[e for e in events if e['event_type']=='llm']
    deadline=limits['agent_timeout_seconds']; n=len(llm)
    if (len(execution)!=1 or len(end)!=1 or not 2<=n<=limits['provider_request_cap']
            or receipt.get('request_limit')!=limits['provider_request_cap']
            or receipt.get('clean_exit') is not False or receipt.get('agent_exit')!=record['agent_exit']
            or receipt.get('termination_reason')!=record['termination_reason']
            or receipt.get('phase2_budget_reason')!='usage_incomplete'
            or receipt.get('transient_retries')!=0 or receipt.get('local_budget_rejections')!=0
            or (deadline_stop and receipt.get('transport_failure_types') not in (['OSError'],['BrokenPipeError'],['ConnectionResetError']))
            or (accounting_stop and receipt.get('transport_failure_types') not in ([],['TimeoutError']))
            or receipt.get('provider_statuses')!=[200]*n
            or receipt.get('reported_models')!=[route['served_model']]
            or record.get('model_identity_qualification')!=route['qualification']
            or execution[0]['data'].get('exit_code')!=record['agent_exit']
            or end[0]['data'].get('termination')!=record['termination_reason']
            or (deadline_stop and abs(execution[0]['duration_ms']-1000*deadline)>5000)
            or (deadline_stop and abs(receipt['agent_duration_seconds']-deadline)>5)
            or receipt.get('phase2_terminal_finish_reason') is not None):
        raise ValueError("HOLD: deadline or route evidence differs")
    def stamp(e):
        return datetime.fromisoformat(e['started_at'].replace('Z','+00:00'))
    started=stamp(execution[0]); stopped=stamp(end[0])
    elapsed=(stopped-started).total_seconds()
    if (deadline_stop and abs(elapsed-deadline)>5
            or accounting_stop and (not 0<=elapsed<=deadline+5
                or abs(elapsed-execution[0]['duration_ms']/1000)>5
                or abs(elapsed-receipt['agent_duration_seconds'])>5)):
        raise ValueError("HOLD: inconsistent termination clock")
    if accounting_stop:
        # EOF without DONE or an actual idle timeout are trusted relay
        # observations. Generic transport/OSError may be a local byte cap;
        # do not accept that ambiguity outside the proven deadline case.
        categories=receipt.get('failure_categories')
        types=receipt.get('transport_failure_types')
        if (categories!=(['local_budget_exhausted'] if not types else ['upstream_transport','local_budget_exhausted'])
                or receipt.get('harness_error') is not None or receipt.get('agent_error') is not None
                or receipt.get('patch_withheld') is not None):
            raise ValueError('HOLD: unrelated execution failure')
    usage=[]; previous_end=started
    for i,e in enumerate(llm,1):
        d=e['data']; begin=stamp(e); finish=begin+timedelta(milliseconds=e['duration_ms'])
        if (d['logical_request']!=i or d['retry_ordinal']!=0 or d['status']!=200
                or d['served_model']!=route['served_model'] or begin<previous_end-timedelta(milliseconds=2)
                or d['latency_ms']!=e['duration_ms']):
            raise ValueError("HOLD: unexpected request sequence")
        previous_end=finish
        fields=('prompt_tokens','completion_tokens','total_tokens')
        if i<n:
            if (d['error'] is not None or not d['finish_reason'] or finish>stopped
                    or any(type(d[k]) is not int or d[k]<0 for k in fields)
                    or d['prompt_tokens']+d['completion_tokens']!=d['total_tokens']):
                raise ValueError("HOLD: incomplete preceding request")
            usage.append({k:d[k] for k in fields})
        else:
            if d['finish_reason'] is not None or any(d[k] is not None for k in fields):
                raise ValueError('HOLD: contradictory final receipt')
            if deadline_stop and (d['error']!='transport' or not begin<=stopped<=finish
                    or (finish-stopped).total_seconds()>425):
                raise ValueError("HOLD: final request does not straddle deadline")
            if accounting_stop:
                expected_error='timeout' if receipt['transport_failure_types'] else 'stream_incomplete'
                if d['error']!=expected_error or not -0.002<=(stopped-finish).total_seconds()<=5:
                    raise ValueError('HOLD: missing usage not corroborated by terminal provider interruption')
    metrics=result['telemetry_metrics']
    if contained and (sum(u['total_tokens'] for u in usage)+sum(release.CAPACITIES[route['requested_model']])
                      >limits['reported_token_cap']):
        raise ValueError('HOLD: insufficient accounting headroom for unknown final usage')
    if (receipt.get('usage_by_request')!=usage
            or sum(u['total_tokens'] for u in usage)>limits['reported_token_cap']
            or metrics['known_total_tokens']!=sum(u['total_tokens'] for u in usage)
            or metrics['reported_total_tokens'] is not None
            or metrics['requests']!=n or metrics['successful_responses']!=n-1):
        raise ValueError("HOLD: inconsistent prefix accounting")
    return True


REQUEST_REJECTION_STATUSES = frozenset((400, 413, 422))


def _replay_provider_missingness(config,root,record,*,allow_withheld=False):
    from scripts.matrix110 import standalone as master
    root=Path(root)
    identity=_verify_bound_terminal(config,root,record)
    incoming=verify_retained(root,identity,record)
    bounds={'run.json':65536,'telemetry.jsonl':160*1024,'result.patch':p.MAX_PATCH}
    names=set(record['incoming_sha256'])
    if (names!=set(bounds) and not (allow_withheld and names=={'run.json','telemetry.jsonl'})
            or any((incoming/n).stat().st_size>bounds[n] for n in names)):
        raise ValueError('HOLD: incomplete provider evidence')
    data={n:(incoming/n).read_bytes() for n in names}
    receipt=json.loads(data['run.json']);raw=data['telemetry.jsonl'];patch=data.get('result.patch')
    if (p.canonical(receipt)!=data['run.json']
            or p.digest(data['run.json'])!=record.get('runner_receipt_sha256')
            or p.digest(raw)!=record.get('telemetry_sha256')
            or patch is None and (receipt.get('patch_withheld')!='phase2_source_rejected'
                                  or receipt.get('patch_sha256') is not None)
            or patch is not None and (receipt.get('patch_sha256')!=p.digest(patch)
                or any(m in patch for m in (b'nvapi-',b'sk-or-',b'github_pat_')))):
        raise ValueError('HOLD: provider artefact mismatch')
    if patch is not None:p.validate_patch(patch)
    cell=identity['cell'];limits=config['limits'];route=config['route_identity_receipts'][cell['model']]
    binding=scoring.validate_binding({'task':cell['task'],'attempt_id':identity['attempt_id'],
        'fixture_sha256':identity['fixture_sha256'],'patch_sha256':'0'*64,
        'holdout_sha256':identity['holdout_sha256'],'grader_revision':identity['grader_revision']})
    scoring.validate_counts(record['expected_counts'])
    extra={'release_sha256':identity['release_sha256'],'fixture_sha256':identity['fixture_sha256'],
           'run_attempt':'1','environment_sha256':config['harness_environment_receipts'][cell['agent']]['environment_sha256']}
    def forbidden(*_):
        raise AssertionError('rejected request must never reach grading')
    with tempfile.TemporaryDirectory(prefix='phase2-provider-evidence-') as tmp:
        scratch=Path(tmp)
        result=p._collect(master,cell,receipt,raw,patch,scratch,binding,record['expected_counts'],
            forbidden,identity['runner_revision'],p.evidence_paths(scratch,identity['attempt_id']),
            dict(record),scope=PRODUCTION,run_id=record['run_id'],extra_identity=extra,
            limits=limits,route_receipt=route)
    if any(record.get(k)!=v for k,v in result.items()):
        raise ValueError('HOLD: original provider intake differs')
    events=master.validate_telemetry(raw,{'run_id':record['run_id'],'source_revision':identity['runner_revision'],
        'provider':'NVIDIA','requested_model':route['requested_model'],'llm_attempts':receipt['upstream_requests'],
        'hash':receipt['telemetry_sha256'],'events':receipt['telemetry_event_count']})
    return receipt,patch,result,events,limits,route


def verify_contained_rejection(config, root, record):
    """Verify a terminal request rejection without inventing identity or usage.

    Only request-specific HTTP errors are eligible; authentication, billing,
    route availability, throttling and ambiguous transport remain distinct.
    The original failed attempt and every recorded measurement are immutable.
    """
    from datetime import datetime, timedelta
    root=Path(root)
    if (record.get('status') not in ('model_identity_unverified','telemetry_invalid')
            or record.get('workflow_conclusion')!='failure'
            or record.get('agent_exit')!=125
            or record.get('termination_reason')!='request_budget_exhausted'
            or any(record.get(k) is not None for k in ('grade','review_pending_verified',
                'patch_sha256','observation_sha256'))):
        raise ValueError('HOLD: not an ungraded terminal request rejection')
    receipt,patch,result,events,limits,route=_replay_provider_missingness(config,root,record)
    execution=[e for e in events if e['event_type']=='agent' and e['data'].get('phase')=='execution']
    end=[e for e in events if e['event_type']=='agent' and e['data'].get('phase')=='termination']
    llm=[e for e in events if e['event_type']=='llm']
    n=len(llm);deadline=limits['agent_timeout_seconds']
    local=receipt.get('local_budget_rejections')
    duration=receipt.get('agent_duration_seconds')
    if (not 1<=n<=limits['provider_request_cap'] or len(execution)!=1 or len(end)!=1
            or receipt.get('upstream_requests')!=n
            or receipt.get('request_limit')!=limits['provider_request_cap']
            or receipt.get('clean_exit') is not False or receipt.get('agent_exit')!=125
            or receipt.get('termination_reason')!='request_budget_exhausted'
            or receipt.get('phase2_budget_reason')!='usage_incomplete'
            or receipt.get('transient_retries')!=0
            or type(local) is not int or not 0<=local<=limits['provider_request_cap']
            or receipt.get('transport_failure_types')!=[]
            or receipt.get('failure_categories')!=['local_budget_exhausted']
            or any(receipt.get(k) is not None for k in ('agent_error','harness_error','patch_withheld',
                'phase2_terminal_finish_reason'))
            or type(duration) not in (int,float) or not 0<=duration<=deadline+5
            or execution[0]['data'].get('exit_code')!=125
            or end[0]['data'].get('termination')!='request_budget_exhausted'
            or llm[-1]['data']['status'] not in REQUEST_REJECTION_STATUSES
            or receipt.get('provider_statuses')!=[200]*(n-1)+[llm[-1]['data']['status']]):
        raise ValueError('HOLD: rejection lifecycle or accounting differs')
    expected_status='model_identity_unverified' if n==1 else 'telemetry_invalid'
    expected_reason=None if n==1 else 'usage_incomplete'
    expected_identity='model_identity_unverified' if n==1 else route['qualification']
    if (result.get('status')!=expected_status or result.get('reason')!=expected_reason
            or record.get('status')!=expected_status or record.get('reason')!=expected_reason
            or record.get('model_identity_qualification')!=expected_identity
            or receipt.get('reported_models')!=([] if n==1 else [route['served_model']])
            or n==1 and patch):
        raise ValueError('HOLD: missing or contradictory served-model evidence')
    def stamp(e):
        return datetime.fromisoformat(e['started_at'].replace('Z','+00:00'))
    started=stamp(execution[0]);stopped=stamp(end[0])
    elapsed=(stopped-started).total_seconds()
    if (not 0<=elapsed<=deadline+5 or abs(elapsed-duration)>5
            or abs(elapsed-execution[0]['duration_ms']/1000)>5):
        raise ValueError('HOLD: rejection termination clock differs')
    usage=[];previous_end=started
    fields=('prompt_tokens','completion_tokens','total_tokens')
    for i,e in enumerate(llm,1):
        d=e['data'];begin=stamp(e);finish=begin+timedelta(milliseconds=e['duration_ms'])
        if (e['source']!='provider_relay' or d['logical_request']!=i
                or d['retry_ordinal']!=0 or d['backoff_ms'] is not None
                or begin<previous_end-timedelta(milliseconds=2)
                or d['latency_ms']!=e['duration_ms']):
            raise ValueError('HOLD: rejection request sequence differs')
        previous_end=finish
        if i<n:
            if (d['status']!=200 or d['served_model']!=route['served_model']
                    or d['error'] is not None or not d['finish_reason'] or finish>stopped
                    or any(type(d[k]) is not int or d[k]<0 for k in fields)
                    or d['prompt_tokens']+d['completion_tokens']!=d['total_tokens']):
                raise ValueError('HOLD: unaccounted or wrong-model prefix')
            usage.append({k:d[k] for k in fields})
        elif (d['error']!='http' or any(d[k] is not None for k in
                (*fields,'served_model','finish_reason','cached_tokens','reasoning_tokens','tool_calls'))
                or not -0.002<=(stopped-finish).total_seconds()<=5):
            raise ValueError('HOLD: terminal rejection not corroborated')
    total=sum(u['total_tokens'] for u in usage)
    metrics=result['telemetry_metrics']
    if (receipt.get('usage_by_request')!=(usage or None)
            or total+sum(release.CAPACITIES[route['requested_model']])>limits['reported_token_cap']
            or metrics['known_total_tokens']!=(total if usage else None)
            or metrics['reported_total_tokens'] is not None
            or metrics['requests']!=n or metrics['successful_responses']!=n-1):
        raise ValueError('HOLD: rejection accounting inconsistent')
    return True


def verify_contained_transients(config,root,record):
    """A recovered retry or terminal throttling failure is not a wrong model.

    Require every successful request to have the pinned identity and complete
    usage; reserve the full documented route capacity for every missing
    transient receipt. Preserve strict totals as unknown and never grade here.
    """
    from datetime import datetime,timedelta
    if (record.get('status') not in ('model_identity_unverified','telemetry_invalid')
            or any(record.get(k) is not None for k in ('grade','review_pending_verified',
                'patch_sha256','observation_sha256'))):
        raise ValueError('HOLD: not an ungraded transient outcome')
    receipt,patch,result,events,limits,route=_replay_provider_missingness(config,root,record)
    llm=[e for e in events if e['event_type']=='llm']
    execution=[e for e in events if e['event_type']=='agent' and e['data'].get('phase')=='execution']
    end=[e for e in events if e['event_type']=='agent' and e['data'].get('phase') in ('completion','termination')]
    n=len(llm);cap=sum(release.CAPACITIES[route['requested_model']])
    clean=receipt.get('clean_exit') is True
    last_status=llm[-1]['data']['status'] if llm else None
    rejected=last_status in REQUEST_REJECTION_STATUSES
    terminal_reason=None if clean else 'request_budget_exhausted' if rejected else 'provider_transient_exhausted'
    exit_code=0 if clean else 125 if rejected else 126
    local=receipt.get('local_budget_rejections')
    if (not 1<=n<=limits['provider_request_cap'] or len(execution)!=1 or len(end)!=1
            or receipt.get('request_limit')!=limits['provider_request_cap']
            or receipt.get('upstream_requests')!=n
            or receipt.get('agent_exit')!=exit_code or record.get('agent_exit')!=exit_code
            or receipt.get('termination_reason')!=terminal_reason or record.get('termination_reason')!=terminal_reason
            or record.get('workflow_conclusion')!=('success' if clean else 'failure')
            or receipt.get('phase2_budget_reason') not in (('usage_incomplete',) if rejected else (None,'token_cap_reached'))
            or receipt.get('failure_categories')!=(['upstream_transient','local_budget_exhausted'] if rejected else ['upstream_transient'])
            or receipt.get('transport_failure_types')!=[]
            or type(local) is not int or not 0<=local<=(limits['provider_request_cap'] if rejected else 0)
            or any(receipt.get(k) is not None for k in ('agent_error','harness_error','patch_withheld'))
            or end[0]['data'].get('termination')!=terminal_reason
            or receipt.get('phase2_terminal_finish_reason')!=llm[-1]['data']['finish_reason']):
        raise ValueError('HOLD: transient lifecycle or accounting differs')
    def stamp(e):return datetime.fromisoformat(e['started_at'].replace('Z','+00:00'))
    started=stamp(execution[0]);stopped=stamp(end[0])
    elapsed=(stopped-started).total_seconds();duration=receipt.get('agent_duration_seconds')
    if (type(duration) not in (int,float) or not 0<=duration<=limits['agent_timeout_seconds']+5
            or not 0<=elapsed<=limits['agent_timeout_seconds']+5 or abs(elapsed-duration)>5
            or abs(elapsed-execution[0]['duration_ms']/1000)>5):
        raise ValueError('HOLD: transient termination clock differs')
    fields=('prompt_tokens','completion_tokens','total_tokens')
    usage=[];unknown=0;backoffs=[];previous=None;previous_end=started
    for i,e in enumerate(llm):
        d=e['data'];begin=stamp(e);finish=begin+timedelta(milliseconds=e['duration_ms'])
        if (e['source']!='provider_relay' or d['latency_ms']!=e['duration_ms']
                or not 0<=d['retry_ordinal']<=limits['max_transient_retries']
                or begin<previous_end-timedelta(milliseconds=50) or finish>stopped+timedelta(seconds=5)):
            raise ValueError('HOLD: transient request chronology differs')
        if previous is not None:
            if previous['backoff_ms'] is not None:
                if (d['logical_request']!=previous['logical_request']
                        or d['retry_ordinal']!=previous['retry_ordinal']+1
                        or begin<previous_end+timedelta(milliseconds=previous['backoff_ms']-50)):
                    raise ValueError('HOLD: retry was not the same backed-off request')
            elif previous['status']!=200 or d['logical_request']!=previous['logical_request']+1 or d['retry_ordinal']!=0:
                raise ValueError('HOLD: continued after a non-retryable terminal request')
        previous=d;previous_end=finish
        if d['status']==200:
            if (d['served_model']!=route['served_model'] or d['error'] is not None
                    or d['backoff_ms'] is not None or not d['finish_reason']
                    or any(type(d[k]) is not int or d[k]<0 for k in fields)
                    or d['prompt_tokens']+d['completion_tokens']!=d['total_tokens'] or d['total_tokens']>cap):
                raise ValueError('HOLD: unaccounted or wrong-model successful request')
            usage.append({k:d[k] for k in fields})
        elif release.missing_transient_usage(d):
            unknown+=1
            if d['backoff_ms'] is not None:
                if (i==n-1 or d['retry_ordinal']>=limits['max_transient_retries']
                        or not (30000*(d['retry_ordinal']+1)<=d['backoff_ms']<=120000)):
                    raise ValueError('HOLD: unbounded or unfinished retry')
                backoffs.append(d['backoff_ms'])
            elif i!=n-1:
                raise ValueError('HOLD: nonterminal unretried transient')
        elif (i==n-1 and rejected and d['error']=='http' and d['backoff_ms'] is None
                and all(d[k] is None for k in (*fields,'served_model','finish_reason','cached_tokens','reasoning_tokens','tool_calls'))):
            unknown+=1
        else:
            raise ValueError('HOLD: unknown provider failure mixed with retries')
    waits=receipt.get('retry_wait_seconds');total=sum(x['total_tokens'] for x in usage)
    expected_status='telemetry_invalid' if usage else 'model_identity_unverified'
    expected_reason='usage_incomplete' if usage else None
    expected_identity=route['qualification'] if usage else 'model_identity_unverified'
    m=result['telemetry_metrics']
    if (not unknown or (llm[-1]['data']['status']==200)!=clean
            or (not clean and not -5<=(stopped-previous_end).total_seconds()<=5)
            or (not usage and patch) or receipt.get('reported_models')!=([route['served_model']] if usage else [])
            or receipt.get('usage_by_request')!=(usage or None)
            or receipt.get('transient_retries')!=len(backoffs)
            or type(waits) is not list or len(waits)!=len(backoffs)
            or any(type(w) not in (int,float) or abs(w*1000-b)>11 for w,b in zip(waits,backoffs))
            or total+unknown*cap>limits['reported_token_cap']
            or record.get('status')!=expected_status or record.get('reason')!=expected_reason
            or record.get('model_identity_qualification')!=expected_identity
            or m['known_total_tokens']!=(total if usage else None)
            or m['reported_total_tokens'] is not None or m['requests']!=n or m['successful_responses']!=len(usage)):
        raise ValueError('HOLD: transient usage or identity proof differs')
    return True


def _has_provider_status(root, record, statuses_of_interest, *, terminal=True):
    # This is a selector, not proof. A positive match still requires full
    # retained artefact, intake, lifecycle and accounting verification.
    identity=record['identity']
    incoming=verify_retained(root,identity,record)
    path=incoming/'run.json'
    if path.stat().st_size>65536:raise ValueError('HOLD: oversized runner receipt')
    receipt=json.loads(path.read_bytes())
    statuses=receipt.get('provider_statuses')
    return (isinstance(statuses,list) and bool(statuses)
            and any(type(x) is int and x in statuses_of_interest
                    for x in (statuses[-1:] if terminal else statuses)))


def containment_candidate(record):
    """Select ungraded attempt outcomes, never integrity or grader holds."""
    return (record.get('status')=='model_identity_unverified'
            or record.get('status')=='telemetry_invalid' and record.get('reason')=='usage_incomplete'
            or record.get('status')=='execution_failed' and record.get('reason') in
                ('unclean_candidate_execution','provider_transport','phase2_budget_or_accounting')
            or record.get('status')=='ungradeable' and record.get('reason') in ('source_rejected','invalid_source'))


def verify_contained_outcome(config,root,record,*,legacy_boundary=False):
    """Orthogonal proof of candidate failure containment, not a new grade.

    Verify provenance, source quarantine, lifecycle, every request and the
    conservative resource envelope independently. Multiple contained faults
    compose; uncertainty about a boundary never becomes a successful score.
    """
    from datetime import datetime,timedelta
    def require(ok,reason):
        if not ok:raise ValueError('HOLD: containment '+reason)
    require(containment_candidate(record) and all(record.get(k) is None for k in
        ('grade','review_pending_verified','patch_sha256','observation_sha256')), 'not an ungraded candidate outcome')
    receipt,patch,result,events,limits,route=_replay_provider_missingness(config,root,record,allow_withheld=True)
    prior_policy=config['execution_continuation'].get('failure_policy')
    withheld=receipt.get('patch_withheld')
    code=receipt.get('source_rejection_code')
    if withheld:
        require(withheld=='phase2_source_rejected' and patch is None
            and receipt.get('patch_sha256') is None,'source quarantine inconsistent')
        # The previous trusted collector deliberately withheld all source
        # bytes but did not distinguish structural and operational causes.
        # Only the explicitly bound last historical failure may use this
        # compatibility proof; V4 must attest a safe, content-free cause.
        require(code in p.CONTAINED_SOURCE_CODES or
            (legacy_boundary and prior_policy==release.RESILIENT_FAILURE_POLICY and code is None),
            'source rejection cause unresolved or security-sensitive')
    else:
        require(patch is not None and code is None,'unexplained missing or conflicting source')
    require(all(receipt.get(k) is None for k in ('harness_error','agent_error','telemetry_error','actual_cost')),
            'unresolved harness, accounting or telemetry failure')
    llm=[e for e in events if e['event_type']=='llm']
    execution=[e for e in events if e['event_type']=='agent' and e['data'].get('phase')=='execution']
    end=[e for e in events if e['event_type']=='agent' and e['data'].get('phase') in ('completion','termination')]
    n=len(llm);clean=receipt.get('clean_exit');termination=receipt.get('termination_reason')
    budget_reason=receipt.get('phase2_budget_reason');exit_code=receipt.get('agent_exit')
    deadline=limits['agent_timeout_seconds'];local=receipt.get('local_budget_rejections')
    require(1<=n<=limits['provider_request_cap'] and len(execution)==len(end)==1
        and receipt.get('request_limit')==limits['provider_request_cap']
        and receipt.get('upstream_requests')==n and type(clean) is bool
        and type(exit_code) is int and (exit_code==0 if clean else True)
        and end[0]['data'].get('termination')==termination
        and type(local) is int and 0<=local<=limits['provider_request_cap']
        and budget_reason in (None,'usage_incomplete','token_cap_reached','token_cap_headroom'),
        'lifecycle or accounting control differs')
    require(clean==(exit_code==0 and llm[-1]['data']['status']==200)
        and (not clean or termination is None),'clean execution contradicts terminal evidence')
    require(termination in (None,'agent_timeout','request_budget_exhausted',
        'provider_transient_exhausted','phase2_output_cap_exceeded'),'unknown termination')
    require(record.get('workflow_conclusion')==('success' if clean and not withheld
        and budget_reason in (None,'token_cap_reached') else 'failure'),'terminal workflow differs')
    if 'passed' in receipt:
        require(receipt['passed'] is (record['workflow_conclusion']=='success'),'runner disposition differs')
    def stamp(e):return datetime.fromisoformat(e['started_at'].replace('Z','+00:00'))
    start=stamp(execution[0]);stop=stamp(end[0]);elapsed=(stop-start).total_seconds()
    duration=receipt.get('agent_duration_seconds')
    require(type(duration) in (int,float) and 0<=duration<=deadline+5
        and 0<=elapsed<=deadline+5 and abs(elapsed-duration)<=5
        and abs(elapsed-execution[0]['duration_ms']/1000)<=5,'termination clock differs')
    if termination=='agent_timeout':require(abs(elapsed-deadline)<=5,'deadline stop not corroborated')
    types=receipt.get('transport_failure_types')
    require(type(types) is list and all(t in ('TimeoutError','OSError','BrokenPipeError','ConnectionResetError')
        for t in types) and len(types)<=1,'unclassified transport failure')
    fields=('prompt_tokens','completion_tokens','total_tokens')
    context,output=release.CAPACITIES[route['requested_model']];cap=context+output
    usage=[];unknown=0;backoffs=[];previous=None;previous_end=start;served=set();transport_seen=False
    for i,e in enumerate(llm):
        d=e['data'];begin=stamp(e);finish=begin+timedelta(milliseconds=e['duration_ms'])
        last=i==n-1;status=d['status'];error=d['error'];backoff=d['backoff_ms']
        require(d['served_model'] in (None,route['served_model']),'unexpected served model')
        if d['served_model'] is not None:served.add(d['served_model'])
        require(d['latency_ms']==e['duration_ms'] and 0<=d['retry_ordinal']<=limits['max_transient_retries']
            and begin>=previous_end-timedelta(milliseconds=50),'request chronology differs')
        if previous is None:require(d['logical_request']==1 and d['retry_ordinal']==0,'first request differs')
        elif previous['backoff_ms'] is not None:
            require(d['logical_request']==previous['logical_request']
                and d['retry_ordinal']==previous['retry_ordinal']+1
                and begin>=previous_end+timedelta(milliseconds=previous['backoff_ms']-50),'retry chronology differs')
        else:
            require(previous['status']==200 and previous['error'] is None
                and previous['total_tokens'] is not None and d['logical_request']==previous['logical_request']+1
                and d['retry_ordinal']==0,'request after terminal failure')
        previous=d;previous_end=finish
        complete=all(type(d[k]) is int and d[k]>=0 for k in fields)
        missing=all(d[k] is None for k in fields)
        if complete:
            require(status==200 and error is None and d['served_model']==route['served_model']
                and d['finish_reason'] is not None and backoff is None
                and d['prompt_tokens']<=context and d['completion_tokens']<=output
                and d['prompt_tokens']+d['completion_tokens']==d['total_tokens'],
                'contradictory successful response or capacity exceeded')
            usage.append({k:d[k] for k in fields})
        else:
            require(missing and all(d[k] is None for k in ('cached_tokens','reasoning_tokens')),
                'partially contradictory usage')
            unknown+=1
            if release.missing_transient_usage(d,release.SERVICE_TRANSIENT_STATUSES):
                if backoff is not None:
                    require(d['retry_ordinal']<limits['max_transient_retries']
                        and 30000*(d['retry_ordinal']+1)<=backoff<=120000,'unbounded backoff')
                    backoffs.append(backoff)
                    if last:require(not clean and stop<=finish+timedelta(milliseconds=backoff+5000),
                        'unfinished retry not contained')
                else:require(last,'unretried service failure not terminal')
            elif release.missing_transient_usage(d,release.REQUEST_REJECTION_STATUSES):
                require(last and backoff is None,'request rejection not terminal')
            elif status==200 and error is None:
                require(last and d['served_model']==route['served_model'] and d['finish_reason'] is not None
                    and backoff is None,'unverified successful response')
            elif (status in (None,200) and error in ('timeout','stream_incomplete','transport')
                    and d['finish_reason'] is None):
                require(last and backoff is None,'interrupted request not terminal')
                if error=='timeout':
                    require(types==['TimeoutError'],'timeout lacks trusted transport evidence');transport_seen=True
                elif error=='stream_incomplete':
                    require(status==200 and types==[],'incomplete stream inconsistent')
                else:
                    require(termination=='agent_timeout' and bool(types)
                        and begin<=stop<=finish,'ambiguous transport outside deadline')
                    transport_seen=True
                if status is None:require(d['served_model'] is None,'response identity without response')
            else:raise ValueError('HOLD: containment provider identity, billing, route or failure unknown')
        if finish>stop+timedelta(seconds=5):
            require(last and termination=='agent_timeout' and finish<=stop+timedelta(seconds=425)
                and error in ('transport','timeout','stream_incomplete'),'request outlived bounded termination')
    require(bool(types)==transport_seen,'unmatched transport error')
    require(receipt.get('reported_models')==sorted(served)
        and record.get('model_identity_qualification')==(route['qualification'] if served else 'model_identity_unverified'),
        'served-model evidence differs')
    waits=receipt.get('retry_wait_seconds')
    require(type(waits) is list and receipt.get('transient_retries')==len(waits)==len(backoffs)
        and all(type(w) in (int,float) and abs(w*1000-b)<=11 for w,b in zip(waits,backoffs)),
        'retry accounting differs')
    known=sum(x['total_tokens'] for x in usage)
    upper=known+unknown*cap
    require((budget_reason!='usage_incomplete' or unknown>0)
        and (budget_reason!='token_cap_reached' or upper==limits['reported_token_cap'])
        and (budget_reason!='token_cap_headroom' or upper+cap>limits['reported_token_cap']),
        'accounting stop contradicts measured bounds')
    m=result['telemetry_metrics']
    require(receipt.get('usage_by_request')==(usage or None)
        and known+unknown*cap<=limits['reported_token_cap']
        and m['known_total_tokens']==(known if usage else None)
        and m['reported_total_tokens']==(None if unknown else known)
        and m['requests']==n and m['successful_responses']==sum(
            e['data']['status']==200 and e['data']['error'] is None for e in llm),
        'conservative accounting bound differs')
    require(receipt.get('phase2_terminal_finish_reason')==llm[-1]['data']['finish_reason'],
        'terminal finish metadata differs')
    # Check independent fault indicators, not an enumeration of combinations.
    categories=receipt.get('failure_categories');expected=set()
    transient_statuses=(release.SERVICE_TRANSIENT_STATUSES if prior_policy==release.CONTAINMENT_POLICY
        else release.TRANSIENT_STATUSES)
    if any(e['data']['status'] in transient_statuses for e in llm):expected.add('upstream_transient')
    if types or any(e['data']['status'] is None for e in llm):expected.add('upstream_transport')
    if termination=='request_budget_exhausted':expected.add('local_budget_exhausted')
    if not clean and llm[-1]['data']['finish_reason']=='length':expected.add('response_length_termination')
    if withheld:expected.add('source_rejected')
    if not clean and not expected:expected.add('agent_nonzero_exit')
    require(type(categories) is list and len(categories)==len(set(categories))
        and set(categories)==expected,'unexplained failure indicator')
    return True


def execution_continuation_allowed(config,root,record):
    """Only the newly approved contract opts in to review-only continuation."""
    if 'execution_continuation' not in config:
        return continuation_allowed(record)
    root=Path(root)
    identity=_verify_bound_terminal(config,root,record)
    policy=config['execution_continuation'].get('failure_policy')
    if policy==release.CONTAINMENT_POLICY and containment_candidate(record):
        return verify_contained_outcome(config,root,record)
    if (policy==release.RESILIENT_FAILURE_POLICY
            and record.get('status') in ('model_identity_unverified','telemetry_invalid')
            and _has_provider_status(root,record,release.TRANSIENT_STATUSES,terminal=False)):
        return verify_contained_transients(config,root,record)
    if (policy in release.REJECTION_FAILURE_POLICIES
            and record.get('status') in ('model_identity_unverified','telemetry_invalid')
            and _has_provider_status(root,record,REQUEST_REJECTION_STATUSES)):
        return verify_contained_rejection(config,root,record)
    if (config['execution_continuation']['first_ordinal']>=17
            and record.get('status')=='telemetry_invalid' and record.get('reason')=='usage_incomplete'):
        return verify_interrupted_request(config,root,record,
            contained=policy in release.CONTAINED_FAILURE_POLICIES)
    if continuation_allowed(record):
        verify_retained(root,identity,record)
        return True
    if (record.get('status')=='grading_pending' or
            record.get('status')=='ungradeable' and (record.get('reason')=='observation_unverified'
                or policy in release.RESUME_POLICIES and record.get('reason')=='timeout'
                    and record.get('grader_cleanup_verified') is True)):
        return verify_review_only(config,root,record)
    return False


def verify_execution_continuation(config,prior):
    """Bind the exact predecessor window and recursively preserve its history."""
    if not isinstance(prior,tuple) or len(prior)!=3:
        raise ValueError("HOLD: execution continuation predecessor required")
    old,ledger,ancestor=prior
    binding=config['execution_continuation'];digest=binding['previous_release_sha256']
    release.validate(old,approved_digest=digest)
    start=binding['first_ordinal']
    full_window=start>=25
    policy=binding.get('failure_policy')
    contained=policy in release.CONTAINED_FAILURE_POLICIES
    partial=full_window and (start-1)%12!=0
    old_binding=old.get('execution_continuation',{})
    old_policy=old_binding.get('failure_policy')
    if (old_policy and (not contained or
            release.CONTAINED_FAILURE_POLICIES.index(policy)<release.CONTAINED_FAILURE_POLICIES.index(old_policy))):
        raise ValueError('HOLD: contained failure policy removed')
    predecessor_ok=(start==15 and 'continuation' in old and release.first_ordinal(old)==13
                    or start==17 and 'execution_continuation' in old and release.first_ordinal(old)==15
                    or full_window and not partial and 'execution_continuation' in old
                    and old_binding['max_ordinal']==start-1
                    or partial and contained and old_binding.get('max_ordinal')==binding['max_ordinal']
                    and release.first_ordinal(old)<start)
    same_runner=old['runner_revision']==config['runner_revision']
    if (not predecessor_ok or same_runner and
            (not full_window or old['grader_release_sha256']!=config['grader_release_sha256'])):
        raise ValueError("HOLD: invalid execution continuation predecessor")
    changed={'runner_revision','grader_release_sha256','continuation','execution_continuation'}
    if {k:v for k,v in config.items() if k not in changed}!={k:v for k,v in old.items() if k not in changed}:
        raise ValueError("HOLD: execution continuation changes frozen inputs")
    verify_recovery(old,ancestor)
    root=Path(ledger)
    if root.is_symlink() or root.resolve().is_relative_to(p.ROOT) or not root.is_dir() or root.stat().st_mode & 0o077:
        raise ValueError("HOLD: invalid execution predecessor ledger")
    hashes={};run_ids=set()
    first=release.first_ordinal(old) if full_window else start-2
    for ordinal in range(first,start):
        identity=context(old,release.cell_at(ordinal),digest)
        path,record=load_record(root,identity)
        _verify_bound_terminal(old,root,record)
        if full_window:
            # A successor explicitly binds the stopped prefix. Only its last
            # terminal, ungraded provider interruption can use the new proof;
            # the predecessor's original release and records are untouched.
            if (partial and ordinal==start-1 and policy==release.CONTAINMENT_POLICY
                    and containment_candidate(record)):
                verify_contained_outcome(old,root,record,legacy_boundary=True)
            elif (partial and ordinal==start-1 and policy==release.RESILIENT_FAILURE_POLICY
                    and record.get('status') in ('model_identity_unverified','telemetry_invalid')
                    and _has_provider_status(root,record,release.TRANSIENT_STATUSES,terminal=False)):
                verify_contained_transients(old,root,record)
            elif (partial and ordinal==start-1 and policy in release.REJECTION_FAILURE_POLICIES
                    and record.get('status') in ('model_identity_unverified','telemetry_invalid')
                    and _has_provider_status(root,record,REQUEST_REJECTION_STATUSES)):
                verify_contained_rejection(old,root,record)
            elif (partial and ordinal==start-1 and record.get('status')=='telemetry_invalid'
                    and record.get('reason')=='usage_incomplete'):
                verify_interrupted_request(old,root,record,contained=True)
            elif not execution_continuation_allowed(old,root,record):
                raise ValueError("HOLD: predecessor execution unresolved")
        elif ordinal==13:
            if record.get('status')!='graded':raise ValueError("HOLD: Cell 13 outcome unresolved")
            verify_retained(root,identity,record)
        elif ordinal==14:
            verify_review_only(old,root,record,historical=True)
        elif ordinal==15:
            if not execution_continuation_allowed(old,root,record):
                raise ValueError('HOLD: Cell 15 execution unresolved')
        else:
            verify_deadline_interruption(old,root,record)
        if record['run_id'] in run_ids:raise ValueError("HOLD: duplicate predecessor run")
        run_ids.add(record['run_id']);hashes[path.name]=p.digest(path.read_bytes())
    if set(hashes)!=set(x.name for x in root.glob('*.json')) or p.digest(p.canonical(hashes))!=binding['ledger_sha256']:
        raise ValueError("HOLD: execution predecessor ledger changed")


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


def grade_cell(master,config,cell,ledger,counts,grader,*,artifact=None,approved_digest=None,verify_cleanup=None):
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
        # A crash before a fresh ReviewPending must not look review-ready.
        if 'execution_continuation' in config:record.pop('review_pending_verified',None)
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
            if 'execution_continuation' in config:
                record['review_pending_verified']=True
            p.persist(path,p.canonical(record),replace=True)
            return record
        record.update(result)
        p.verify_evidence(record,paths)
        p.persist(path,p.canonical(record),replace=True)
        # Only a typed evaluator timeout, with verified intake and explicit
        # owner-side cleanup confirmation, is separable from candidate execution.
        # An unexpected grader exception or CleanupUnconfirmed remains a HOLD.
        if (config.get('execution_continuation',{}).get('failure_policy') in release.RESUME_POLICIES
                and result.get('status')=='ungradeable' and result.get('reason')=='timeout'
                and verify_cleanup is not None):
            release.verify_evaluator(config,grader)
            if verify_cleanup() is not True:
                raise RuntimeError('HOLD: grader timeout cleanup not confirmed')
            record['grader_cleanup_verified']=True
            p.persist(path,p.canonical(record),replace=True)
            verify_review_only(config,root,record)
        return record
