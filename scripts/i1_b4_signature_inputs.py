"""Validate the entire EDB whitelist and extract only the 44 approved PE files."""
import hashlib
import json
from pathlib import PurePosixPath
from os.path import isreserved
import stat
from zipfile import ZipFile

from audit_i1_python import CACHE, ORIGINALS, ROOT, sha
from i1_bootstrap_rust import GIB, available
from i1_plan_postgres import BASE, ZIP

DIR = CACHE.parent / 'b4-sign'


def main():
    package = ORIGINALS / ZIP
    report = json.loads((ROOT / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    expected = '520c8c6f19abb3b31fa83ec5e486e2f769eedd7593d94e60a7cda8a5bfb4df91'
    if package.stat().st_size != 386262342 or sha(package) != expected or report['archive_sha256'] != expected:
        raise ValueError('EDB ZIP does not match the approved original')
    if len(report['files']) != 1178 or report['expanded_bytes'] != 85048956 or len(report['pe']) != 44:
        raise ValueError('Unexpected B4 whitelist')
    if available() < 3 * GIB // 2:
        raise RuntimeError('Available memory below the B4 start gate')
    with ZipFile(package) as archive:
        entries = {}
        for item in archive.infolist():
            entries.setdefault(item.filename.casefold(), []).append(item)
        selected = {}
        for row in report['files']:
            name = row['path']
            pure = PurePosixPath(name)
            key = BASE + name
            if (not pure.parts or name != pure.as_posix() or pure.is_absolute() or '\\' in name or ':' in name
                    or '..' in pure.parts or any(s.rstrip('. ') != s or isreserved(s) for s in pure.parts)):
                raise ValueError(f'Unsafe EDB path: {name}')
            item, = entries[key.casefold()]
            if item.filename != key or item.is_dir() or item.file_size != row['bytes'] or stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError(f'Unsafe EDB member: {name}')
            with archive.open(item) as s:
                if hashlib.file_digest(s, 'sha256').hexdigest() != row['sha256']:
                    raise ValueError(f'EDB whitelist SHA256 differs: {name}')
            selected[name] = row
        DIR.mkdir(exist_ok=False)
        pe_paths = []
        for name in sorted(report['pe']):
            if available() < GIB:
                raise RuntimeError('B4 signature input memory stop')
            target = DIR.joinpath(*PurePosixPath(name).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as out, archive.open(BASE + name) as source:
                while data := source.read(128 * 1024):
                    out.write(data)
            if sha(target) != selected[name]['sha256']:
                raise ValueError(f'PE SHA256 mismatch: {name}')
            pe_paths.append(selected[name])
    licenses = [selected[n] for n in ('server_license.txt', 'commandlinetools_3rd_party_licenses.txt')]
    data = {'zip_sha256': expected, 'whitelist_verified': len(selected), 'licenses': licenses, 'pe_files': pe_paths}
    with (DIR / 'inputs.json').open('x', encoding='utf-8') as out:
        json.dump(data, out, indent=2)
    print(f'{len(selected)} whitelist hashes and {len(pe_paths)} extracted PE hashes verified')


if __name__ == '__main__':
    main()
