"""Export the actual Windows Cargo closure, pinned licenses and RustSec screening."""
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile
import tomllib

from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.version import Version

from audit_i1_python import METADATA, ROOT, open_official, sha
from i1_cargo_s01 import ARCHIVE, EVIDENCE as S01, EXPECTED, PKG, original_files, verify_expansion
from i1_prepare_cargo_target import ARCHIVES, SOURCES, usage
from i1_resolve_cargo import INDEX_BUDGET, PROJECT
from i1_resolve_cargo_official_cache import SPARSE

RUSTSEC = '3eebb903ba6c43f60c57dc0e15fa61eef06231d1'
LICENSES = {
    'alloc-stdlib@0.3.0': ('dropbox/rust-alloc-no-stdlib', '0a81fd6928ea3b33c8cd484aa4575d50ffb98012', ('alloc-stdlib/LICENSE', 'LICENSE')),
    'plist@1.3.1': ('ebarnard/rust-plist', '71c7ce212d8d8ef2060dd3665eb984e82b977648', ('LICENSE', 'LICENSE.md')),
    'selectors@0.38.0': ('servo/stylo', '572ecba2d1600e7c3d490586692a209faf703baa', ('selectors/LICENSE', 'LICENSE')),
}


def source_bytes(url, host, maximum):
    with open_official(url, host) as response:
        data = response.read(maximum + 1)
    if not data or len(data) > maximum:
        raise ValueError(f'Empty or oversized approved record: {url}')
    return data


def extra_licenses():
    licenses = {}
    host = 'raw.githubusercontent.com'
    for package, (repo, commit, paths) in LICENSES.items():
        for path in paths:
            url = f'https://{host}/{repo}/{commit}/{path}'
            dest = METADATA / f'b3-license-{package.replace("@", "-")}.txt'
            pin = dest.with_suffix('.url')
            if dest.is_file() and pin.is_file():
                licenses[package] = {'source': pin.read_text(encoding='utf-8'), 'sha256': sha(dest),
                                     'bytes': dest.stat().st_size, 'file': dest.name}
                break
            try:
                raw = source_bytes(url, host, 64 * 1024)
            except OSError as error:
                licenses[package] = {'error': str(error), 'source': url}
                continue
            if dest.exists():
                if dest.read_bytes() != raw:
                    raise ValueError(f'Existing license text differs: {package}')
            else:
                with dest.open('xb') as out:
                    out.write(raw)
            pin.write_text(url, encoding='utf-8')
            licenses[package] = {'source': url, 'sha256': sha(dest), 'bytes': dest.stat().st_size, 'file': dest.name}
            break
        if package == 'selectors@0.38.0' and 'error' in licenses[package]:
            source = SOURCES / SPARSE.name / 'selectors-0.38.0/lib.rs'
            if b'Mozilla Public' not in source.read_bytes()[:512] or b'https://mozilla.org/MPL/2.0/' not in source.read_bytes()[:512]:
                raise ValueError('Missing exact MPL source header')
            url = 'https://www.mozilla.org/en-US/MPL/2.0/'
            body = source_bytes(url, 'www.mozilla.org', 256 * 1024)
            dest = METADATA / 'b3-license-selectors-mozilla.html'
            with dest.open('xb') as out:
                out.write(body)
            licenses[package].update({'source_header_sha256': sha(source), 'official_license_url': url,
                                      'official_license_sha256': sha(dest), 'official_license_file': dest.name})
    return licenses


def safe_range(rule):
    parts = []
    for raw in rule.replace(' ', '').split(','):
        match = re.fullmatch(r'\^(\d+)\.(\d+)\.(\d+)', raw)
        if match:
            major, minor, patch = map(int, match.groups())
            upper = f'{major+1}.0.0' if major else f'0.{minor+1}.0' if minor else f'0.0.{patch+1}'
            parts.extend((f'>={major}.{minor}.{patch}', f'<{upper}'))
        elif raw.startswith('=') and not raw.startswith('=='):
            parts.append('=' + raw)
        else:
            parts.append(raw.replace('>=v', '>='))
    return SpecifierSet(','.join(parts))


def security(versions):
    host = 'codeload.github.com'
    url = f'https://{host}/RustSec/advisory-db/tar.gz/{RUSTSEC}'
    file = METADATA / f'b3-rustsec-{RUSTSEC}.tar.gz'
    if not file.exists():
        packed = source_bytes(url, host, 4 * 1024**2)
        if usage()['static_metadata_bytes'] + len(packed) > INDEX_BUDGET - 2 * 1024**2:
            raise ValueError('RustSec data would exceed the static budget')
        with file.open('xb') as out:
            out.write(packed)
    packed = file.read_bytes()
    results, unsupported, seen = [], [], 0
    with tarfile.open(fileobj=io.BytesIO(packed), mode='r:gz') as reader:
        for member in reader:
            if not member.isfile() or '/crates/' not in member.name or not member.name.endswith('.md'):
                continue
            if member.size > 256 * 1024:
                raise ValueError('Oversized RustSec advisory')
            lines = reader.extractfile(member).read().decode('utf-8').splitlines()
            if not lines or lines[0] != '```toml':
                continue
            end = lines.index('```', 1)
            data = tomllib.loads('\n'.join(lines[1:end]))
            advisory = data['advisory']
            title = next((line.lstrip('# ') for line in lines[end+1:] if line.startswith('# ')), advisory['id'])
            seen += 1
            if advisory.get('withdrawn') or advisory['package'] not in versions:
                continue
            safe = data.get('versions', {}).get('patched', []) + data.get('versions', {}).get('unaffected', [])
            for ver in versions[advisory['package']]:
                try:
                    acceptable = any(Version(ver) in safe_range(rule) for rule in safe)
                except ValueError as error:
                    unsupported.append({'id': advisory['id'], 'version': ver, 'error': str(error)})
                    continue
                if not acceptable:
                    results.append({'id': advisory['id'], 'name': advisory['package'], 'version': ver,
                                    'type': advisory.get('informational', 'vulnerability'), 'title': title,
                                    'patched': safe, 'affected': data.get('affected', {})})
    if seen < 100:
        raise ValueError('RustSec archive did not contain the expected TOML advisory data')
    return {'commit': RUSTSEC, 'url': url, 'sha256': hashlib.sha256(packed).hexdigest(), 'advisories_checked': seen,
            'matches': results, 'unsupported_ranges': unsupported}


def main():
    project_lock = PROJECT / 'Cargo.lock'
    project = tomllib.loads(project_lock.read_text(encoding='utf-8'))['package']
    metadata = json.loads((METADATA / 'b3-cargo-win-x64-metadata.json').read_text(encoding='utf-8'))
    archived = {(row['name'], row['version']): row for line in
                (METADATA / 'b3-cargo-target-archive-checks.jsonl').read_text(encoding='utf-8').splitlines()
                if 'name' in (row := json.loads(line))}
    locked = {(row['name'], row['version']): row for row in project if 'source' in row}
    verified = {}
    versions = defaultdict(list)
    kinds = defaultdict(set)
    for node in metadata['resolve']['nodes']:
        for edge in node['deps']:
            kinds[edge['pkg']].update(x['kind'] or 'normal' for x in edge['dep_kinds'])
    for package in metadata['packages']:
        if package['id'] == metadata['resolve']['root']:
            continue
        name, version = package['name'], package['version']
        key = (name, version)
        checksum = locked[key]['checksum']
        archive = ARCHIVES / f'{name}-{version}.crate'
        if sha(archive) != checksum:
            raise ValueError(f'Cargo cache mismatch for {archive.name}')
        if archive.name == ARCHIVE.name:
            verify_expansion(SOURCES / SPARSE.name / PKG, original_files())
            audit = {'exception': S01.name, 'official_sha256': EXPECTED}
        else:
            audit = archived[key]['inspection']
        targets = []
        patterns = {'process': r'\b(Command::new|process::Command)\b', 'native': r'cc::Build|rustc-link|pkg_config|cmake::',
                    'files': r'std::fs|fs::|OUT_DIR', 'network': r'\b(reqwest|TcpStream|TcpListener|ureq)\b'}
        for target in package['targets']:
            if not {'proc-macro', 'custom-build'} & set(target['kind']):
                continue
            source = Path(target['src_path'])
            code = source.read_text(encoding='utf-8')
            targets.append({'name': target['name'], 'kind': target['kind'], 'source_sha256': sha(source),
                            'path': source.relative_to(Path(package['manifest_path']).parent).as_posix(),
                            'static_signals': sorted(key for key, pattern in patterns.items() if re.search(pattern, code)),
                            'lines': len(code.splitlines())})
        versions[name].append(version)
        verified[key] = {'name': name, 'version': version, 'checksum': checksum, 'bytes': archive.stat().st_size,
                         'license': package['license'], 'links': package['links'], 'msrv': package['rust_version'],
                         'kinds': sorted(kinds[package['id']]), 'execution_entrypoints': targets, 'archive_review': audit}
    shelves = extra_licenses()
    try:
        alert = security(versions)
    except (OSError, ValueError) as error:
        alert = {'status': 'Blocked', 'error': str(error)}
    evidence = {'lock_sha256': sha(project_lock), 'windows_target': list(verified.values()),
                'other_lock_rows': [locked[key] for key in locked.keys() - verified.keys()],
                'supplemental_licenses': shelves, 'rustsec': alert, 'usage': usage()}
    name = 'B3-final-cargo-dossier-v2.json' if '--recheck' in sys.argv else 'B3-final-cargo-dossier.json'
    out = ROOT / 'reports/I1' / name
    with out.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(evidence, handle, indent=2, ensure_ascii=False, default=str)
    print(json.dumps({'target_packages': len(verified), 'outside_target': len(locked) - len(verified),
                      'proc_or_build_crates': sum(bool(row['execution_entrypoints']) for row in verified.values()),
                      'licenses': shelves, 'rustsec': alert}, indent=2, default=str))


if __name__ == '__main__':
    main()
