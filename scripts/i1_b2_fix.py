"""Audit the owner-approved B2 repair and produce its offline hash lock."""
from concurrent.futures import ThreadPoolExecutor
import json

from audit_i1_python import (DIRECT, METADATA, PYTHON, ROOT, Requirement, active_graph,
                             download_record, inspect_wheel, open_official, query)
from i1_prepare_cargo_target import RAW_LIMIT, raw_bytes, usage
from i1_bootstrap_rust import GIB, available

OUT = ROOT / 'reports/I1'
FIX = {'fastapi', 'starlette', 'anyio', 'idna', 'mako'}


def review(name, version):
    result = query(name, version)
    with open_official(result['metadata_url'], 'pypi.org') as reply:
        payload = json.loads(reply.read(2 * 1024**2))
    result['advisories'] = [record['id'] for record in payload['vulnerabilities'] if not record.get('withdrawn')]
    return result


def main():
    if available() < 3 * GIB // 2:
        raise RuntimeError('Memory gate for B2 audit')
    proposal = json.loads((OUT / 'B2-fix-candidate.json').read_text(encoding='utf-8'))
    versions = proposal['versions']
    old = json.loads((METADATA / 'pypi-lock.json').read_text(encoding='utf-8'))['selected']
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda item: review(*item), versions.items()))
    candidates = {row['name']: row for row in rows}
    pending = {row['name']: row['advisories'] for row in rows if row['advisories']}
    if pending:
        raise ValueError(f'Active PyPI advisories in approved versions: {pending}')
    roots = [Requirement(f'{name}=={versions[name]}') for name in DIRECT if name != 'psycopg']
    graph = active_graph(candidates, roots, versions)
    if graph != proposal['graph'] or len(graph) != 19:
        raise ValueError(f'Official metadata changed the approved candidate graph: {graph}')
    checked = []
    for row in rows:
        name = row['name']
        if name not in FIX and any(row[key] != old[name][key] for key in ('file', 'sha256', 'bytes', 'version')):
            raise ValueError(f'A previously audited artifact changed: {name}')
        if raw_bytes() + row['bytes'] > RAW_LIMIT or available() < GIB:
            raise RuntimeError('Safety limit reached before admitting wheel')
        detail = inspect_wheel(download_record(row), row)
        if not detail['notice_sha256'] or any(r['machine'] != '0x8664' for r in detail['natives']):
            raise ValueError(f'Wheel has missing notices or invalid architecture: {name}')
        checked.append({**row, 'inspection': detail})
    expanded = sum(r['inspection']['expanded_bytes'] for r in checked)
    if 3 * expanded + 60 * 1024**2 >= 256 * 1024**2:
        raise ValueError('Conservative wheel expansion and temporary footprint exceeds B2 budget')
    with (OUT / 'B2-execution-lock.txt').open('x', encoding='utf-8', newline='\n') as stream:
        for name, row in sorted(candidates.items()):
            stream.write(f'{name}=={row["version"]} --hash=sha256:{row["sha256"]}\n')
    data = {'python': PYTHON, 'platform': 'win_amd64', 'graph': graph, 'archives': checked,
            'expanded_bytes': expanded, 'deployment_conservative_bytes': 3 * expanded + 60 * 1024**2,
            'storage': usage()}
    with (OUT / 'B2-fix-wheel-evidence.json').open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, indent=2)
    print(f'Security preflight and 19 actual wheels verified; expanded bytes {expanded}')


if __name__ == '__main__':
    main()
