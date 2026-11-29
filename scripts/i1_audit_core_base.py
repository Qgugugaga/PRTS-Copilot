"""Re-derive the B2 wheel selection and run a separate stdlib SQLite baseline."""
import argparse
import json
import sqlite3
import subprocess
import sys
import time

from audit_i1_python import (DEPS, DIRECT, METADATA, ORIGINALS, PYTHON, Requirement, ROOT, SpecifierSet, TAGS,
                             active_graph, inspect_wheel, parse_wheel_filename, sha)
from i1_bootstrap_rust import GIB, available

WORK = ROOT / '.cache/i1/b2-probe'


def audit():
    original = json.loads((METADATA / 'pypi-lock.json').read_text(encoding='utf-8'))
    supply = json.loads((ROOT / 'reports/I1/DEP-I1-001-A-evidence.json').read_text(encoding='utf-8'))
    pinned = {item['name']: item for item in supply['python']['selected']}
    candidates = original['selected']
    roots = [Requirement(f'{key}=={version}') for key, version in DIRECT.items() if key != 'psycopg']
    graph = active_graph(candidates, roots)
    if {'psycopg', 'psycopg-binary', 'tzdata'} & graph.keys() or any('[' in name for name in graph):
        raise ValueError('Unexpected B2 dependency or extra')
    entries = []
    for name in graph:
        package = candidates[name]
        record = pinned[name]
        wheel = ORIGINALS / package['file']
        _, _, _, file_tags = parse_wheel_filename(wheel.name)
        if (record['sha256'] != sha(wheel) or record['version'] != package['version']
                or record['bytes'] != wheel.stat().st_size or not (file_tags & TAGS.keys())
                or not SpecifierSet(package['requires_python'] or '').contains(PYTHON)):
            raise ValueError(f'Wheel outside the reviewed B2 set: {name}')
        actual = inspect_wheel(wheel, package)
        if not actual['notice_sha256'] or any(item['machine'] != '0x8664' for item in actual['natives']):
            raise ValueError(f'Missing wheel notice or wrong native architecture: {name}')
        entries.append({'name': name, 'version': record['version'], **actual})
    advisories = json.loads((METADATA / 'b2-pypi-advisories.json').read_text(encoding='utf-8'))
    affected = [row for row in advisories if row.get('vulns') or row.get('error')]
    if {row['name'] for row in advisories} != graph.keys():
        raise ValueError('PyPI advisory search does not cover the selected graph')
    lines = [f"{row['name']}=={row['version']} --hash=sha256:{row['actual_sha256']}" for row in entries]
    report = {'status': 'blocked' if affected else 'static-review-complete', 'graph': graph, 'entries': entries,
              'raw_bytes': sum(item['actual_bytes'] for item in entries),
              'expanded_bytes': sum(item['expanded_bytes'] for item in entries), 'advisories': affected}
    with (WORK / 'candidate-hash-lock.txt').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    with (WORK / 'wheel-review.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({'rows': len(entries), 'status': report['status'], 'affected': [r['name'] for r in affected],
                      'raw_bytes': report['raw_bytes'], 'expanded_bytes': report['expanded_bytes']}))


def sqlite_baseline(directory):
    if available() < 3 * GIB // 2:
        raise RuntimeError('Below threshold for a new SQLite test')
    directory.mkdir(exist_ok=False)
    live, backup, restored = (directory / name for name in ('live.db', 'backup.db', 'restored.db'))
    started = time.perf_counter()
    rows = [(n, f'test-{n:05}', n % 5) for n in range(1, 1001)]
    with sqlite3.connect(live) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE app_metadata (id INTEGER PRIMARY KEY, instance_id TEXT NOT NULL, version INTEGER NOT NULL)')
        db.execute("INSERT INTO app_metadata VALUES (1, 'i1-b2-synthetic', 1)")
        db.execute('CREATE TABLE dataset_snapshot (id INTEGER PRIMARY KEY, label TEXT UNIQUE NOT NULL, generation INTEGER NOT NULL)')
        db.execute('CREATE INDEX ix_generation ON dataset_snapshot(generation)')
        db.commit()
        db.executemany('INSERT INTO dataset_snapshot VALUES (?, ?, ?)', rows)
        db.execute('UPDATE dataset_snapshot SET generation=6 WHERE id=1')
        db.execute('DELETE FROM dataset_snapshot WHERE id=2')
        db.commit()
        assert db.execute('SELECT generation FROM dataset_snapshot WHERE id=1').fetchone() == (6,)
        assert db.execute('SELECT COUNT(*) FROM dataset_snapshot WHERE generation=2').fetchone() == (199,)
        db.execute('UPDATE dataset_snapshot SET generation=8 WHERE id=1')
        db.execute('DELETE FROM dataset_snapshot WHERE id=3')
        db.rollback()
        assert db.execute('SELECT generation FROM dataset_snapshot WHERE id=1').fetchone() == (6,)
        assert db.execute('SELECT COUNT(*) FROM dataset_snapshot WHERE id=3').fetchone() == (1,)
        with sqlite3.connect(backup) as other:
            db.backup(other)
    child = subprocess.run([sys.executable, '-I', '-B', '-c',
                            'import sqlite3, sys; db = sqlite3.connect(sys.argv[1]); '
                            'print(db.execute("SELECT COUNT(*) FROM dataset_snapshot").fetchone()[0])', str(live)],
                           check=True, capture_output=True, text=True, timeout=10)
    assert child.stdout.strip() == '999'
    with sqlite3.connect(backup) as source, sqlite3.connect(restored) as target:
        source.backup(target)
        assert target.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert not target.execute('PRAGMA foreign_key_check').fetchall()
        assert target.execute('SELECT * FROM app_metadata').fetchall() == [(1, 'i1-b2-synthetic', 1)]
        with sqlite3.connect(live) as origin:
            query = 'SELECT id, label, generation FROM dataset_snapshot ORDER BY id'
            assert target.execute(query).fetchall() == origin.execute(query).fetchall()
    report = {'sqlite': sqlite3.sqlite_version, 'python': sys.version.split()[0], 'initial_rows': len(rows),
              'restart_rows': int(child.stdout), 'restart_exit': child.returncode, 'restored_rows': 999,
              'checks': ['crud', 'index query', 'commit', 'rollback', 'cross-process persistence', 'backup', 'restore'],
              'database_bytes': {item.name: item.stat().st_size for item in (live, backup, restored)},
              'elapsed_ms': round(1000 * (time.perf_counter() - started), 1), 'available_after_bytes': available()}
    (directory / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


def review_fix_candidate():
    original = json.loads((METADATA / 'pypi-lock.json').read_text(encoding='utf-8'))
    updates = json.loads((METADATA / 'b2-fix-candidate-metadata.json').read_text(encoding='utf-8'))
    fixed = {'fastapi': '0.140.0', 'starlette': '1.3.1', 'anyio': '4.14.2', 'idna': '3.15', 'mako': '1.3.12'}
    selected = {row['name']: row for row in updates if fixed.get(row['name']) == row['version']}
    if selected.keys() != fixed.keys():
        raise ValueError('Missing official metadata for the proposed remediation')
    packages = original['selected']
    for name, row in selected.items():
        if row.get('vulnerabilities') or not SpecifierSet(row['requires_python']).contains(PYTHON):
            raise ValueError(f'Proposed version lacks clean metadata: {name}')
        packages[name] = row
    versions = DIRECT | DEPS | fixed
    roots = [Requirement(f'{name}=={versions[name]}') for name in DIRECT if name != 'psycopg']
    graph = active_graph(packages, roots, versions)
    print(json.dumps({'status': 'metadata only; proposed versions require approval',
                      'count': len(graph), 'versions': {name: versions[name] for name in graph},
                      'graph': graph}, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('step', choices=('audit', 'sqlite', 'review-fix-candidate'))
    args = p.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if args.step == 'audit':
        audit()
    elif args.step == 'sqlite':
        sqlite_baseline(WORK / 'sqlite')
    else:
        review_fix_candidate()
