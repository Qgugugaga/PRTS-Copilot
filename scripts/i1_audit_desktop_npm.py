"""Check the Windows npm target lock and verify its packages without installation."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import shutil
from urllib.parse import urlencode

from audit_i1_python import METADATA, ROOT, sha, total
from audit_i1_registries import NPM, bounded, fetch, get_npm, inspect

NPM_STAGE = METADATA / 'npm-vite-8.3.7-compact'
PROJECT = ROOT / 'apps/desktop'
META_LIMIT = 128 * 1024**2


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def compatible(mask, value):
    return not mask or (f'!{value}' not in mask and (value in mask or all(x.startswith('!') for x in mask)))


def write(path, item):
    encoded = json.dumps(item, indent=2).encode('utf-8')
    if total(METADATA) + len(encoded) > META_LIMIT:
        raise ValueError('Static metadata budget would be exceeded')
    with path.open('xb') as stream:
        stream.write(encoded)


def review_advisories(targets):
    packages = ','.join(f'{p["name"]}@{p["version"]}' for p in targets)
    query = urlencode({'ecosystem': 'npm', 'affects': packages, 'per_page': '100'})
    url = f'https://api.github.com/advisories?{query}'
    data = json.loads(bounded(url, 'api.github.com', 4 * 1024**2))
    if len(data) == 100:
        raise ValueError('Advisory list requires pagination')
    advisory_rows = []
    for item in data:
        identifier = item['ghsa_id']
        if not identifier.startswith('GHSA-') or any(c not in 'GHSA-0123456789abcdefghijklmnopqrstuvwxyz' for c in identifier):
            raise ValueError('Unexpected ID in advisory response')
        detail = json.loads(bounded(f'https://api.github.com/advisories/{identifier}', 'api.github.com', 512 * 1024))
        if detail['ghsa_id'] != identifier:
            raise ValueError('Advisory response mismatch')
        advisory_rows.append({'id': identifier, 'url': detail['html_url'], 'severity': detail['severity'],
                              'withdrawn_at': detail['withdrawn_at'], 'packages': item['vulnerabilities']})
    return advisory_rows


def main(review):
    source_lock = NPM_STAGE / 'package-lock.json'
    lock = read(source_lock)
    root_manifest = read(PROJECT / 'package.json')
    if lock['lockfileVersion'] != 3 or any(lock['packages'][''][key] != root_manifest[key]
                                           for key in ('name', 'version', 'engines', 'dependencies', 'devDependencies')):
        raise ValueError('Resolved lock differs from the desktop manifest')
    resolve_entries = read(NPM_STAGE / 'inventory.json')['entries']
    targets = [p for p in resolve_entries if compatible(p['os'], 'win32') and compatible(p['cpu'], 'x64')]
    if review:
        advisories = read(review)
        if advisories['lock_sha256'] != sha(source_lock):
            raise ValueError('Reviewed advisories do not apply to this lock')
    else:
        try:
            advisories = {'status': 'checked', 'entries': review_advisories(targets)}
        except (OSError, ValueError) as error:
            advisories = {'status': 'blocked', 'error': str(error)}
        write(METADATA / 'b3-npm-advisories-detail.json', advisories)
    if advisories['status'] != 'checked' or any(not row['withdrawn_at'] for row in advisories['entries']):
        raise ValueError('Locked npm packages need advisory review before archive acquisition')
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [(row, pool.submit(get_npm, row['name'], row['version'])) for row in targets]
        records, errors = [], []
        for row, job in jobs:
            try:
                pin = job.result()
                if pin['url'] != row['resolved'] or pin['integrity'] != row['integrity']:
                    raise ValueError('Official package version and lock differ')
                if not pin['registry_signatures']:
                    raise ValueError('Registry signature missing')
                path = fetch(pin)
                details = inspect(path, 'npm')
                records.append({**pin, 'file': path.name, 'bytes': path.stat().st_size,
                                'inspection': details, 'declared_in_lock_at': row['location']})
            except (OSError, ValueError) as error:
                errors.append({'package': row['name'], 'version': row['version'], 'message': str(error)})
    write(METADATA / 'b3-npm-win-x64-audit.json', {'entries': records, 'errors': errors,
                                                 'target_count': len(targets), 'all_lock_entries': len(resolve_entries)})
    with (PROJECT / 'package-lock.json').open('xb') as handle, source_lock.open('rb') as source:
        shutil.copyfileobj(source, handle)
    print(f'Win32 x64 archives: {len(records)}/{len(targets)}; archive errors: {len(errors)}; advisory status: {advisories["status"]}')
    for error in errors:
        print(error)
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--reviewed-advisories', type=Path)
    main(cli.parse_args().reviewed_advisories)
