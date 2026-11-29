"""Recheck fixed desktop inputs without running Cargo or third-party scripts."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tomllib

from audit_i1_native import archive_path
from audit_i1_python import METADATA, ROOT, sha
from i1_bootstrap_rust import LINK, PREFIX, SDK, SDK_VERSION, available
from i1_cargo_dossier import RUSTSEC, security
from i1_cargo_s01 import PKG, original_files, verify_expansion
from i1_license_paths import is_notice_path
from i1_pe_static import summarize_pe
from i1_prepare_cargo_target import ARCHIVES, PROJECT, SOURCES, usage
from i1_preflight_cargo import pin

LOCK = '3906b11adfcd513ddc3662c8a7738c857a7a5e979e2767c5374abfe22bde4cd2'
PLIST_REVISION = '71c7ce212d8d8ef2060dd3665eb984e82b977648'
PLIST_LICENSE = 'Copyright (c) 2015 Edward Barnard'
REPORTS = ROOT / 'reports/I1'
MAX_EXPANSION = 512 * 1024**2


def exact_archive(archive, root, destination):
    seen = set()
    expected, notices, native = {}, {}, {}
    total = 0
    with tarfile.open(archive, 'r:gz') as reader:
        for member in reader:
            archive_path(member.name, seen)
            parts = PurePosixPath(member.name).parts
            if parts[0] != root or not (member.isfile() or member.isdir()):
                raise ValueError(f'Unexpected member {member.name}')
            if member.isdir():
                continue
            total += member.size
            if total > MAX_EXPANSION:
                raise ValueError(f'Oversized archive {archive.name}')
            relative = '/'.join(parts[1:])
            with reader.extractfile(member) as stream:
                expected[relative] = hashlib.file_digest(stream, 'sha256').hexdigest()
            if is_notice_path(relative):
                notices[relative] = expected[relative]
            if Path(relative).suffix.casefold() in {'.exe', '.dll', '.lib', '.a', '.obj', '.pdb', '.o', '.so', '.dylib'}:
                native[relative] = expected[relative]
    actual = {}
    for file in destination.rglob('*'):
        if file.is_symlink() or file.is_junction():
            raise ValueError(f'Unexpected link in cached expansion: {file}')
        if file.is_file() and file != destination / '.cargo-ok':
            actual[file.relative_to(destination).as_posix()] = sha(file)
    if actual != expected:
        raise ValueError(f'Cached source differs: {root}, paths={sorted(actual.keys() ^ expected.keys())[:8]}')
    return notices, native, len(expected), total


def plist_proof(archive, notices):
    with tarfile.open(archive, 'r:gz') as reader:
        raw = reader.extractfile('plist-1.3.1/LICENCE').read()
        vcs = json.load(reader.extractfile('plist-1.3.1/.cargo_vcs_info.json'))
        manifest = tomllib.load(reader.extractfile('plist-1.3.1/Cargo.toml'))['package']
    digest = hashlib.sha256(raw).hexdigest()
    if (manifest['name'], manifest['version'], manifest['license']) != ('plist', '1.3.1', 'MIT'):
        raise ValueError('plist manifest identity differs')
    if (vcs['git']['sha1'] != PLIST_REVISION or raw.decode('utf-8').splitlines()[0] != PLIST_LICENSE
            or notices.get('LICENCE') != digest or b'Permission is hereby granted' not in raw
            or b'THE SOFTWARE IS PROVIDED "AS IS"' not in raw):
        raise ValueError('plist embedded attribution, MIT text or VCS origin differs')
    return raw, dict(version='1.3.1', commit=PLIST_REVISION, copyright=PLIST_LICENSE,
                     member='plist-1.3.1/LICENCE', sha256=digest, archive_sha256=sha(archive),
                     source='https://docs.rs/crate/plist/1.3.1/source/LICENCE')


def pe(path):
    with path.open('rb') as stream:
        return {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size,
                **summarize_pe(stream, path.stat().st_size)}


def supplemental():
    files = {
        'alloc-stdlib@0.3.0': ('b3-license-alloc-stdlib-0.3.0.txt',
                              'c0c56f26d9c051cac4d200c34c84e7ae9aaa853e01a982a1df08b09931e518ae'),
        'selectors@0.38.0': ('b3-license-selectors-mozilla.html',
                            '79fefbb5ce750421056e8639e83b055fa97deb02407617d4c0f9d50cfa0cfd32'),
    }
    for key, (name, digest) in files.items():
        if sha(METADATA / name) != digest:
            raise ValueError(f'Previously audited license changed: {key}')
    return {key: {'file': name, 'sha256': digest} for key, (name, digest) in files.items()}


def main():
    if not (METADATA / f'b3-rustsec-{RUSTSEC}.tar.gz').is_file():
        raise ValueError('The exact previously reviewed RustSec cache is required')
    lock = PROJECT / 'Cargo.lock'
    if sha(lock) != LOCK:
        raise ValueError('Approved Cargo lock differs')
    locked = {(item['name'], item['version']): item for item in
              tomllib.loads(lock.read_text(encoding='utf-8'))['package'] if item.get('source')}
    full = json.loads((METADATA / 'b3-cargo-win-x64-metadata.json').read_text(encoding='utf-8'))
    default = json.loads((METADATA / 'b3-cargo-win-x64-default-metadata.json').read_text(encoding='utf-8'))
    resolved = {node['id']: node for node in full['resolve']['nodes']}
    baseline = {node['id']: node for node in default['resolve']['nodes']}
    if resolved.keys() != baseline.keys() or len(resolved) != 234 or len(locked) != 417:
        raise ValueError('Approved target closure differs')
    packages = []
    versions = {}
    raw_plist = None
    supplements = supplemental()
    for pkg in full['packages']:
        if pkg['id'] == full['resolve']['root']:
            continue
        key = pkg['name'], pkg['version']
        index = pin(locked[key])
        archive = ARCHIVES / index['file']
        if sha(archive) != index['checksum']:
            raise ValueError(f'Archive integrity mismatch: {archive}')
        label = f'{key[0]}-{key[1]}'
        dest = SOURCES / ARCHIVES.name / label
        if label == PKG:
            files = original_files()
            verify_expansion(dest, files)
            notices = {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items() if is_notice_path(name)}
            native, count, expanded = {}, len(files), sum(map(len, files.values()))
        else:
            notices, native, count, expanded = exact_archive(archive, label, dest)
        if key == ('plist', '1.3.1'):
            raw_plist, proof = plist_proof(archive, notices)
        versions.setdefault(key[0], []).append(key[1])
        node = resolved[pkg['id']]
        entries = []
        for target in pkg['targets']:
            if not {'custom-build', 'proc-macro'}.intersection(target['kind']):
                continue
            source = Path(target['src_path'])
            entries.append({'kind': target['kind'][0], 'path': source.relative_to(dest).as_posix(),
                            'sha256': sha(source)})
        packages.append({'id': pkg['id'], 'sha256': index['checksum'], 'archive_bytes': archive.stat().st_size,
                         'expanded_files': count, 'expanded_bytes': expanded, 'license': pkg['license'],
                         'notices': notices, 'native_files': native, 'entries': entries,
                         'default_features': baseline[pkg['id']]['features'], 'custom_features': node['features'],
                         'resolved_dependencies': node['deps']})
    if raw_plist is None:
        raise ValueError('Expected plist proof is absent')
    expected_counts = {'custom-build': 32, 'proc-macro': 19}
    counts = {kind: sum(entry['kind'] == kind for row in packages for entry in row['entries'])
              for kind in expected_counts}
    if counts != expected_counts:
        raise ValueError('Fixed executable scope differs')
    compiler = [PREFIX / 'bin' / tool for tool in ('cargo.exe', 'rustc.exe')]
    compiler += [LINK.with_name(tool) for tool in ('cl.exe', 'link.exe', 'lib.exe')]
    compiler += [SDK / 'bin' / SDK_VERSION / 'x64' / tool for tool in ('rc.exe', 'mt.exe')]
    supplements['plist@1.3.1'] = proof
    result = {'cargo_lock': LOCK, 'target': 'x86_64-pc-windows-msvc', 'registry_rows': len(locked),
              'counts': counts, 'packages': packages, 'license_supplements': supplements,
              'tool_fingerprints': [pe(path) for path in compiler], 'pinned_advisories': security(versions),
              'cache_bytes': usage(), 'disk_free_bytes': shutil.disk_usage(ROOT).free,
              'available_physical_bytes': available(),
              'note': 'Static integrity proof only; does not decide transitive execution or authorize compilation.'}
    license_dir = REPORTS / 'licenses'
    license_dir.mkdir(exist_ok=True)
    license_file = license_dir / 'plist-1.3.1-LICENCE.txt'
    if license_file.exists() and license_file.read_bytes() != raw_plist:
        raise ValueError('Previously saved original license differs')
    license_file.write_bytes(raw_plist)
    with (REPORTS / 'B3-desktop-inputs.json').open('w', encoding='utf-8', newline='\n') as out:
        json.dump(result, out, indent=2, ensure_ascii=False)
        out.write('\n')
    print(json.dumps({key: result[key] for key in ('counts', 'registry_rows', 'cache_bytes',
                                                  'disk_free_bytes', 'available_physical_bytes')}))


if __name__ == '__main__':
    main()
