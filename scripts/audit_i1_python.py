"""Resolve proposed I1 Windows wheels from PyPI and audit archives without installing."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import stat
import sys
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
import zipfile
from email.parser import BytesParser
from email.policy import default

from pip._vendor.packaging.markers import default_environment
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.tags import compatible_tags, cpython_tags
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename
from i1_pe_static import summarize_pe

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.cache/i1/DEP-I1-001'
METADATA = CACHE / 'metadata'
ORIGINALS = CACHE / 'originals'
PYTHON = '3.14.0'
ENV = dict(default_environment(), python_version='3.14', python_full_version=PYTHON,
           sys_platform='win32', os_name='nt', platform_system='Windows', platform_machine='AMD64')
TAGS = {tag: i for i, tag in enumerate([
    *cpython_tags((3, 14), abis=['cp314'], platforms=['win_amd64']),
    *compatible_tags((3, 14), interpreter='cp314', platforms=['win_amd64']),
])}
DIRECT = {
    'fastapi': '0.128.8', 'pydantic': '2.12.5', 'uvicorn': '0.41.0', 'alembic': '1.18.4',
    'sqlalchemy': '2.0.47', 'psycopg': '3.3.4',
}
DEPS = {
    'starlette': '0.52.1', 'typing-extensions': '4.15.0', 'typing-inspection': '0.4.2',
    'annotated-doc': '0.0.4', 'annotated-types': '0.7.0', 'pydantic-core': '2.41.5',
    'anyio': '4.12.1', 'idna': '3.11', 'click': '8.3.1', 'h11': '0.16.0', 'colorama': '0.4.6',
    'mako': '1.3.10', 'markupsafe': '3.0.3', 'greenlet': '3.3.1',
    'tzdata': '2025.3', 'psycopg-binary': '3.3.4',
}
RAW_LIMIT = 1024**3
META_LIMIT = 50 * 1024**2


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_official(url, host):
    parsed = urlsplit(url.full_url if hasattr(url, 'full_url') else url)
    if parsed.scheme != 'https' or parsed.netloc != host:
        raise ValueError(f'Unexpected origin for {url}')
    return build_opener(NoRedirect()).open(url, timeout=25)


def total(directory):
    return sum(p.stat().st_size for p in directory.rglob('*') if p.is_file())


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def query(name, version):
    url = f'https://pypi.org/pypi/{name}/{version}/json'
    with open_official(url, 'pypi.org') as stream:
        raw = stream.read(1500001)
    if len(raw) > 1500000:
        raise ValueError(f'Metadata limit: {name}')
    data = json.loads(raw)
    info = data['info']
    if info['version'] != version or canonicalize_name(info['name']) != name:
        raise ValueError(f'Wrong PyPI project: {name}')
    options = []
    for file in data['urls']:
        if file['packagetype'] != 'bdist_wheel' or file['yanked']:
            continue
        if not SpecifierSet(file['requires_python'] or info['requires_python'] or '').contains(PYTHON):
            continue
        _, _, _, wheel_tags = parse_wheel_filename(file['filename'])
        choices = set(TAGS) & wheel_tags
        if choices:
            options.append((min(TAGS[t] for t in choices), file))
    if not options:
        raise ValueError(f'No Windows cp314 compatible wheel: {name}')
    wheel = min(options, key=lambda x: x[0])[1]
    if wheel['upload_time_iso_8601'][:10] > '2026-11-28':
        raise ValueError(f'Release after the audit date: {name}')
    return {
        'name': name, 'version': version, 'license': info.get('license_expression') or info.get('license'),
        'requires_python': wheel['requires_python'] or info['requires_python'],
        'requires_dist': info['requires_dist'] or [], 'provides_extra': info.get('provides_extra'),
        'metadata_url': url,
        'file': wheel['filename'], 'url': wheel['url'], 'bytes': wheel['size'],
        'sha256': wheel['digests']['sha256'], 'uploaded': wheel['upload_time_iso_8601'],
    }


def active_graph(candidates, roots, versions=None):
    if versions is None:
        versions = DIRECT | DEPS
    stack = list(roots)
    graph = {}
    while stack:
        requirement = stack.pop()
        name = canonicalize_name(requirement.name)
        if name not in candidates:
            raise ValueError(f'Missing official compatible candidate: {requirement}')
        if requirement.url or not requirement.specifier.contains(versions[name]):
            raise ValueError(f'Unresolved candidate requirement: {requirement}')
        extras = ('', *sorted(requirement.extras))
        for extra in extras:
            key = (name, extra)
            if key in graph:
                continue
            deps = [Requirement(v) for v in candidates[name]['requires_dist']]
            deps = [v for v in deps if not v.marker or v.marker.evaluate(dict(ENV, extra=extra))]
            graph[key] = [str(v) for v in deps]
            stack.extend(deps)
    return {f'{n}[{e}]' if e else n: deps for (n, e), deps in sorted(graph.items())}


def write_new(path, data):
    raw = json.dumps(data, indent=2, ensure_ascii=False).encode('utf-8')
    if total(CACHE) - total(ORIGINALS) + len(raw) > META_LIMIT:
        raise ValueError('Static materials exceed 50 MiB')
    with path.open('xb') as stream:
        stream.write(raw)


def resolve():
    candidates = {}
    errors = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {n: pool.submit(query, n, v) for n, v in (DIRECT | DEPS).items()}
        for name, job in jobs.items():
            try:
                candidates[name] = job.result()
            except (OSError, ValueError) as e:
                errors[name] = str(e)
    direct = [Requirement(f'{n}=={v}') for n, v in DIRECT.items()]
    variants = {}
    for variant, requirements in {
        'pure': direct,
        'binary': [*direct, Requirement('psycopg[binary]==3.3.4')],
    }.items():
        try:
            variants[variant] = {'status': 'metadata-closed', 'graph': active_graph(candidates, requirements)}
        except ValueError as e:
            variants[variant] = {'status': 'blocked', 'reason': str(e)}
    locked = set().union(*(v['graph'] for v in variants.values() if 'graph' in v))
    selected = {n: candidates[n] for n in sorted({key.split('[')[0] for key in locked})}
    result = {'cp': PYTHON, 'platform': 'win_amd64', 'variants': variants, 'selected': selected,
              'remaining_metadata': {k:v for k,v in candidates.items() if k not in selected}, 'metadata_errors': errors}
    METADATA.mkdir(parents=True, exist_ok=True)
    write_new(METADATA / 'pypi-lock.json', result)
    print(json.dumps({'variants': {k:v['status'] for k,v in variants.items()}, 'selected': len(selected),
                      'bytes': sum(x['bytes'] for x in selected.values()), 'errors': errors}, indent=2))


def download_record(entry):
    target = ORIGINALS / entry['file']
    if target.name != entry['file']:
        raise ValueError('Unexpected archive filename')
    if target.exists():
        if target.stat().st_size != entry['bytes'] or sha(target) != entry['sha256']:
            raise ValueError(f'Existing archive is not the pinned artifact: {target}')
        return target
    if type(entry['bytes']) is not int or entry['bytes'] <= 0 or total(ORIGINALS) + entry['bytes'] > RAW_LIMIT:
        raise ValueError('Raw archive budget exceeded')
    path = target.with_suffix(target.suffix + '.partial')
    count = 0
    digest = hashlib.sha256()
    with open_official(entry['url'], 'files.pythonhosted.org') as response, path.open('xb') as stream:
        while chunk := response.read(128 * 1024):
            count += len(chunk)
            if count > entry['bytes']:
                raise ValueError('Response exceeds verified upstream file size')
            stream.write(chunk)
            digest.update(chunk)
    if count != entry['bytes'] or digest.hexdigest() != entry['sha256']:
        raise ValueError('Official size or SHA256 mismatch')
    path.rename(target)
    return target


def inspect_wheel(path, entry):
    from pathlib import PurePosixPath
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        names = set()
        expanded = 0
        for member in members:
            name = member.filename
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith('/') or '\\' in name or ':' in name or '..' in parts
                    or stat.S_ISLNK(member.external_attr >> 16) or name.rstrip('/').casefold() in names):
                raise ValueError(f'Unsafe or colliding archive member {name}')
            names.add(name.rstrip('/').casefold())
            expanded += member.file_size
        if expanded > 512*1024**2:
            raise ValueError('Wheel expands beyond static audit bound')
        metadata, = [x for x in members if x.filename.endswith('.dist-info/METADATA')]
        wheel, = [x for x in members if x.filename.endswith('.dist-info/WHEEL')]
        if max(metadata.file_size, wheel.file_size) > 512*1024:
            raise ValueError('Unexpected wheel metadata volume')
        mail = BytesParser(policy=default).parsebytes(archive.read(metadata))
        wheel_tags = BytesParser(policy=default).parsebytes(archive.read(wheel)).get_all('Tag') or []
        names_in_metadata = {str(Requirement(v)) for v in mail.get_all('Requires-Dist') or []}
        names_in_registry = {str(Requirement(v)) for v in entry['requires_dist']}
        if (canonicalize_name(mail['Name']) != entry['name'] or mail['Version'] != entry['version']
                or names_in_metadata != names_in_registry):
            raise ValueError('Wheel manifest differs from official project metadata')
        natives = []
        notices = {}
        for member in members:
            name = member.filename
            if name.lower().endswith(('.dll', '.pyd', '.exe')):
                with archive.open(member) as native:
                    natives.append({'name': name, **summarize_pe(native, member.file_size)})
            leaf = PurePosixPath(name).name.lower()
            if not member.is_dir() and leaf.startswith(('license', 'notice', 'copying', 'copyright')) and member.file_size <= 2**20:
                with archive.open(member) as text:
                    notices[name] = hashlib.file_digest(text, 'sha256').hexdigest()
    return {'file': path.name, 'actual_bytes': path.stat().st_size, 'actual_sha256': sha(path),
            'expanded_bytes': expanded, 'wheel_tags': wheel_tags, 'natives': natives,
            'license_expression': mail.get('License-Expression') or mail.get('License'), 'notice_sha256': notices,
            'signature': 'No separately verified wheel signature in this audit; official registry SHA256 matched'}


def fetch():
    lock = json.loads((METADATA / 'pypi-lock.json').read_text(encoding='utf-8'))
    if not lock['selected']:
        raise ValueError('No closed candidate graph')
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    batch = lock['selected'].values()
    if sum(x['bytes'] for x in batch if not (ORIGINALS/x['file']).exists()) + total(ORIGINALS) > RAW_LIMIT:
        raise ValueError('Predicted raw download exceeds 1 GiB')
    items = []
    errors = {}
    for pin in batch:
        try:
            items.append(inspect_wheel(download_record(pin), pin))
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            errors[pin['name']] = str(e)
    outcome = METADATA / 'pypi-audit-pe.json'
    write_new(outcome, {'archives': items, 'errors': errors})
    print(json.dumps({'archives': len(items), 'errors': errors, 'raw_bytes': total(ORIGINALS)}, indent=2))
    return int(bool(errors))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('resolve', 'fetch'))
    action = parser.parse_args().action
    sys.exit(fetch() if action == 'fetch' else (resolve() or 0))
