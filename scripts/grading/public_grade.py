#!/usr/bin/env python3
"""Run transparent public grading in Docker, without executing candidate code on host."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
TASKS = {
    'root_cause.relay_request_correlation_001': 'root_cause/relay_request_correlation_001',
    'feature.minimal_report_format_001': 'feature/minimal_report_format_001',
    'review.unsigned_observer_token_001': 'review/unsigned_observer_token_001',
    'recovery.stale_handover_001': 'recovery/stale_handover_001',
    'diagnostics.ci_failure_investigation_001': 'diagnostics/ci_failure_investigation_001',
    'refactor.backwards_compatible_api_001': 'refactor/backwards_compatible_api_001',
    'security.auth_boundary_repair_001': 'security/auth_boundary_repair_001',
    'performance.incremental_regression_001': 'performance/incremental_regression_001',
}
IMAGE = 'agent-eval-public-grader:v1'


def grade(task: str, patch: Path) -> dict:
    if task not in TASKS:
        raise ValueError('Unsupported frozen task')
    patch = patch.resolve(strict=True)
    if not patch.is_file() or patch.stat().st_size > 256 * 1024:
        raise ValueError('Invalid patch')
    fixture = (ROOT / 'tasks/engineering' / TASKS[task]).resolve(strict=True)
    subprocess.run(['docker', 'build', '-q', '-t', IMAGE, '-f',
                    str(ROOT / 'scripts/grading/Dockerfile'),
                    str(ROOT / 'scripts/grading')], check=True, capture_output=True, timeout=180)
    command = [
        'docker', 'run', '--rm', '--network', 'none', '--read-only',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
        '--pids-limit', '64', '--memory', '512m', '--cpus', '1',
        '--user', '65534:65534', '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m',
        '--mount', f'type=bind,src={fixture},dst=/task,readonly',
        '--mount', f'type=bind,src={patch},dst=/candidate/result.patch,readonly',
        IMAGE,
    ]
    run = subprocess.run(command, capture_output=True, text=True, timeout=150)
    lines = run.stdout.strip().splitlines()
    if run.returncode not in (0, 2) or len(lines) != 1:
        raise RuntimeError('Isolated grader failed; no trustworthy receipt')
    receipt = json.loads(lines[0])
    if receipt.get('protocol') != 'public_visible_v1' or receipt.get('status') not in ('graded', 'ungradeable'):
        raise RuntimeError('Unexpected isolated grader result')
    return {'task': task, **receipt}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--task', required=True, choices=sorted(TASKS))
    p.add_argument('--patch', type=Path, required=True)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    started_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    start = time.monotonic()
    data = grade(args.task, args.patch)
    data["grader_started_at"] = started_at
    data["grader_elapsed_ms"] = max(0, int((time.monotonic() - start) * 1000))
    output = json.dumps(data, indent=2, sort_keys=True) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output)
    print(output)
    return 0 if data['status'] == 'graded' else 2


if __name__ == '__main__':
    sys.exit(main())
