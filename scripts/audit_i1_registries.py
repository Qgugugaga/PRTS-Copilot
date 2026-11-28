"""Static npm subset / crates.io evidence, using pinned official metadata only."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import PurePosixPath
import re
import tarfile
import tomllib
from urllib.parse import quote
from urllib.request import Request

from audit_i1_native import archive_path
from audit_i1_python import METADATA, ORIGINALS, RAW_LIMIT, open_official, total, write_new
from i1_pe_static import summarize_pe

NPM = 'registry.npmjs.org'
INDEX = 'index.crates.io'
CRATES = 'static.crates.io'
NPM_PINS = {
    '@tauri-apps/api': '2.12.5', '@tauri-apps/cli': '2.12.6',
    '@tauri-apps/cli-win32-x64-msvc': '2.12.6', 'react': '19.2.6', 'react-dom': '19.2.6',
    'scheduler': '0.27.0', 'typescript': '6.0.3', '@types/react': '19.2.14',
    '@types/react-dom': '19.2.3', 'csstype': '3.2.3',
    'vite': '8.0.12', '@vitejs/plugin-react': '6.0.1',
}
CRATE_PINS = {
    'tauri': '2.12.7', 'tauri-build': '2.7.6', 'tauri-runtime': '2.12.4',
    'tauri-runtime-wry': '2.12.5', 'tauri-utils': '2.10.4', 'wry': '0.57.0',
    'webview2-com': '0.39.1', 'webview2-com-sys': '0.39.1', 'windows-sys': '0.61.2',
    'cc': '1.2.51', 'tao': '0.37.0', 'embed-resource': '3.0.9',
}
SCRIPT_NAMES = {'preinstall','install','postinstall','prepare'}


def bounded(url, origin, maximum):
    with open_official(url, origin) as reply:
        data = reply.read(maximum+1)
    if len(data) > maximum:
        raise ValueError('Official metadata exceeded the static retrieval bound')
    return data


def get_npm(name, version):
    url = f'https://{NPM}/{quote(name, safe="@")}/{version}'
    result = json.loads(bounded(url, NPM, 1024**2))
    if (result['name'], result['version']) != (name, version):
        raise ValueError('Wrong npm platform metadata')
    dist = result['dist']
    integrity = dist['integrity']
    if not integrity.startswith('sha512-'):
        raise ValueError('No expected SHA512 integrity')
    return {'name':name, 'version':version, 'url':dist['tarball'], 'origin':NPM, 'algorithm':'sha512',
            'digest':base64.b64decode(integrity[7:], validate=True).hex(), 'integrity':integrity,
            'metadata_url':url, 'registry_signatures':dist.get('signatures', []), 'license':result.get('license'),
            'engine':result.get('engines'), 'dependencies':result.get('dependencies', {}),
            'optional_dependencies':result.get('optionalDependencies', {}), 'peers':result.get('peerDependencies', {}),
            'os':result.get('os'), 'cpu':result.get('cpu'),
            'lifecycle':{k:v for k,v in result.get('scripts', {}).items() if k in SCRIPT_NAMES}}


def get_crate(name, version):
    prefix = str(len(name)) if len(name) < 3 else f'3/{name[0]}' if len(name) == 3 else f'{name[:2]}/{name[2:4]}'
    url = f'https://{INDEX}/{prefix}/{name}'
    for line in bounded(url, INDEX, 10*1024**2).splitlines():
        row = json.loads(line)
        if row['vers'] != version:
            continue
        if row['name'] != name or row['yanked']:
            raise ValueError('Incorrect or yanked crate')
        return {'name':name, 'version':version, 'url':f'https://{CRATES}/crates/{name}/{name}-{version}.crate',
                'origin':CRATES, 'algorithm':'sha256', 'digest':row['cksum'], 'metadata_url':url,
                'rust_version':row.get('rust_version'), 'dependencies':row['deps'], 'links':row.get('links')}
    raise ValueError('Pinned crate missing in official index')


def fetch(pin):
    url = pin['url']
    name = url.rsplit('/', 1)[1]
    if not re.fullmatch(r'[a-zA-Z0-9_.+-]+\.(?:tgz|crate)', name):
        raise ValueError('Invalid official archive filename')
    with open_official(Request(url, method='HEAD', headers={'Accept-Encoding':'identity'}), pin['origin']) as reply:
        raw_size = reply.headers.get('Content-Length')
    if (not raw_size or not raw_size.isdecimal()) and pin['origin'] == NPM:
        with open_official(Request(url, headers={'Range':'bytes=0-0','Accept-Encoding':'identity'}), NPM) as reply:
            result = re.fullmatch(r'bytes 0-0/(\d+)', reply.headers.get('Content-Range',''))
            if reply.status == 206 and result:
                raw_size = result[1]
    if not raw_size or not raw_size.isdecimal() or int(raw_size) <= 0:
        raise ValueError('Unknown original package size')
    count = int(raw_size)
    target = ORIGINALS/name
    if not target.exists():
        if total(ORIGINALS) + count > RAW_LIMIT:
            raise ValueError('Original archive capacity exceeded')
        temp = target.with_suffix(target.suffix+'.partial')
        copied = 0
        digest = hashlib.new(pin['algorithm'])
        with open_official(url, pin['origin']) as reply, temp.open('xb') as out:
            while chunk := reply.read(128*1024):
                copied += len(chunk)
                if copied > count:
                    raise ValueError('Received more than verified package length')
                digest.update(chunk)
                out.write(chunk)
        if copied != count or digest.hexdigest() != pin['digest']:
            raise ValueError('Upstream integrity or file length mismatch')
        temp.rename(target)
    with target.open('rb') as stream:
        actual = hashlib.file_digest(stream, pin['algorithm']).hexdigest()
    if actual != pin['digest'] or target.stat().st_size != count:
        raise ValueError('On-disk artifact failed official integrity')
    return target


def inspect(path, kind):
    with tarfile.open(path, 'r:gz') as archive:
        names, notices, scripts, natives = set(), {}, [], []
        size = 0
        manifest = None
        for row in archive:
            name = row.name
            archive_path(name, names)
            if not row.isfile() and not row.isdir():
                raise ValueError(f'Unexpected tar entry type {name}')
            size += row.size
            if size > 512*1024**2:
                raise ValueError('Expanded archive exceeds static bound')
            leaf = PurePosixPath(name).name
            if leaf == 'build.rs':
                scripts.append(name)
            if row.isfile() and len(PurePosixPath(name).parts) == 2 and leaf == ('package.json' if kind=='npm' else 'Cargo.toml'):
                with archive.extractfile(row) as item:
                    raw = item.read(1024**2+1)
                if len(raw) > 1024**2:
                    raise ValueError('Unexpected large package manifest')
                manifest = json.loads(raw) if kind=='npm' else tomllib.loads(raw.decode())
            if row.isfile() and leaf.lower().startswith(('license','notice','copying','copyright')) and row.size <= 1024**2:
                with archive.extractfile(row) as stream:
                    notices[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
            if row.isfile() and leaf.endswith(('.node','.dll')) and row.size <= 32*1024**2:
                with archive.extractfile(row) as stream:
                    natives.append({'name':name, **summarize_pe(io.BytesIO(stream.read()), row.size)})
    if manifest is None:
        raise ValueError('Expected package manifest absent from archive')
    package = manifest if kind=='npm' else manifest['package']
    return {'entries':len(names), 'expanded_bytes':size, 'notices':notices, 'build_rs':scripts,
            'license':package.get('license'), 'proc_macro':manifest.get('lib', {}).get('proc-macro',False) if kind=='cargo' else False,
            'lifecycle':{k:v for k,v in manifest.get('scripts',{}).items() if k in SCRIPT_NAMES},
            'native_headers':natives}


def run(kind):
    entries, errors = [], {}
    for name, version in (NPM_PINS if kind=='npm' else CRATE_PINS).items():
        pin = None
        try:
            pin = (get_npm if kind=='npm' else get_crate)(name, version)
            if name in ('vite', '@vitejs/plugin-react'):
                entries.append({**pin, 'status':'metadata-only; Vite security decision pending'})
                continue
            path = fetch(pin)
            print(f'verified {path.name}', flush=True)
            item = {**pin, 'file':path.name, 'bytes':path.stat().st_size,
                    'inspection':inspect(path, kind), 'status':'official digest matched'}
            entries.append(item)
        except (OSError, ValueError, tarfile.TarError) as error:
            errors[name] = str(error)
            if pin:
                entries.append({**pin, 'status':'archive blocked', 'why':str(error)})
    ordinary = METADATA/f'{kind}-registry-audit.json'
    output = METADATA/f'{kind}-registry-verified.json' if ordinary.exists() else ordinary
    write_new(output, {'entries':entries, 'errors':errors})
    print(json.dumps({'success':len(entries), 'errors':errors},indent=2), flush=True)
    return int(bool(errors))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('kind',choices=('npm','cargo'))
    raise SystemExit(run(parser.parse_args().kind))
