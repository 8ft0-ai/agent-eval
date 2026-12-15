"""Bounded prospective Phase 2 controller, reusing historical GitHub transport.

Never invoked by the historical controller or an unfrozen design. An owner
must separately activate the exact release digest and twelve-cell window.
This module does not select credentials, alter settings, publish or merge.
"""
import json
import re
import subprocess
import time
from . import artifacts, integration as p, release

WORKFLOW_FILE='phase2-candidate.yml'


def list_runs(master,repository):
    return master.read_gh('run','list','-R',repository,'--workflow',WORKFLOW_FILE,'--limit','100',
                          '--json','databaseId,event,headSha,status,conclusion',json_result=True)


def activation(master,config,digest,max_ordinal,ref):
    release.validate(config,approved_digest=digest)
    if config['status']!='frozen' or config['dispatch_authorised'] is not True:
        raise ValueError('HOLD: frozen owner-approved release required')
    repository=config['repository']
    if master.repo()!=repository:raise ValueError('HOLD: owning repository mismatch')
    if type(max_ordinal) is not int or not 12<=max_ordinal<=96 or max_ordinal%12 or ('recovery' in config and max_ordinal!=12) or max_ordinal<release.first_ordinal(config):
        raise ValueError('invalid twelve-cell window')
    if 'execution_continuation' in config and max_ordinal!=config['execution_continuation']['max_ordinal']:
        raise ValueError('HOLD: execution continuation window mismatch')
    if not isinstance(ref,str) or not re.fullmatch(r'phase2-release-[A-Za-z0-9_.-]{1,64}',ref):
        raise ValueError('HOLD: immutable Phase 2 release tag required')
    if master.gh('api',f'repos/{repository}/commits/{ref}','--jq','.sha')!=config['runner_revision']:
        raise ValueError('HOLD: release tag revision mismatch')
    if (master.gh('variable','get','PHASE2_APPROVED_RELEASE_SHA256','-R',repository)!=digest or
            master.gh('variable','get','PHASE2_APPROVED_MAX_ORDINAL','-R',repository)!=str(max_ordinal)):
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


def recover_grade(master,config,prior,grader,*,approved_digest,max_ordinal,ref):
    """Recover grading only after exact release activation; never dispatch."""
    activation(master,config,approved_digest,max_ordinal,ref)
    return artifacts.recover_grade(master,config,prior,grader,approved_digest=approved_digest)


def run_cell(master,config,cell,ledger,counts,grader,*,approved_digest,max_ordinal,ref,prior=None):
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
    return artifacts.grade_cell(master,config,cell,ledger,counts,grader,artifact=artifact,approved_digest=approved_digest)
