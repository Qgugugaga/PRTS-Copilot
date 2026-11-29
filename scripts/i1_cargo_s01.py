"""Authorize only the owner-approved identical readme pair in one pinned crate."""
import hashlib
import json
from pathlib import PurePosixPath
from os.path import isreserved
import tarfile
import tomllib
from urllib.request import Request

from audit_i1_native import archive_path
from audit_i1_python import CACHE, open_official, sha
from audit_i1_registries import get_crate

PKG = 'static_vcruntime-3.0.0'
ARCHIVE = CACHE / 'quarantine' / f'{PKG}.crate'
EXPECTED = 'ff7589a1859b09232522bb9edf076ca7fcf14ded96685d3fa629db73023ffbb7'
DOC_DIGEST = '45b9cf6dfd289cf7da6aa64fdc7a152c52cd779af7fa9fb0a1a5d5469bbaa9c2'
EVIDENCE = CACHE.parent / 'b3-s01'
DOCS = {f'{PKG}/README.md', f'{PKG}/Readme.md'}


def original_files():
    if ARCHIVE.stat().st_size != 7359 or sha(ARCHIVE) != EXPECTED:
        raise ValueError('S01 exact archive constraint failed')
    result, docs, seen = {}, {}, set()
    with tarfile.open(ARCHIVE, 'r:gz') as tar:
        for entry in tar:
            parts = PurePosixPath(entry.name).parts
            if (not parts or parts[0] != PKG or '/'.join(parts) != entry.name.rstrip('/')
                    or any(p.rstrip('. ') != p or isreserved(p) for p in parts)):
                raise ValueError(f'Unsafe exact archive member: {entry.name}')
            if not entry.isfile() and not entry.isdir():
                raise ValueError('S01 does not allow archive links or special files')
            if entry.name in DOCS and entry.isfile():
                if entry.name in docs:
                    raise ValueError('Duplicate exact README member')
                docs[entry.name] = tar.extractfile(entry).read()
                continue
            archive_path(entry.name, seen)
            if entry.isfile():
                result['/'.join(parts[1:])] = tar.extractfile(entry).read()
    if (docs.keys() != DOCS or len(set(docs.values())) != 1
            or hashlib.sha256(next(iter(docs.values()))).hexdigest() != DOC_DIGEST
            or any(f'{PKG}/{leaf}'.casefold() in seen for leaf in ('README.md', 'Readme.md'))):
        raise ValueError('S01 exact documentation constraint failed')
    manifest = tomllib.loads(result['Cargo.toml'].decode())
    if manifest['package']['name'] != 'static_vcruntime' or manifest['package']['version'] != '3.0.0':
        raise ValueError('S01 pinned manifest identity differs')
    # Confirm the compiled inputs do not refer to either spelling. Cargo's
    # readme manifest field itself is preserved in the isolated copy.
    for path, data in result.items():
        if path.endswith('.rs') and b'readme.md' in data.lower():
            raise ValueError(f'Examine real source references before merging: {path}')
    result['README.md'] = docs[f'{PKG}/README.md']
    return result


def verify_expansion(dest, expected):
    files = {p.relative_to(dest).as_posix().casefold(): p for p in dest.rglob('*') if p.is_file()
             and p.name != '.cargo-ok'}
    digests = {name.casefold(): hashlib.sha256(data).hexdigest() for name, data in expected.items()}
    if files.keys() != digests.keys() or any(sha(path) != digests[name] for name, path in files.items()):
        raise ValueError('S01 expansion contains unapproved changes')


def main():
    candidate = get_crate('static_vcruntime', '3.0.0')
    with open_official(Request(candidate['url'], method='HEAD'), candidate['origin']) as reply:
        length = reply.headers.get('Content-Length')
    if length != '7359' or candidate['digest'] != EXPECTED:
        raise ValueError('S01 official index or HEAD no longer matches')
    files = original_files()
    proof = EVIDENCE / 'expanded'
    proof.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        dest = proof.joinpath(*PurePosixPath(name).parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as out:
            out.write(data)
    verify_expansion(proof, files)
    result = {'package': PKG, 'original_sha256': EXPECTED, 'bytes': 7359, 'README_sha256': DOC_DIGEST,
              'difference': 'Only Readme.md folded into identical README.md', 'checked_paths': sorted(files),
              'all_other_sha256': {path: hashlib.sha256(data).hexdigest() for path, data in files.items()}}
    (EVIDENCE / 'admission.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
