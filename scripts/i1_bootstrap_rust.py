"""Deploy the three pinned Rust components and exercise existing x64 MSVC."""
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile

from audit_i1_native import FINGERPRINT, TARGET, archive_path, pins
from audit_i1_python import METADATA, ORIGINALS, ROOT, sha, total
from i1_pe_static import summarize_pe

GIB = 1024**3
LIMIT = 3 * GIB // 2
PREFIX = ROOT / '.cache/i1/toolchains/rust-1.95.0-msvc'
PROBE = ROOT / '.cache/i1/b1-probe'
VC = Path(r'D:\Visual Studio 2017\VC\Tools\MSVC\14.16.27023')
SDK = Path(r'C:\Program Files (x86)\Windows Kits\10')
SDK_VERSION = '10.0.17763.0'
LINK = VC / 'bin/Hostx64/x64/link.exe'
GPG = Path(r'D:\Program Files\Git\usr\bin\gpg.exe')
EXE = 'prts_i1_b1_probe'


class MemoryStatus(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('load', wt.DWORD)] + [
        (name, ct.c_uint64) for name in ('total', 'available', 'page_total', 'page_available',
                                        'virtual_total', 'virtual_available', 'extended_available')]


def available():
    status = MemoryStatus()
    status.size = ct.sizeof(status)
    if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)):
        raise ct.WinError()
    return status.available


def require_capacity():
    if available() < LIMIT:
        raise RuntimeError('Available system memory below 1.5 GiB')
    if total(PREFIX) + total(PROBE) > LIMIT:
        raise RuntimeError('B1 toolchain, temporary and probe files exceed 1.5 GiB')


def child_environment():
    if not LINK.is_file() or not (SDK / 'Lib' / SDK_VERSION / 'um/x64/kernel32.lib').is_file():
        raise ValueError('The approved linker or SDK is missing')
    env = {key: os.environ[key] for key in ('SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'PROCESSOR_ARCHITECTURE')
           if key in os.environ}
    kernel = Path(os.environ['SYSTEMROOT'])
    env.update(PATH=os.pathsep.join(map(str, [PREFIX / 'bin', LINK.parent, SDK / 'bin' / SDK_VERSION / 'x64',
                                             kernel / 'System32', kernel])),
               INCLUDE=os.pathsep.join(map(str, [VC / 'include', *(SDK / 'Include' / SDK_VERSION / part
                                         for part in ('ucrt', 'shared', 'um', 'winrt'))])),
               LIB=os.pathsep.join(map(str, [VC / 'lib/x64', SDK / 'Lib' / SDK_VERSION / 'ucrt/x64',
                                             SDK / 'Lib' / SDK_VERSION / 'um/x64'])),
               CARGO_HOME=str(PROBE / 'cargo-home'), CARGO_TARGET_DIR=str(PROBE / 'target'),
               TEMP=str(PROBE / 'tmp'), TMP=str(PROBE / 'tmp'), CARGO_BUILD_JOBS='1')
    return env


def deploy(report):
    source = json.loads((ROOT / 'reports/I1/DEP-I1-001-A-evidence.json').read_text(encoding='utf-8'))
    pinned = {row['file']: row for row in source['native'] if row['component'] != 'postgresql'}
    manifest = METADATA / 'channel-rust-1.95.0.toml'
    signature = subprocess.run([str(GPG), '--homedir', str(METADATA / 'rust-signature'), '--no-autostart',
                                '--no-auto-key-retrieve', '--status-fd', '1', '--verify',
                                str(manifest) + '.asc', str(manifest)], capture_output=True, timeout=15)
    report['signature_exit'] = signature.returncode
    (PROBE / 'signature.log').write_bytes(signature.stdout + signature.stderr)
    if (signature.returncode or f'VALIDSIG {FINGERPRINT} '.encode() not in signature.stdout
            or sha(manifest) != source['records'][manifest.name]['sha256']):
        raise ValueError('Rust signed release manifest did not validate')
    chosen = [pin for pin in pins() if pin['component'] != 'postgresql']
    expanded = sum(row['expanded_bytes'] for row in pinned.values())
    if expanded + 128 * 1024**2 > LIMIT or shutil.disk_usage(ROOT).free < expanded + 128 * 1024**2:
        raise ValueError('Toolchain and probe do not fit the approved space')
    for row in chosen:
        archive = ORIGINALS / row['file']
        expected = pinned[archive.name]
        if archive.stat().st_size != expected['bytes'] or sha(archive) != expected['sha256'] or row['sha256'] != expected['sha256']:
            raise ValueError(f'Archive hash or size differs: {archive.name}')
    PREFIX.mkdir(parents=True, exist_ok=False)
    targets = set()
    report['components'] = []
    for row in chosen:
        require_capacity()
        archive = ORIGINALS / row['file']
        top = archive.name.removesuffix('.tar.xz')
        component = row['component'] if row['component'] != 'rust-std' else f'rust-std-{TARGET}'
        payload = f'{top}/{component}/'
        names, files, manifest_entries, notices = set(), set(), set(), []
        copied = 0
        with tarfile.open(archive, 'r|xz') as stream:
            for member in stream:
                if available() < GIB:
                    raise RuntimeError('Memory dropped below 1 GiB during extraction')
                archive_path(member.name, names)
                if not member.isfile() and not member.isdir():
                    raise ValueError(f'Unexpected archive member type: {member.name}')
                if member.name in (f'{top}/components', f'{top}/rust-installer-version'):
                    expected_text = component if member.name.endswith('/components') else '3'
                    if stream.extractfile(member).read().decode().strip() != expected_text:
                        raise ValueError('Unexpected component layout')
                if not member.name.startswith(payload) or not member.isfile():
                    continue
                name = member.name.removeprefix(payload)
                if name == 'manifest.in':
                    for line in stream.extractfile(member).read().decode().splitlines():
                        if not line.startswith('file:'):
                            raise ValueError('Unsupported Rust manifest entry')
                        manifest_entries.add(line.removeprefix('file:'))
                    continue
                archive_path(name, targets)
                if copied + member.size > pinned[row['file']]['expanded_bytes']:
                    raise ValueError('Manifest payload exceeds audited archive size')
                output = PREFIX.joinpath(*PurePosixPath(name).parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                with stream.extractfile(member) as inp, output.open('xb') as out:
                    shutil.copyfileobj(inp, out, length=256 * 1024)
                copied += output.stat().st_size
                files.add(name)
                if any(word in name.casefold() for word in ('license', 'copyright', 'notice')):
                    notices.append(name)
        if manifest_entries != files:
            raise ValueError(f'Copied files differ from official manifest: {archive.name}')
        report['components'].append({**row, 'payload_bytes': copied, 'files': len(files), 'notices': notices})
    for tool in ('rustc.exe', 'cargo.exe'):
        path = PREFIX / 'bin' / tool
        with path.open('rb') as stream:
            pe = summarize_pe(stream, path.stat().st_size)
        if pe['machine'] != '0x8664':
            raise ValueError(f'{tool} is not an x64 PE')


def main():
    require_capacity()
    if PREFIX.exists() or PROBE.exists():
        raise ValueError('Existing B1 directories require identity review before reuse')
    PROBE.mkdir(parents=True)
    (PROBE / 'tmp').mkdir()
    report = {'available_at_start': available(), 'linker': str(LINK), 'sdk': str(SDK / 'Lib' / SDK_VERSION)}
    try:
        deploy(report)
        require_capacity()
        report['deployed_bytes'] = total(PREFIX)
        print(json.dumps(report, indent=2), flush=True)
    finally:
        (PROBE / 'deployment.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
