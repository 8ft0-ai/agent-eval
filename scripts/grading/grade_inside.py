#!/usr/bin/env python3
"""Public, independently rerunnable VISIBLE-test grader. Runs inside isolated Docker."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path('/task')
PATCH = Path('/candidate/result.patch')
WORK = Path('/tmp/work')
MAX_PATCH = 256 * 1024


def reject(reason):
    print(json.dumps({"protocol": "public_visible_v1", "status": "ungradeable", "reason": reason}, sort_keys=True))
    return 2


def grade():
    raw = PATCH.read_bytes()
    if not raw or len(raw) > MAX_PATCH or b'\0' in raw:
        return reject('invalid_patch_size_or_encoding')
    try:
        text = raw.decode('utf-8')
    except UnicodeError:
        return reject('invalid_utf8')
    if not text.startswith('diff --git '):
        return reject('invalid_patch_header')
    paths = re.findall(r'^diff --git a/(\S+) b/(\S+)$', text, re.M)
    if not paths or len(paths) > 30:
        return reject('invalid_patch_paths')
    if any(a != b or not re.fullmatch(r'src/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+', a)
           for a, b in paths):
        return reject('non_source_patch')
    if any(line.startswith(('rename ', 'copy ', 'GIT binary patch', 'Binary files ', 'old mode ', 'new mode '))
           or (line.startswith(('new file mode ', 'deleted file mode ')) and not line.endswith('100644'))
           for line in text.splitlines()):
        return reject('unsafe_patch_operation')
    changed = {a for a, _ in paths}
    for line in text.splitlines():
        if line.startswith(('--- ', '+++ ')):
            target = line[4:]
            if target != '/dev/null' and (not target.startswith(('a/', 'b/')) or target[2:] not in changed):
                return reject('mismatched_patch_file')
    shutil.copytree(ROOT / 'repo_before', WORK, symlinks=False)
    shutil.copytree(ROOT / 'visible_tests', WORK / 'visible_tests', symlinks=False)
    if not (WORK / 'src').is_dir():
        return reject('missing_source_tree')
    for path in WORK.rglob('*'):
        if path.is_symlink():
            return reject('symlink_in_fixture')
    proc = subprocess.run(['git', 'apply', '--check', str(PATCH)], cwd=WORK, capture_output=True, timeout=12)
    if proc.returncode:
        return reject('patch_does_not_apply')
    proc = subprocess.run(['git', 'apply', str(PATCH)], cwd=WORK, capture_output=True, timeout=12)
    if proc.returncode:
        return reject('patch_apply_failure')
    result = subprocess.run(
        [sys.executable, '/grade/mini_pytest.py', 'tests', 'visible_tests', '--json-report',
         '--json-report-file=/tmp/work/report.json'],
        cwd=WORK, capture_output=True, text=True, timeout=90)
    report_path = WORK / 'report.json'
    if not report_path.is_file():
        return reject('test_report_missing')
    report = json.loads(report_path.read_text())
    summary = report.get('summary') or {}
    tests = report.get('tests') or []
    collected, passed, failed, errors = [summary.get(x) for x in ('collected', 'passed', 'failed', 'errors')]
    if (not all(type(x) is int and x >= 0 for x in (collected, passed, failed, errors))
        or collected < 1 or len(tests) != collected
        or collected != passed + failed + errors
        or report.get('collectors') or report.get('exitcode') not in (0, 1)
        or result.returncode != report['exitcode']
        or any(x.get('outcome') not in ('passed', 'failed', 'error') for x in tests)
        or len(set(x.get('nodeid') for x in tests)) != collected):
        return reject('test_integrity_failure')
    out = {
        'protocol': 'public_visible_v1',
        'status': 'graded',
        'visible_passed': passed,
        'visible_total': collected,
        'score_percent': round(100 * passed / collected, 2),
        'source_patch_sha256': hashlib.sha256(raw).hexdigest(),
        'test_outcomes': {x['nodeid']: x['outcome'] for x in tests},
    }
    print(json.dumps(out, sort_keys=True))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(grade())
    except (OSError, ValueError, subprocess.TimeoutExpired, json.JSONDecodeError):
        sys.exit(reject('grader_execution_error'))
