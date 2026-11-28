"""Admit official Rust and PostgreSQL archives, then enumerate them in place."""
import argparse
import hashlib
import json
from pathlib import PurePosixPath
import re
import shutil
import stat
import tarfile
import tomllib
from urllib.request import Request
import zipfile

from audit_i1_python import CACHE, METADATA, ORIGINALS, RAW_LIMIT, open_official, sha, total, write_new
from i1_pe_static import summarize_pe

RUST = 'static.rust-lang.org'
EDB = 'get.enterprisedb.com'
FINGERPRINT = '108F66205EAEB0AAA8DD5E1C85AB96E6FA1BE5FE'
TARGET = 'x86_64-pc-windows-msvc'
PG = 'postgresql-17.12-2-windows-x64-binaries.zip'


def pins():
    path = METADATA / 'channel-rust-1.95.0.toml'
    expected = (METADATA / f'{path.name}.sha256').read_text().split()[0]
    signature = (METADATA / 'rust-signature.log').read_text(encoding='utf-8')
    if sha(path) != expected or f'[GNUPG:] VALIDSIG {FINGERPRINT} ' not in signature:
        raise ValueError('Rust manifest hash or pinned signature was not verified')
    manifest = tomllib.loads(path.read_text(encoding='utf-8'))
    for name in ('rustc', 'cargo', 'rust-std'):
        package = manifest['pkg'][name]
        asset = package['target'][TARGET]
        url = asset['xz_url']
        filename = url.rsplit('/', 1)[1]
        if filename != f'{name}-1.95.0-{TARGET}.tar.xz' or not asset['available']:
            raise ValueError('Rust archive does not match the approved target')
        yield {'component': name, 'version': package['version'], 'file': filename,
               'sha256': asset['xz_hash'], 'url': url, 'origin': RUST}
    checksum = (METADATA / f'{PG}.sha256').read_text().split()
    if len(checksum) != 2 or checksum[1].lstrip('*') != PG or not re.fullmatch('[0-9a-f]{64}', checksum[0]):
        raise ValueError('EDB official SHA256 descriptor did not match the approved filename')
    yield {'component': 'postgresql', 'version': '17.12-2', 'file': PG,
           'sha256': checksum[0], 'url': f'https://{EDB}/postgresql/{PG}', 'origin': EDB}


def archive_path(name, names):
    parts = PurePosixPath(name).parts
    folded = name.rstrip('/').casefold()
    if (not parts or name.startswith('/') or '\\' in name or ':' in name or '..' in parts
            or folded in names):
        raise ValueError(f'Unsafe or colliding archive member: {name}')
    names.add(folded)


def download(records):
    for entry in records:
        request = Request(entry['url'], method='HEAD', headers={'Accept-Encoding': 'identity'})
        with open_official(request, entry['origin']) as reply:
            length = reply.headers.get('Content-Length')
        if not length or not length.isdecimal() or int(length) <= 0:
            raise ValueError(f'Unknown archive size: {entry["file"]}')
        entry['bytes'] = int(length)
    missing = [x for x in records if not (ORIGINALS / x['file']).exists()]
    if total(ORIGINALS) + sum(x['bytes'] for x in missing) > RAW_LIMIT:
        raise ValueError('Known bytes exceed approved raw archive capacity')
    if shutil.disk_usage(CACHE).free < sum(x['bytes'] for x in missing):
        raise ValueError('Insufficient destination volume capacity')
    for entry in records:
        archive = ORIGINALS / entry['file']
        if not archive.exists():
            partial = archive.with_suffix(archive.suffix + '.partial')
            size = 0
            running = hashlib.sha256()
            with open_official(entry['url'], entry['origin']) as reply, partial.open('xb') as output:
                while block := reply.read(256 * 1024):
                    size += len(block)
                    if size > entry['bytes']:
                        raise ValueError('Response exceeded official expected length')
                    running.update(block)
                    output.write(block)
            if size != entry['bytes'] or running.hexdigest() != entry['sha256']:
                raise ValueError('Response SHA256 or size differs from the upstream record')
            partial.rename(archive)
        if archive.stat().st_size != entry['bytes'] or sha(archive) != entry['sha256']:
            raise ValueError(f'Invalid existing artifact: {archive}')
        print(f'verified {entry["file"]} {entry["bytes"]} B', flush=True)


def selected_notice(name):
    return PurePosixPath(name).name.lower().startswith(('license', 'notice', 'copying', 'copyright'))


def evidence_for_zip(path):
    with zipfile.ZipFile(path) as archive:
        names, notices, binaries, expanded = set(), {}, [], 0
        for member in archive.infolist():
            n = member.filename
            archive_path(n, names)
            if stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError(f'ZIP symlink: {n}')
            expanded += member.file_size
            leaf = PurePosixPath(n).name.lower()
            if n.lower().endswith(('.exe', '.dll')) and (leaf in {
                    'postgres.exe', 'pg_ctl.exe', 'psql.exe', 'pg_dump.exe', 'pg_restore.exe', 'initdb.exe', 'libpq.dll'}
                    or re.search(r'icu|libcrypto|libssl|vcruntime|msvcp', leaf)):
                with archive.open(member) as handle:
                    binaries.append({'path': n, **summarize_pe(handle, member.file_size)})
            if selected_notice(n) and not member.is_dir() and member.file_size <= 1024**2:
                with archive.open(member) as handle:
                    notices[n] = hashlib.file_digest(handle, 'sha256').hexdigest()
        return {'entries': len(names), 'expanded_bytes': expanded, 'native_selected': binaries, 'notices': notices}


def evidence_for_tar(path):
    with tarfile.open(path, 'r|xz') as archive:
        names, notices, markers, expanded, links = set(), {}, [], 0, []
        for member in archive:
            n = member.name
            archive_path(n, names)
            if not member.isfile() and not member.isdir():
                if not (member.issym() or member.islnk()) or not member.linkname or '..' in PurePosixPath(member.linkname).parts or member.linkname.startswith('/'):
                    raise ValueError(f'Unsafe archive member type: {n}')
                links.append({'path': n, 'target': member.linkname})
            expanded += member.size
            leaf = PurePosixPath(n).name
            if member.isfile() and (leaf in ('components', 'rust-installer-version') or selected_notice(n)) and member.size <= 1024**2:
                with archive.extractfile(member) as stream:
                    notices[n] = hashlib.file_digest(stream, 'sha256').hexdigest()
            if leaf in ('cargo.exe', 'rustc.exe') or n.endswith(f'/rustlib/{TARGET}/lib'):
                markers.append(n)
        return {'entries': len(names), 'expanded_bytes': expanded, 'component_markers': markers,
                'links': links, 'notices': notices}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('plan', 'fetch', 'inspect'))
    args = parser.parse_args()
    records = list(pins())
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    if args.action == 'plan':
        print(json.dumps(records, indent=2))
    elif args.action == 'fetch':
        download(records)
        write_new(METADATA / 'native-lock.json', records)
    else:
        result = []
        for entry in records:
            archive = ORIGINALS / entry['file']
            if sha(archive) != entry['sha256']:
                raise ValueError('Archive SHA256 does not match')
            details = evidence_for_zip(archive) if archive.suffix == '.zip' else evidence_for_tar(archive)
            result.append({**entry, **details, 'bytes': archive.stat().st_size})
        write_new(METADATA / 'native-audit.json', result)
        print(json.dumps([{'file': x['file'], 'expanded': x['expanded_bytes'], 'notices': len(x['notices'])}
                          for x in result], indent=2))
