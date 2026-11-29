"""Admit official crates requested by Cargo's locked, offline Windows target metadata."""
import hashlib
import json
import os
import re
import subprocess
import time
import argparse

from audit_i1_python import CACHE, METADATA, ORIGINALS, RAW_LIMIT, open_official, sha, total
from audit_i1_registries import inspect
from i1_bootstrap_rust import GIB, LIMIT, PREFIX, PROBE, TARGET, available, child_environment
from i1_preflight_cargo import DOWNLOAD
from i1_resolve_cargo import CARGO_HOME, INDEX_BUDGET, PROJECT
from i1_resolve_cargo_official_cache import SPARSE

PREFLIGHT = METADATA / 'b3-cargo-lock-preflight.json'
ARCHIVES = CARGO_HOME / 'registry/cache' / SPARSE.name
SOURCES = CARGO_HOME / 'registry/src'
QUARANTINE = CACHE / 'quarantine'
MISSING = re.compile(r"failed to download `([\w-]+) v([^`]+)`", re.ASCII)


def original(row):
    destination = ORIGINALS / row['file']
    if (QUARANTINE / row['file']).exists():
        raise ValueError(f'Archive is quarantined and needs owner review: {row["file"]}')
    if destination.exists():
        if destination.stat().st_size != row['bytes'] or sha(destination) != row['checksum']:
            raise ValueError(f'Cached archive does not match the lock: {row["file"]}')
        return destination
    if raw_bytes() + 2 * row['bytes'] > RAW_LIMIT:
        raise ValueError('Aggregate raw byte limit would be exceeded')
    temporary = destination.with_suffix('.crate.b3-partial')
    length = 0
    digest = hashlib.sha256()
    with open_official(row['url'], DOWNLOAD) as source, temporary.open('xb') as out:
        while block := source.read(256 * 1024):
            if available() < GIB or length + len(block) > row['bytes']:
                raise ValueError('Resource stop or official length exceeded')
            digest.update(block)
            length += len(block)
            out.write(block)
    if length != row['bytes'] or digest.hexdigest() != row['checksum']:
        raise ValueError(f'Official integrity mismatch: {row["file"]}')
    temporary.rename(destination)
    return destination


def npm_cache_bytes():
    return sum(total(path) for path in CACHE.glob('b3-npm-offline-cache*') if path.is_dir())


def raw_bytes():
    return total(ORIGINALS) + total(ARCHIVES) + npm_cache_bytes() + total(QUARANTINE)


def usage():
    return {'originals_bytes': total(ORIGINALS), 'linked_archive_bytes': total(ARCHIVES),
            'npm_offline_cache_bytes': npm_cache_bytes(),
            'quarantined_archive_bytes': total(QUARANTINE),
            'temporary_source_bytes': total(SOURCES), 'bootstrap_bytes': total(PREFIX) + total(PROBE),
            'static_metadata_bytes': total(METADATA) - total(SOURCES) - total(ARCHIVES)}


def main(use_s01=False):
    expected = json.loads(PREFLIGHT.read_text(encoding='utf-8'))
    if (sha(PROJECT / 'Cargo.lock') != expected['lock_sha256'] or not expected['all_platform_sizes_fit']
            or available() < 3 * GIB // 2):
        raise ValueError('Lock, known official lengths or available memory cannot admit the target check')
    approved = {(row['name'], row['version']): row for row in expected['entries']}
    special = None
    if use_s01:
        from i1_cargo_s01 import ARCHIVE, EVIDENCE, EXPECTED, PKG, original_files, verify_expansion
        admission = json.loads((EVIDENCE / 'admission.json').read_text(encoding='utf-8'))
        if admission['original_sha256'] != EXPECTED or approved[('static_vcruntime', '3.0.0')]['checksum'] != EXPECTED:
            raise ValueError('S01 evidence or lock mismatch')
        contents = original_files()
        verify_expansion(EVIDENCE / 'expanded', contents)
        special = ARCHIVE.name
    for row in approved.values():
        if row['file'] != special and (QUARANTINE / row['file']).exists():
            raise RuntimeError(f'Lock requires a quarantined archive: {row["file"]}')
    for directory in (PROJECT, *PROJECT.parents, CARGO_HOME):
        conf = directory if directory == CARGO_HOME else directory / '.cargo'
        if any((conf / name).exists() for name in ('config', 'config.toml')):
            raise RuntimeError(f'Unreviewed Cargo configuration: {conf}')
    ARCHIVES.mkdir(parents=True, exist_ok=True)
    if special:
        link = ARCHIVES / special
        if not link.exists():
            if raw_bytes() + 7359 > RAW_LIMIT:
                raise RuntimeError('S01 cache link exceeds raw budget')
            os.link(ARCHIVE, link)
        if sha(link) != EXPECTED:
            raise ValueError('S01 cache mismatch')
    env = child_environment()
    env.update(CARGO_HOME=str(CARGO_HOME), CARGO_REGISTRIES_CRATES_IO_PROTOCOL='sparse', CARGO_NET_OFFLINE='true')
    command = [str(PREFIX / 'bin/cargo.exe'), 'metadata', '--locked', '--offline', '--format-version', '1',
               '--filter-platform', TARGET, '--features', 'custom-protocol']
    deadline = time.monotonic() + 360
    with (METADATA / 'b3-cargo-target-archive-checks.jsonl').open('a', encoding='utf-8') as log:
        while time.monotonic() < deadline and available() >= GIB:
            current = usage()
            if (current['temporary_source_bytes'] + current['bootstrap_bytes'] > LIMIT
                    or current['static_metadata_bytes'] > INDEX_BUDGET - 8 * 1024**2):
                raise RuntimeError(f'Audit space guard: {current}')
            runner = subprocess.run(command, cwd=PROJECT, env=env, capture_output=True, timeout=30)
            if special:
                extracted = SOURCES / SPARSE.name / PKG
                if extracted.is_dir():
                    verify_expansion(extracted, contents)
            if not runner.returncode:
                rows = json.loads(runner.stdout)
                for item in rows['packages']:
                    if item.get('source') is None and item['name'] == 'prts-copilot-desktop':
                        continue
                    if (item['name'], item['version']) not in approved:
                        raise ValueError(f'Cargo returned an unaudited package: {item["name"]}')
                if usage()['static_metadata_bytes'] + len(runner.stdout) > INDEX_BUDGET:
                    raise RuntimeError('Cargo metadata output exceeds the approved static budget')
                with (METADATA / 'b3-cargo-win-x64-metadata.json').open('xb') as out:
                    out.write(runner.stdout)
                log.write(json.dumps({'exit': 0, 'resolved_packages': len(rows['packages']), 'usage': usage()}) + '\n')
                print(json.dumps({'resolved_packages': len(rows['packages']), 'usage': usage()}), flush=True)
                return
            diagnostic = runner.stderr.decode('utf-8', errors='replace')
            missing = MISSING.search(diagnostic)
            if not missing or missing.groups() not in approved:
                log.write(json.dumps({'exit': runner.returncode, 'stderr': diagnostic}) + '\n')
                raise RuntimeError(diagnostic)
            pin = approved[missing.groups()]
            path = original(pin)
            detail = inspect(path, 'cargo')
            if current['bootstrap_bytes'] + current['temporary_source_bytes'] + detail['expanded_bytes'] > LIMIT:
                raise RuntimeError(f'Package exceeds B1 temporary expansion ceiling: {pin["file"]}')
            if raw_bytes() + pin['bytes'] > RAW_LIMIT:
                raise RuntimeError(f'Cargo archive link exceeds conservative raw budget: {pin["file"]}')
            os.link(path, ARCHIVES / pin['file'])
            log.write(json.dumps({'name': pin['name'], 'version': pin['version'], 'bytes': pin['bytes'],
                                  'checksum': pin['checksum'], 'inspection': detail}) + '\n')
            log.flush()
            print(f'Verified Windows target crate: {pin["file"]}', flush=True)
        reason = 'memory below 1 GiB' if available() < GIB else '360-second command window elapsed'
        log.write(json.dumps({'exit': 1, 'stop_reason': reason, 'usage': usage()}) + '\n')
    raise RuntimeError(reason)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--s01', action='store_true')
    main(cli.parse_args().s01)
