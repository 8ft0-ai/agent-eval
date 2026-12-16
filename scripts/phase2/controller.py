"""Bounded prospective Phase 2 controller, reusing historical GitHub transport.

Never invoked by the historical controller or an unfrozen design. An owner
must separately activate the exact release digest and twelve-cell window.
This module does not select credentials, alter settings, publish or merge.
"""
import json
import re
import subprocess
import time
from pathlib import Path
from . import artifacts, integration as p, release

WORKFLOW_FILE='phase2-candidate.yml'


def list_runs(master,repository):
    return master.read_gh('run','list','-R',repository,'--workflow',WORKFLOW_FILE,'--limit','100',
                          '--json','databaseId,event,headSha,status,conclusion',json_result=True)


class RecoverableActivationRead(RuntimeError):
    """Bounded read failure before an activation decision; not a mismatch."""


def activation_read(call, *, resilient):
    if not resilient:return call()
    for attempt in range(3):
        try:return call()
        except (RuntimeError,subprocess.TimeoutExpired,json.JSONDecodeError,OSError):
            if attempt==2:raise RecoverableActivationRead('HOLD: activation read unavailable') from None
            time.sleep(2**(attempt+1))


def activation(master,config,digest,max_ordinal,ref):
    release.validate(config,approved_digest=digest)
    if config['status']!='frozen' or config['dispatch_authorised'] is not True:
        raise ValueError('HOLD: frozen owner-approved release required')
    repository=config['repository']
    resilient=config.get('execution_continuation',{}).get('failure_policy')==release.RESILIENT_FAILURE_POLICY
    def read(call):return activation_read(call,resilient=resilient)
    if read(master.repo)!=repository:raise ValueError('HOLD: owning repository mismatch')
    if type(max_ordinal) is not int or not 12<=max_ordinal<=96 or max_ordinal%12 or ('recovery' in config and max_ordinal!=12) or max_ordinal<release.first_ordinal(config):
        raise ValueError('invalid twelve-cell window')
    if 'execution_continuation' in config and max_ordinal!=config['execution_continuation']['max_ordinal']:
        raise ValueError('HOLD: execution continuation window mismatch')
    if not isinstance(ref,str) or not re.fullmatch(r'phase2-release-[A-Za-z0-9_.-]{1,64}',ref):
        raise ValueError('HOLD: immutable Phase 2 release tag required')
    if read(lambda:master.gh('api',f'repos/{repository}/commits/{ref}','--jq','.sha'))!=config['runner_revision']:
        raise ValueError('HOLD: release tag revision mismatch')
    if (read(lambda:master.gh('variable','get','PHASE2_APPROVED_RELEASE_SHA256','-R',repository))!=digest or
            read(lambda:master.gh('variable','get','PHASE2_APPROVED_MAX_ORDINAL','-R',repository))!=str(max_ordinal)):
        raise ValueError('HOLD: repository activation differs from owner request')
    return repository


def run_provenance(master,repository,run_id,revision):
    raw=master.read_gh('api',f'repos/{repository}/actions/runs/{run_id}',json_result=True)
    if (raw.get('id')!=run_id or raw.get('head_sha')!=revision or raw.get('path')!='.github/workflows/'+WORKFLOW_FILE
            or raw.get('name')!=artifacts.WORKFLOW or raw.get('repository',{}).get('full_name')!=repository):
        raise RuntimeError('HOLD: workflow run provenance mismatch')
    return {'id':run_id,'event':raw.get('event'),'head_sha':raw.get('head_sha'),'workflow':raw.get('name'),
            'attempt':raw.get('run_attempt'),'repository':repository}


def reconcile(master,repository,record,revision):
    for _ in range(6):
        candidates=[r['databaseId'] for r in list_runs(master,repository)
                    if r['databaseId']>record['dispatch_baseline'] and r['event']=='workflow_dispatch' and r['headSha']==revision]
        if len(candidates)>1:raise RuntimeError('HOLD: multiple matching workflow runs')
        if len(candidates)==1:return run_provenance(master,repository,candidates[0],revision)
        time.sleep(2)
    raise RuntimeError('HOLD: unresolved dispatch; never retry a mutation')


def resume_inventory(master,config,ledger,prior_ids,*,approved_digest,max_ordinal,ref):
    """Read-only reconciliation before resuming an active, sealed window.

    The caller holds the exclusive window lock and verifies its predecessor
    chain and evaluator. No missing intent is recreated or dispatched here.
    """
    repository=activation(master,config,approved_digest,max_ordinal,ref)
    if config.get('execution_continuation',{}).get('failure_policy')!=release.RESILIENT_FAILURE_POLICY:
        raise ValueError('HOLD: restart policy not enabled')
    root=Path(ledger)
    if (root.is_symlink() or root.resolve().is_relative_to(p.ROOT)
            or root.exists() and (not root.is_dir() or root.stat().st_mode & 0o077)):
        raise ValueError('HOLD: unsafe restart ledger')
    first=release.first_ordinal(config)
    records=[]
    for ordinal in range(first,max_ordinal+1):
        identity=artifacts.context(config,release.cell_at(ordinal),approved_digest)
        path=artifacts.path_for(root,identity)
        if not path.exists() and not path.is_symlink():break
        _,record=artifacts.load_record(root,identity)
        records.append((ordinal,identity,record))
    expected={artifacts.path_for(root,i) for _,i,_ in records}
    if set(root.glob('*.json'))!=expected:
        raise ValueError('HOLD: restart ledger is not a contiguous prefix')
    # A crash may leave partial artefacts for a bound run, but not for an
    # unknown attempt. The existing intake validates all bytes on recovery.
    attempts={i['attempt_id'] for _,i,_ in records}
    for directory,suffix in (('patches','.patch'),('telemetry','.jsonl'),
            ('runner_receipts','.json'),('observations','.json'),('incoming','')):
        folder=root/directory
        if folder.is_symlink() or folder.exists() and not folder.is_dir():
            raise ValueError('HOLD: unsafe restart evidence directory')
        for path in folder.glob('*'):
            name=path.name
            if (path.is_symlink() or suffix and (not path.is_file() or not name.endswith(suffix))
                    or not suffix and not path.is_dir()
                    or (name[:-len(suffix)] if suffix else name) not in attempts):
                raise ValueError('HOLD: orphan restart evidence')
    runs=master.read_gh('run','list','-R',repository,'--workflow',WORKFLOW_FILE,
        '--event','workflow_dispatch','--limit','200',
        '--json','databaseId,event,headSha,status,conclusion',json_result=True)
    if (type(runs) is not list or len(runs)>=200
            or any(x['event']!='workflow_dispatch' or type(x['databaseId']) is not int for x in runs)):
        raise ValueError('HOLD: incomplete restart dispatch inventory')
    by_id={x['databaseId']:x for x in runs}
    if len(by_id)!=len(runs):raise ValueError('HOLD: duplicate workflow inventory')
    revision=config['runner_revision'];known=set(prior_ids);current=set()
    same={x['databaseId'] for x in runs if x['headSha']==revision}
    if not known<=same or any(by_id[i]['status']!='completed' for i in known):
        raise ValueError('HOLD: historical dispatch inventory differs')
    resume=first+len(records);unbound=None;active_id=None
    for j,(ordinal,identity,record) in enumerate(records):
        last=j==len(records)-1
        status=record.get('status');baseline=record.get('dispatch_baseline')
        if type(baseline) is not int or baseline<0:
            raise ValueError('HOLD: invalid restart baseline')
        if status=='dispatch_intent':
            if not last or 'run_id' in record or 'run' in record:
                raise ValueError('HOLD: conflicting restart intent')
            unbound=(identity,baseline);resume=ordinal;continue
        run_id=artifacts.validate_run(record.get('run'),identity,baseline)
        if record.get('run_id')!=run_id:
            raise ValueError('HOLD: restart run binding differs')
        run_id=int(run_id)
        if run_id in known|current or run_id not in same:
            raise ValueError('HOLD: duplicate or missing restart run')
        current.add(run_id);live=by_id[run_id]
        if run_provenance(master,repository,run_id,revision)!=record['run']:
            raise ValueError('HOLD: live restart provenance differs')
        if 'workflow_conclusion' in record and (live['status']!='completed'
                or live['conclusion']!=record['workflow_conclusion']):
            raise ValueError('HOLD: restart terminal evidence differs')
        ready=status in artifacts.TERMINAL or (status=='grading_pending' and record.get('review_pending_verified') is True)
        if ready:
            if live['status']!='completed' or not artifacts.execution_continuation_allowed(config,root,record):
                raise ValueError('HOLD: unresolved terminal disposition')
        elif last and status in ('running','grading_pending'):
            resume=ordinal
            if live['status']!='completed':active_id=run_id
        else:raise ValueError('HOLD: unresolved predecessor in active window')
    unexpected=same-known-current
    if unbound is not None:
        identity,baseline=unbound
        if len(unexpected)!=1:
            raise ValueError('HOLD: ambiguous dispatch intent; never redispatch')
        run_id=next(iter(unexpected))
        actual=run_provenance(master,repository,run_id,revision)
        if artifacts.validate_run(actual,identity,baseline)!=str(run_id):
            raise ValueError('HOLD: unresolved intent provenance')
        if by_id[run_id]['status']!='completed':active_id=run_id
    elif unexpected:
        raise ValueError('HOLD: unexpected scored dispatch')
    if {i for i,x in by_id.items() if x['status']!='completed'}!=({active_id} if active_id is not None else set()):
        raise ValueError('HOLD: unrelated unfinished dispatch')
    return resume


def recover_grade(master,config,prior,grader,*,approved_digest,max_ordinal,ref):
    """Recover grading only after exact release activation; never dispatch."""
    activation(master,config,approved_digest,max_ordinal,ref)
    return artifacts.recover_grade(master,config,prior,grader,approved_digest=approved_digest)


def run_cell(master,config,cell,ledger,counts,grader,*,approved_digest,max_ordinal,ref,prior=None,verify_cleanup=None):
    repository=activation(master,config,approved_digest,max_ordinal,ref)
    release.verify_evaluator(config, grader)
    if not max(max_ordinal-11,release.first_ordinal(config))<=cell['ordinal']<=max_ordinal:raise ValueError('HOLD: cell outside approved window')
    baseline=max((x['databaseId'] for x in list_runs(master,repository)),default=0)
    new,record=artifacts.reserve(config,cell,ledger,approved_digest=approved_digest,baseline=baseline,prior=prior)
    if record['status'] in artifacts.TERMINAL:
        return artifacts.grade_cell(master,config,cell,ledger,counts,grader,approved_digest=approved_digest)
    if new:
        payload=p.canonical({'release_json':p.canonical(config).decode(),'release_sha256':approved_digest,
                             'ordinal':str(cell['ordinal']),'attempt_id':record['attempt_id']})
        # Exactly one mutation. A timeout/nonzero outcome is ambiguous; resolve
        # via the recorded baseline, never retry a dispatch.
        try:
            subprocess.run(['gh','workflow','run',WORKFLOW_FILE,'-R',repository,'--ref',ref,'--json'],
                           input=payload,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=45,check=False)
        except (OSError,subprocess.TimeoutExpired):pass
    if 'run_id' not in record:
        run=reconcile(master,repository,record,config['runner_revision'])
        record=artifacts.bind_run(config,cell,ledger,run,approved_digest=approved_digest)
    run_id=int(record['run_id'])
    if 'workflow_conclusion' not in record:
        terminal=master.wait(repository,run_id)
        proof={'id':run_id,'status':terminal['status'],'head_sha':terminal['headSha'],
               'event':terminal['event'],'conclusion':terminal['conclusion']}
        record=artifacts.record_terminal(config,cell,ledger,proof,approved_digest=approved_digest)
    if record.get('incoming_sha256') is None:
        artifact=master.required_download(repository,run_id,f'candidate-{run_id}-1','run.json')
    else:artifact=None
    return artifacts.grade_cell(master,config,cell,ledger,counts,grader,artifact=artifact,approved_digest=approved_digest,verify_cleanup=verify_cleanup)
