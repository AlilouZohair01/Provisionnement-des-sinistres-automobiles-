"""Verify the existing frozen experiment offline; record each command and its output."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/handover'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    protected = [ROOT / 'config/frozen_evaluation.json',
                 ROOT / 'data/processed/evaluation/final_scored_cells.csv',
                 ROOT / 'reports/reporting/dashboard/Auto_Claims_Dashboard.pbix']
    protected += sorted((ROOT / 'data/processed/reporting').glob('*.csv'))
    before = {str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in protected}
    result = {'release': 'v1.0.0-rc1', 'started_at_utc': datetime.now(timezone.utc).isoformat(),
              'python': sys.version, 'platform': platform.platform(),
              'processor': platform.processor(), 'logical_cpu_count': os.cpu_count(),
              'scope': 'Existing environment, offline frozen rerun; no fresh install or new selection/freeze.',
              'steps': [], 'status': 'running'}
    steps = [('tests', ['-m', 'pytest', '-q', '--junitxml=reports/handover/tests.xml']),
             ('intake', ['scripts/intake.py']), ('triangles', ['scripts/triangles.py']),
             ('final_evaluation', ['scripts/run_evaluation.py', 'final']),
             ('reporting', ['scripts/build_reporting.py'])]
    for name, args in steps:
        started = time.perf_counter()
        with (OUT / f'{name}.log').open('w', encoding='utf-8') as log:
            run = subprocess.run([sys.executable, '-X', 'utf8', *args], cwd=ROOT,
                                 stdout=log, stderr=subprocess.STDOUT)
        result['steps'].append({'name': name, 'arguments': args, 'exit_code': run.returncode,
                                'elapsed_seconds': round(time.perf_counter()-started, 3),
                                'log': f'{name}.log'})
        if run.returncode:
            result['status'] = 'failed'
            (OUT/'verification.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
            raise SystemExit(f'{name} failed; read reports/handover/{name}.log')
    result['pipeline_elapsed_seconds'] = round(sum(s['elapsed_seconds'] for s in result['steps'] if s['name'] != 'tests'), 3)
    result['protected_sha256'] = before
    result['unchanged'] = {name: sha(ROOT/name) == value for name, value in before.items()}
    with zipfile.ZipFile(protected[2]) as pbix:
        result['pbix_zip_integrity'] = pbix.testzip() is None
    result['status'] = 'passed' if all(result['unchanged'].values()) and result['pbix_zip_integrity'] else 'failed'
    result['completed_at_utc'] = datetime.now(timezone.utc).isoformat()
    (OUT/'verification.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2))
    if result['status'] != 'passed':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
