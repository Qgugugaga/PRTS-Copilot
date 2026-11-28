"""Validate the project Cargo lock and bound archive sizes before any Cargo fetch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import tomllib
from urllib.request import Request

from audit_i1_python import METADATA, ORIGINALS, RAW_LIMIT, open_official, sha, total
from i1_resolve_cargo_official_cache import INDEX_BUDGET, SPARSE, index_path
from i1_resolve_cargo import PROJECT

DOWNLOAD = 'static.crates.io'
SOURCE = 'registry+https://github.com/rust-lang/crates.io-index'


def pin(entry):
    name, version = entry['name'], entry['version']
    if entry.get('source') != SOURCE or not re.fullmatch(r'[0-9a-f]{64}', entry.get('checksum', '')):
        raise ValueError(f'Nonofficial or incomplete Cargo package: {name}')
    cache = SPARSE / '.cache' / index_path(name)
    for row in cache.read_bytes().split(b'\0'):
        if row.startswith(b'{'):
            record = json.loads(row)
            if record['vers'] == version:
                if record['name'] != name or record['cksum'] != entry['checksum'] or record['yanked']:
                    raise ValueError(f'Cargo index checksum, identity, or yanked status differs: {name}@{version}')
                return {'name': name, 'version': version, 'checksum': entry['checksum'], 'links': record.get('links'),
                        'rust_version': record.get('rust_version'), 'file': f'{name}-{version}.crate'}
    raise ValueError(f'Pinned Cargo package not in original index response: {name}@{version}')


def size(entry):
    uri = f"https://{DOWNLOAD}/crates/{entry['name']}/{entry['file']}"
    try:
        with open_official(Request(uri, method='HEAD', headers={'Accept-Encoding': 'identity'}), DOWNLOAD) as reply:
            length, status = reply.headers.get('Content-Length'), reply.status
        if status != 200 or not length or not length.isdecimal() or int(length) <= 0:
            with open_official(Request(uri, headers={'Range':'bytes=0-0', 'Accept-Encoding': 'identity'}), DOWNLOAD) as reply:
                bounds = re.fullmatch(r'bytes 0-0/(\d+)', reply.headers.get('Content-Range') or '')
                if reply.status != 206 or not bounds:
                    raise ValueError('Official server did not provide archive length')
                length = bounds[1]
        original = ORIGINALS / entry['file']
        present = original.is_file()
        if present and (original.stat().st_size != int(length) or sha(original) != entry['checksum']):
            raise ValueError(f'Existing archive does not match exact Cargo lock: {original.name}')
        return {**entry, 'url': uri, 'bytes': int(length), 'cached_and_verified': present}
    except (OSError, ValueError) as exc:
        return {**entry, 'url': uri, 'error': str(exc)}


def local(entry):
    original = ORIGINALS / entry['file']
    result = {**entry, 'cached_and_verified': original.is_file()}
    if original.is_file():
        if sha(original) != entry['checksum']:
            raise ValueError(f'Existing archive does not match the pinned Cargo checksum: {original.name}')
        result['bytes'] = original.stat().st_size
    return result


def main(local_only):
    lock = PROJECT / 'Cargo.lock'
    rows = tomllib.loads(lock.read_text(encoding='utf-8'))['package']
    workspace = [row for row in rows if row.get('source') is None]
    if len(workspace) != 1 or workspace[0]['name'] != 'prts-copilot-desktop':
        raise ValueError('Unexpected project lock layout')
    entries = [pin(row) for row in rows if row.get('source') is not None]
    if local_only:
        available_archives = list(map(local, entries))
        result = {'lock_sha256': sha(lock), 'registry_rows': len(entries), 'mode': 'cached official index and local archive hash only',
                  'verified_local_archives': sum(row['cached_and_verified'] for row in available_archives),
                  'network_length_scan': 'Not Run', 'entries': available_archives}
        print(json.dumps(result, indent=2))
        return
    with ThreadPoolExecutor(max_workers=12) as pool:
        checked = list(pool.map(size, entries))
    errors = [row for row in checked if 'error' in row]
    additional = sum(row['bytes'] for row in checked if 'bytes' in row and not row['cached_and_verified'])
    current = total(ORIGINALS)
    summary = {'lock_sha256': sha(lock), 'registry_rows': len(checked), 'length_errors': len(errors),
               'existing_raw_bytes': current, 'all_platform_additional_known_bytes': additional,
               'raw_budget_bytes': RAW_LIMIT, 'all_platform_sizes_fit': not errors and current + additional <= RAW_LIMIT}
    item = {**summary, 'entries': checked}
    payload = json.dumps(item, indent=2).encode('utf-8')
    if total(METADATA) + len(payload) > INDEX_BUDGET:
        raise RuntimeError('Preflight output does not fit the approved metadata budget')
    with (METADATA / 'b3-cargo-lock-preflight.json').open('xb') as handle:
        handle.write(payload)
    print(json.dumps(summary, indent=2))
    for row in errors[:12]:
        print(f"{row['name']}@{row['version']}: {row['error']}")
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--local-only', action='store_true')
    main(cli.parse_args().local_only)
