"""Exercise only the approved B1 Rust commands and first-party programs."""
import ctypes as ct
from ctypes import wintypes as wt
import json
from pathlib import Path
import subprocess
import time

from audit_i1_python import ROOT, sha, total
from i1_bootstrap_rust import EXE, GIB, LINK, PREFIX, PROBE, TARGET, available, child_environment, require_capacity
from i1_pe_static import summarize_pe


class IoCounters(ct.Structure):
    _fields_ = [(f'counter{index}', ct.c_uint64) for index in range(6)]


class JobLimits(ct.Structure):
    class Basic(ct.Structure):
        _fields_ = [('process_time', ct.c_int64), ('job_time', ct.c_int64), ('flags', wt.DWORD),
                    ('min_working_set', ct.c_size_t), ('max_working_set', ct.c_size_t),
                    ('active', wt.DWORD), ('affinity', ct.c_size_t), ('priority', wt.DWORD), ('scheduling', wt.DWORD)]

    _fields_ = [('basic', Basic), ('io', IoCounters), ('process_limit', ct.c_size_t), ('job_limit', ct.c_size_t),
                ('peak_process', ct.c_size_t), ('peak_job', ct.c_size_t)]


def execute(args, label, cwd, env, *, timeout=60, guard=None, evidence=PROBE, job_commit_limit=GIB):
    require_capacity()
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.argtypes, kernel.CreateJobObjectW.restype = (ct.c_void_p, wt.LPCWSTR), wt.HANDLE
    kernel.AssignProcessToJobObject.argtypes = (wt.HANDLE, wt.HANDLE)
    kernel.SetInformationJobObject.argtypes = (wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD)
    kernel.QueryInformationJobObject.argtypes = (wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD, ct.c_void_p)
    kernel.CloseHandle.argtypes = (wt.HANDLE,)
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ct.WinError(ct.get_last_error())
    limits = JobLimits()
    limits.basic.flags = 0x2000 | 0x200  # Kill on close and cap aggregate commit.
    limits.job_limit = job_commit_limit
    status = {'argv': list(map(str, args)), 'cwd': str(cwd), 'available_min_bytes': available()}
    log = evidence / f'{label}.log'
    started = time.perf_counter()
    try:
        if not kernel.SetInformationJobObject(job, 9, ct.byref(limits), ct.sizeof(limits)):
            raise ct.WinError(ct.get_last_error())
        with log.open('xb') as out, subprocess.Popen(args, cwd=cwd, env=env, stdout=out,
                                                     stderr=subprocess.STDOUT) as child:
            if not kernel.AssignProcessToJobObject(job, int(child._handle)):
                if child.poll() is None:
                    child.kill()
                    raise ct.WinError(ct.get_last_error())
                status['resource_note'] = 'Exited before Job assignment; per-command peak unavailable'
            while child.poll() is None:
                current = available()
                status['available_min_bytes'] = min(status['available_min_bytes'], current)
                if current < GIB or time.perf_counter() - started > timeout or (guard and not guard()):
                    status['stop_reason'] = ('system memory below 1 GiB' if current < GIB else
                                             'deadline' if time.perf_counter() - started > timeout else
                                             'additional guard')
                    kernel.CloseHandle(job)
                    job = None
                    status['exit'] = child.wait(timeout=5)
                    raise RuntimeError('Resource protection or command deadline reached')
                time.sleep(0.03)
            status['exit'] = child.returncode
        if kernel.QueryInformationJobObject(job, 9, ct.byref(limits), ct.sizeof(limits), None):
            status['peak_job_commit_bytes'] = limits.peak_job or None
        if status['exit']:
            raise RuntimeError(f'{label} exited {status["exit"]}, see {log}')
        return log.read_text(encoding='utf-8', errors='replace').strip()
    finally:
        if job:
            kernel.CloseHandle(job)
        status['elapsed_ms'] = round(1000 * (time.perf_counter() - started), 2)
        (evidence / f'{label}.json').write_text(json.dumps(status, indent=2), encoding='utf-8')


def main():
    env = child_environment()
    env['CARGO_NET_OFFLINE'] = 'true'
    rustc = PREFIX / 'bin/rustc.exe'
    cargo = PREFIX / 'bin/cargo.exe'
    native = PROBE / 'native'
    native.mkdir()
    (native / 'src').mkdir()
    source = native / 'src/main.rs'
    source.write_text('fn main() { println!("PRTS-Copilot B1 link OK"); }\n', encoding='utf-8')
    (native / 'Cargo.toml').write_text(f'[package]\nname = "{EXE}"\nversion = "0.1.0"\nedition = "2024"\n',
                                      encoding='utf-8')
    direct = native / 'direct.exe'
    env['CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER'] = str(LINK)
    report = {'rustc': execute([rustc, '-vV'], 'rust-version', native, env),
              'cargo': execute([cargo, '-V'], 'cargo-version', native, env),
              'sysroot': execute([rustc, '--print', 'sysroot'], 'sysroot', native, env),
              'target_libdir': execute([rustc, '--print', 'target-libdir', '--target', TARGET], 'target-libdir', native, env)}
    execute([rustc, '--target', TARGET, '-C', f'linker={LINK}', source, '-o', direct], 'rust-link', native, env)
    execute([cargo, 'generate-lockfile', '--offline'], 'cargo-probe-lock', native, env)
    execute([cargo, 'build', '--locked', '--offline', '--target', TARGET], 'cargo-link', native, env)
    for label, path in [('direct', direct), ('cargo', PROBE / 'target' / TARGET / 'debug' / f'{EXE}.exe')]:
        with path.open('rb') as stream:
            pe = summarize_pe(stream, path.stat().st_size)
        if pe['machine'] != '0x8664':
            raise ValueError('Probe EXE is not x64')
        message = execute([path], f'{label}-run', native, env)
        if message != 'PRTS-Copilot B1 link OK':
            raise ValueError('Unexpected probe stdout')
        report[f'{label}_exe'] = {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size, 'pe': pe}
    require_capacity()
    report['combined_bytes'] = total(PROBE) + total(PREFIX)
    (PROBE / 'probe.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
