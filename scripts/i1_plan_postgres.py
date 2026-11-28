"""Inventory the B4 candidate files within the approved EDB ZIP without extracting them."""
import hashlib
import json
from pathlib import PurePosixPath
import re
from zipfile import ZipFile

from audit_i1_python import ORIGINALS, ROOT, sha
from i1_pe_static import summarize_pe

ZIP = 'postgresql-17.12-2-windows-x64-binaries.zip'
BASE = 'pgsql/'
TOOLS = ('postgres', 'initdb', 'pg_ctl', 'pg_isready', 'pg_dump', 'pg_restore')
SYSTEM_DLLS = {'advapi32.dll', 'bcrypt.dll', 'crypt32.dll', 'dbghelp.dll', 'iphlpapi.dll',
               'kernel32.dll', 'netapi32.dll', 'ntdll.dll', 'secur32.dll', 'shell32.dll', 'shlwapi.dll',
               'user32.dll', 'userenv.dll', 'version.dll', 'winmm.dll', 'ws2_32.dll', 'wldap32.dll',
               'normaliz.dll', 'msvcrt.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll',
               'rpcrt4.dll', 'psapi.dll', 'ole32.dll', 'mswsock.dll', 'bcryptprimitives.dll'}


def main():
    file = ORIGINALS / ZIP
    evidence = json.loads((ROOT / 'reports/I1/DEP-I1-001-A-evidence.json').read_text(encoding='utf-8'))
    fixed, = [row for row in evidence['native'] if row['file'] == ZIP]
    if file.stat().st_size != fixed['bytes'] or sha(file) != fixed['sha256']:
        raise ValueError('EDB ZIP does not match the admitted A-batch file')
    with ZipFile(file) as archive:
        all_files = {entry.filename.removeprefix(BASE): entry for entry in archive.infolist()
                     if entry.filename.startswith(BASE) and not entry.is_dir()}
        selected = {path for path in all_files if path.startswith('share/') and (
            not path.startswith('share/extension/') or PurePosixPath(path).name.startswith('plpgsql'))}
        selected.update(('server_license.txt', 'commandlinetools_3rd_party_licenses.txt'))
        modules = {'lib/plpgsql.dll'}
        for path in sorted(selected):
            if path.endswith(('.sql', '.bki')) and path.count('/') == 1:
                for library in re.findall(rb'\$libdir/([A-Za-z_0-9]+)', archive.read(all_files[path])):
                    modules.add(f"lib/{library.decode('ascii')}.dll")
        lookup = {PurePosixPath(path).name.lower(): path for path in all_files if path.startswith('bin/')}
        inspect = {f'bin/{exec_name}.exe' for exec_name in TOOLS}
        inspect.update(modules)
        inspect.add('bin/libpq.dll')
        pe = {}
        other = set()
        while inspect:
            path = inspect.pop()
            if path in pe:
                continue
            entry = all_files[path]
            with archive.open(entry) as stream:
                details = summarize_pe(stream, entry.file_size)
            pe[path] = details
            for name in details['imports'] + details['delay_imports']:
                name = name.lower()
                if name in lookup:
                    inspect.add(lookup[name])
                elif name not in SYSTEM_DLLS and not name.startswith(('api-ms-win-', 'ext-ms-win-')) and name != 'postgres.exe':
                    other.add(name)
        selected.update(pe)
        inventory = []
        for path in sorted(selected):
            entry = all_files[path]
            with archive.open(entry) as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            inventory.append({'path': path, 'bytes': entry.file_size, 'sha256': digest})
    print(json.dumps({'status': 'candidate; B4 pending', 'archive': fixed['url'], 'archive_sha256': fixed['sha256'],
                      'expanded_bytes': sum(item['bytes'] for item in inventory), 'pe': pe,
                      'unconfirmed_system_imports': sorted(other), 'files': inventory}, indent=2))


if __name__ == '__main__':
    main()
