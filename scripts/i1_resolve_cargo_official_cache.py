"""Fill missing Cargo sparse-cache records from the same official HTTPS index."""
import argparse
import json
import re
import subprocess
import time

from audit_i1_python import METADATA, open_official, total
from i1_bootstrap_rust import PREFIX, GIB, available, child_environment
from i1_resolve_cargo import CARGO_HOME, INDEX_BUDGET, PROJECT

INDEX = 'index.crates.io'
SPARSE = CARGO_HOME / 'registry/index/index.crates.io-1949cf8c6b5b557f'
HEADER = b'\x03\x02\x00\x00\x00'
MISSING = re.compile(r"no matching package named [`']([\w-]+)[`'] found", re.ASCII)
EMPTY_CANDIDATES = re.compile(r'\]>([\w-]+) 0 candidates', re.ASCII)


def index_path(name):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', name):
        raise ValueError('Invalid crate index name')
    name = name.lower()
    length = len(name)
    prefix = str(length) if length < 3 else f'3/{name[0]}' if length == 3 else f'{name[:2]}/{name[2:4]}'
    return f'{prefix}/{name}'


def fill(name):
    relative = index_path(name)
    path = SPARSE / '.cache' / relative
    if path.exists():
        raise ValueError(f'Existing cache cannot be replaced automatically: {name}')
    limit = min(10 * 1024**2, INDEX_BUDGET - 4 * 1024**2 - total(METADATA))
    if limit < 1:
        raise ValueError('Metadata limit reached')
    with open_official(f'https://{INDEX}/{relative}', INDEX) as response:
        etag = response.headers.get('ETag')
        raw = response.read(limit + 1)
    if not etag or len(raw) > limit or '\0' in etag:
        raise ValueError('Official index response exceeds the admitted size or has no ETag')
    body = bytearray(HEADER + f'etag: {etag}'.encode() + b'\0')
    count = 0
    for line in raw.splitlines():
        item = json.loads(line)
        version = item['vers'].encode('ascii')
        if item['name'].lower() != name.lower() or b'\0' in version or b'\0' in line:
            raise ValueError('Inconsistent official sparse index row')
        body.extend(version + b'\0' + line + b'\0')
        count += 1
    if not count or len(body) > limit:
        raise ValueError('Encoded cache record exceeds the admitted size')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as handle:
        handle.write(body)
    return {'name': name, 'cache_bytes': len(body), 'versions': count, 'etag': etag}


def main(seeds, pin):
    known = SPARSE / '.cache/ta/ur/tauri'
    config = json.loads((SPARSE / 'config.json').read_text())
    if not known.read_bytes().startswith(HEADER) or config.get('dl') != 'https://static.crates.io/crates':
        raise ValueError('Unexpected Cargo sparse cache provenance or format')
    for directory in (PROJECT, *PROJECT.parents, CARGO_HOME):
        conf = directory if directory == CARGO_HOME else directory / '.cargo'
        if any((conf / name).exists() for name in ('config', 'config.toml')):
            raise RuntimeError(f'Unreviewed Cargo configuration: {conf}')
    if available() < 3 * GIB // 2:
        raise RuntimeError('Available memory below 1.5 GiB')
    env = child_environment()
    env.update(CARGO_HOME=str(CARGO_HOME), CARGO_REGISTRIES_CRATES_IO_PROTOCOL='sparse', CARGO_NET_OFFLINE='true')
    cargo = str(PREFIX / 'bin/cargo.exe')
    command = [cargo, 'generate-lockfile', '--offline']
    if pin:
        name, version = pin.split('@', maxsplit=1)
        command = [cargo, 'update', '--offline', '-p', name, '--precise', version]
    deadline = time.monotonic() + 300
    with (METADATA / 'b3-cargo-official-cache.jsonl').open('a', encoding='utf-8') as log:
        for name in seeds:
            detail = fill(name)
            log.write(json.dumps({**detail, 'explicit_seed': True}) + '\n')
            log.flush()
        while time.monotonic() < deadline and available() >= GIB:
            result = subprocess.run(command, cwd=PROJECT, env=env, capture_output=True, text=True, timeout=10)
            if not result.returncode:
                log.write(json.dumps({'exit': 0, 'stderr': result.stderr}) + '\n')
                print(result.stderr.strip(), flush=True)
                return
            missing = MISSING.search(result.stderr)
            if not missing:
                log.write(json.dumps({'exit': result.returncode, 'stderr': result.stderr}) + '\n')
                trace_env = dict(env, CARGO_LOG='cargo::core::resolver=trace')
                trace = subprocess.run(command, cwd=PROJECT, env=trace_env, capture_output=True, text=True, timeout=10)
                names = sorted({name for name in EMPTY_CANDIDATES.findall(trace.stderr)
                                if not (SPARSE / '.cache' / index_path(name)).exists()})
                if not names or len(names) > 20:
                    raise RuntimeError(result.stderr)
                for name in names:
                    detail = fill(name)
                    log.write(json.dumps({**detail, 'resolver_trace_seed': True}) + '\n')
                    print(f'Trace identified missing official index: {name}', flush=True)
                log.flush()
                continue
            detail = fill(missing[1])
            log.write(json.dumps(detail) + '\n')
            log.flush()
            print(f'Official sparse record {detail["name"]} ({detail["cache_bytes"]} B)', flush=True)
    raise RuntimeError('Sparse metadata resolver reached its duration or memory guard')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seed', action='append', default=[])
    cli.add_argument('--pin', metavar='CRATE@VERSION')
    options = cli.parse_args()
    main(options.seed, options.pin)
