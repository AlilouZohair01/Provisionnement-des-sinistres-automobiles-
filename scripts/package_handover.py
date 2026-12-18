"""Create and verify a local handover ZIP, excluding raw source and caches."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'v1.0.0-rc1'


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def main():
    verification = json.loads((ROOT/'reports/handover/verification.json').read_text())
    if verification['status'] != 'passed':
        raise SystemExit('Run verify_handover.py successfully before packaging.')
    for name, expected in verification['protected_sha256'].items():
        if sha((ROOT/name).read_bytes()) != expected:
            raise SystemExit(f'Protected artifact changed: {name}')
    roots = ['scripts', 'tests', 'config', 'reports', 'data/metadata',
             'data/processed/triangles', 'data/processed/models',
             'data/processed/evaluation', 'data/processed/reporting']
    paths = [ROOT/'README.md', ROOT/'.gitignore', *ROOT.glob('requirements*.txt')]
    for folder in roots:
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.is_file()
                     and not any(part in {'.pbi', '__pycache__', '.pytest_cache'} for part in p.parts)
                     and p.suffix not in {'.pyc', '.lock'})
    paths = sorted(set(paths))
    manifest = {'version': VERSION, 'created_at_utc': datetime.now(timezone.utc).isoformat(),
                'status': 'delivered_for_review_owner_acceptance_pending',
                'git_commit': None,
                'exclusions': ['raw source CSV', 'DuckDB database', 'virtual environment', 'temporary files', 'caches'],
                'files': {p.relative_to(ROOT).as_posix(): {'sha256': sha(p.read_bytes()), 'bytes': p.stat().st_size} for p in paths}}
    output = ROOT/'releases'
    output.mkdir(exist_ok=True)
    archive = output/f'Auto_Claims_Reserving_{VERSION}.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as package:
        for path in paths:
            package.write(path, path.relative_to(ROOT).as_posix())
        package.writestr('release_manifest.json', json.dumps(manifest, indent=2)+'\n')
    with zipfile.ZipFile(archive) as package:
        if package.testzip() is not None:
            raise SystemExit('ZIP integrity failed')
        for name, entry in manifest['files'].items():
            if sha(package.read(name)) != entry['sha256']:
                raise SystemExit(f'Packaged hash mismatch: {name}')
        assert not any(n.startswith('data/raw/') or n.endswith('.duckdb') for n in package.namelist())
    fingerprint = sha(archive.read_bytes())
    archive.with_suffix('.zip.sha256').write_text(f'{fingerprint}  {archive.name}\n', encoding='ascii')
    print(json.dumps({'archive': str(archive), 'files': len(paths), 'bytes': archive.stat().st_size,
                      'sha256': fingerprint, 'all_packaged_file_hashes_verified': True}, indent=2))


if __name__ == '__main__':
    main()
