"""Generate or verify the offline approval inventory without network access."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tomllib

from audit_i1_python import CACHE, METADATA, ORIGINALS, RAW_LIMIT, META_LIMIT, sha


def load(name):
    return json.loads((METADATA/name).read_text(encoding='utf-8'))


def index():
    lock = load('pypi-lock.json')
    py = load('pypi-audit-pe.json')
    native = load('native-audit.json')
    npm = load('npm-registry-verified.json')
    cargo = load('cargo-registry-verified.json')
    archive_files = [p for p in ORIGINALS.iterdir() if p.is_file()]
    meta_files = [p for p in METADATA.rglob('*') if p.is_file()]
    raw_total = sum(p.stat().st_size for p in archive_files)
    meta_total = sum(p.stat().st_size for p in meta_files)
    if raw_total > RAW_LIMIT or meta_total > META_LIMIT:
        raise ValueError('Approved cache limits exceeded')
    audit_paths = ['channel-rust-1.95.0.toml','channel-rust-1.95.0.toml.sha256','channel-rust-1.95.0.toml.asc',
        'rust-signature.log','postgresql-17.12-2-windows-x64-binaries.zip.sha256','pypi-lock.json','pypi-audit-pe.json',
        'native-lock.json','native-audit.json','npm-registry-verified.json','cargo-registry-verified.json',
        'tauri-upstream-Cargo.lock']
    for optional in ('i1-core-pure.txt','i1-core-binary.txt','npm-signature-results.json','npm-signing-keys.json'):
        if (METADATA/optional).exists():
            audit_paths.append(optional)
    parsed = tomllib.loads((METADATA/'tauri-upstream-Cargo.lock').read_text(encoding='utf-8'))
    return {
        'scope': 'DEP-I1-001 A; no dependency installation or binary execution',
        'cache': str(CACHE),
        'storage':{'raw_bytes':raw_total,'raw_count':len(archive_files),'metadata_bytes':meta_total,
                   'raw_limit_bytes':RAW_LIMIT,'metadata_limit_bytes':META_LIMIT},
        'records': {name:{'sha256':sha(METADATA/name), 'bytes':(METADATA/name).stat().st_size} for name in audit_paths},
        'native':[{k:v for k,v in p.items() if k not in ('notices','native_selected','links')} |
                  {'notice_count':len(p['notices']), 'selected_native_count':len(p.get('native_selected',[]))}
                  for p in native],
        'python': {'variants':lock['variants'], 'selected':[{k:v for k,v in p.items() if k!='requires_dist'}
                   for p in lock['selected'].values()], 'audit_errors':py['errors'],
                   'archive_count':len(py['archives']), 'expanded_bytes':sum(p['expanded_bytes'] for p in py['archives'])},
        'npm': {'project_lock':'blocked', 'entries':npm['entries'],'errors':npm['errors']},
        'cargo': {'project_lock':'blocked; upstream is multi-target reference', 'entries':cargo['entries'],
                  'errors':cargo['errors'],'upstream_entries':len(parsed['package']),
                  'upstream_git_only':[{"name":x['name'],"source":x['source']} for x in parsed['package']
                                       if x.get('source','').startswith('git+')]},
    }


def verify(report):
    expected = json.loads(report.read_text(encoding='utf-8'))
    if index() != expected:
        raise ValueError('Cached audit records or storage totals differ from the report')
    groups = (expected['native'], expected['python']['selected'], expected['npm']['entries'],
              expected['cargo']['entries'])
    verified = set()
    for entries in groups:
        for item in entries:
            name = item.get('file')
            if name is None:
                continue
            if name in verified or Path(name).name != name:
                raise ValueError(f'Invalid or duplicate archive filename: {name}')
            archive = ORIGINALS / name
            digest = item.get('digest') or item['sha256']
            with archive.open('rb') as stream:
                actual = hashlib.file_digest(stream, item.get('algorithm', 'sha256')).hexdigest()
            if archive.stat().st_size != item['bytes'] or actual != digest:
                raise ValueError(f'Archive size or digest mismatch: {name}')
            verified.add(name)
    if verified != {p.name for p in ORIGINALS.iterdir() if p.is_file()}:
        raise ValueError('Original cache contents do not match the report')

    wheels = {item['name']: item for item in expected['python']['selected']}
    lock_counts = {}
    for variant, data in expected['python']['variants'].items():
        entries = set(data['graph'])
        if 'psycopg[binary]' in entries:
            entries.remove('psycopg')
        rows = set()
        for entry in entries:
            package = wheels[entry.split('[')[0]]
            rows.add(f"{entry}=={package['version']} --hash=sha256:{package['sha256']}")
        lines = (METADATA / f'i1-core-{variant}.txt').read_text(encoding='utf-8').splitlines()
        if len(lines) != len(rows) or set(lines) != rows:
            raise ValueError(f'Python hash lock differs from the audited graph: {variant}')
        lock_counts[variant] = len(lines)
    return {'verified_archives': len(verified), 'metadata_records': len(expected['records']),
            'python_hash_locks': lock_counts, 'storage': expected['storage']}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', type=Path, metavar='REPORT')
    options = parser.parse_args()
    result = verify(options.verify) if options.verify else index()
    print(json.dumps(result, indent=2, ensure_ascii=False))
