"""Prospective hosted runner preflight; no provider access in this module."""
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from . import artifacts, integration as p, release


def activation(env):
    # Called before reading provider credentials or installing a candidate.
    raw=env.get('PHASE2_RELEASE_JSON','').encode()
    approved=env.get('PHASE2_APPROVED_RELEASE_SHA256','')
    if not release.hex_value(approved,64) or not release.hex_value(env.get('GITHUB_SHA'),40):raise ValueError('HOLD: no owner-approved Phase 2 release or exact runner SHA')
    config=release.load(raw,approved_digest=approved,runner=env.get('GITHUB_SHA'))
    if config['status']!='frozen' or config['dispatch_authorised'] is not True or env.get('GITHUB_REPOSITORY')!=config['repository']:
        raise ValueError('HOLD: unactivated release')
    ordinal=env.get('PHASE2_ORDINAL','');maximum=env.get('PHASE2_APPROVED_MAX_ORDINAL','')
    if not re.fullmatch(r'[1-9][0-9]?',ordinal) or not re.fullmatch(r'[1-9][0-9]?',maximum):
        raise ValueError('invalid bounded release window')
    ordinal,maximum=int(ordinal),int(maximum)
    if maximum>96 or maximum%12 or not max(maximum-11,release.first_ordinal(config))<=ordinal<=maximum:
        raise ValueError('HOLD: cell outside approved twelve-cell window')
    if 'recovery' in config and maximum!=12:raise ValueError('HOLD: recovery limited to initial window')
    if 'execution_continuation' in config and maximum!=config['execution_continuation']['max_ordinal']:
        raise ValueError('HOLD: execution continuation window mismatch')
    cell=release.cell_at(ordinal);identity=artifacts.context(config,cell,approved)
    if (env.get('PHASE2_ATTEMPT_ID')!=identity['attempt_id'] or env.get('GITHUB_RUN_ATTEMPT')!='1'
            or not re.fullmatch(r'[1-9][0-9]*',env.get('GITHUB_RUN_ID',''))):
        raise ValueError('HOLD: run or attempt identity mismatch')
    return config,cell,identity


def environment_receipt(cli,agent):
    """Bind actual installed package lock/binary and common runtime identity."""
    cli=Path(cli)
    if agent not in p.AGENTS:raise ValueError('unsupported harness')
    executable='dsh' if agent=='deepseek' else agent
    path=cli/'bin'/executable
    if not path.is_file():raise ValueError('missing installed harness')
    version=p.VERSIONS[agent]
    if agent=='opencode':
        result=subprocess.run([str(path),'--version'],capture_output=True,text=True,timeout=15,check=True)
        if not re.search(r'(?<![0-9])'+re.escape(version)+r'(?![0-9])',result.stdout.strip()):raise ValueError('harness version mismatch')
        dependency=p.digest(path.read_bytes());node=None
    else:
        package={'pi':'@earendil-works/pi-coding-agent','cline':'cline','deepseek':'@deepseek-ai/dsh'}[agent]
        lock=cli/'package-lock.json';metadata=cli/'node_modules'/package/'package.json'
        installed=json.loads(metadata.read_bytes())
        if installed['version']!=version or not lock.is_file():raise ValueError('harness version/lock mismatch')
        dependency=p.digest(lock.read_bytes());node=p.digest((cli/'bin/node').read_bytes())
    record={'agent':agent,'version':version,'dependency_sha256':dependency,'node_binary_sha256':node,
            'entrypoint_sha256':p.digest(path.read_bytes()),'python_version':platform.python_version(),
            'system':platform.system(),'machine':platform.machine()}
    return record,p.digest(p.canonical(record))


def check_environment(config,cell,cli):
    record,digest=environment_receipt(cli,cell['agent'])
    if config['harness_environment_receipts'][cell['agent']]['environment_sha256']!=digest:
        raise ValueError('HOLD: installed harness environment differs from freeze')
    return digest


def main():
    if sys.argv[1:]==['preflight']:
        _,cell,_=activation(os.environ)
        values={'SCREEN_AGENT':cell['agent'],'PILOT_MODEL_PROFILE':cell['model'],'SCREEN_TASK':cell['task'],
                'SCREEN_PHASE':'score','PILOT_PROVIDER':'NVIDIA'}
        with Path(os.environ['GITHUB_ENV']).open('a') as f:
            for key,value in values.items():f.write(key+'='+value+'\n')
        return
    if sys.argv[1:]==['environment']:
        receipt,digest=environment_receipt(Path(os.environ['RUNNER_TEMP'])/'cli',os.environ['SCREEN_AGENT'])
        print(p.canonical({'receipt':receipt,'environment_sha256':digest}).decode())
        return
    raise SystemExit('unsupported runner operation')

if __name__=='__main__':main()
