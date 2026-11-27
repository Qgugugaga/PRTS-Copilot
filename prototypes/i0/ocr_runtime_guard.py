"""Local experiment guards. Only reads OS counters of this process/system."""
import ctypes
import os
from pathlib import Path
import sys
from ctypes import wintypes as w

ROOT = Path(__file__).resolve().parents[2]
BUDGET = 1024**3
NETWORK_ATTEMPTS = []

def network_guard(event, args):
    if event in {'socket.connect','socket.connect_ex','socket.getaddrinfo','socket.gethostbyname','socket.sendto'}:
        NETWORK_ATTEMPTS.append(event)
        raise PermissionError('DEP-I0-002 denies network access')

def local_file(path, directory):
    p = Path(path).resolve(strict=True)
    if not p.is_file() or not p.is_relative_to(Path(directory).resolve()):
        raise ValueError('File outside approved local root')
    return p

def budget_bytes():
    roots = (ROOT/'.venv-i0-ocr', ROOT/'.cache/i0-deps/DEP-I0-002-tmp', ROOT/'private/i0/ocr-compare-0001')
    count = sum(p.stat().st_size for d in roots if d.exists() for p in d.rglob('*') if p.is_file())
    if count > BUDGET:
        raise RuntimeError('DEP-I0-002 1GiB disk budget exceeded')
    return count

class Memory(ctypes.Structure):
    _fields_ = [('length',w.DWORD),('load',w.DWORD)] + [(n,ctypes.c_ulonglong) for n in
        ('total_phys','avail_phys','total_page','avail_page','total_virtual','avail_virtual','extended')]

class ProcessMemory(ctypes.Structure):
    _fields_ = [('cb',w.DWORD),('faults',w.DWORD)] + [(n,ctypes.c_size_t) for n in
        ('peak_ws','ws','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile','private')]

def configure_process():
    if os.name != 'nt': raise RuntimeError('Windows target required')
    for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):
        os.environ[name]='1'
    sys.addaudithook(network_guard)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=w.HANDLE
    handle=kernel.GetCurrentProcess()
    mask=ctypes.c_size_t(); system=ctypes.c_size_t()
    kernel.GetProcessAffinityMask.argtypes=[w.HANDLE,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t)]
    kernel.SetProcessAffinityMask.argtypes=[w.HANDLE,ctypes.c_size_t]
    kernel.SetPriorityClass.argtypes=[w.HANDLE,w.DWORD]
    if not kernel.GetProcessAffinityMask(handle,ctypes.byref(mask),ctypes.byref(system)): raise ctypes.WinError()
    # Only this experiment, choose two already available logical processors.
    bits=[1<<i for i in range(mask.value.bit_length()) if mask.value & (1<<i)]
    permitted = bits[:4:2] if len(bits) >= 3 else bits[:2]
    selected=sum(permitted)
    if not kernel.SetProcessAffinityMask(handle,selected) or not kernel.SetPriorityClass(handle,0x4000):
        raise ctypes.WinError()
    actual = ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(handle,ctypes.byref(actual),ctypes.byref(system)) or actual.value != selected:
        raise RuntimeError('Process affinity verification failed')
    return {'affinity_mask':actual.value,'logical_processor_limit':actual.value.bit_count(),'priority':'BELOW_NORMAL_PRIORITY_CLASS',
            'native_thread_environment':{n:os.environ[n] for n in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS')}}

def resource_sample(*, enforce=True):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=w.HANDLE
    mem=Memory(); mem.length=ctypes.sizeof(mem)
    if not kernel.GlobalMemoryStatusEx(ctypes.byref(mem)): raise ctypes.WinError()
    pm=ProcessMemory(); pm.cb=ctypes.sizeof(pm)
    psapi=ctypes.WinDLL('psapi',use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes=[w.HANDLE,ctypes.c_void_p,w.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(pm),pm.cb): raise ctypes.WinError()
    sample={'working_set_bytes':pm.ws,'peak_working_set_bytes':pm.peak_ws,'private_bytes':pm.private,
            'system_available_bytes':mem.avail_phys,'system_memory_load_percent':mem.load}
    if enforce and (mem.avail_phys < BUDGET or pm.ws > BUDGET):
        raise RuntimeError(f'Resource guard stopped experiment: available={mem.avail_phys}, working_set={pm.ws} bytes')
    return sample
