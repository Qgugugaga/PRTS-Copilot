"""Use current-user Windows DPAPI for encrypted project secrets."""
import ctypes as c
from ctypes import wintypes as w
import csv
import os
from pathlib import Path
import re
import subprocess


class Blob(c.Structure):
    _fields_ = [('size', w.DWORD), ('data', c.c_void_p)]


def protect(data: bytes) -> bytes:
    return _crypt(data, True)


def unprotect(data: bytes) -> bytes:
    return _crypt(data, False)


def current_user_sid():
    system = Path(os.environ['SystemRoot']) / 'System32'
    text = subprocess.check_output([str(system / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'],
                                   text=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
    sid = next((row[-1] for row in csv.reader(text.splitlines()) if row), '')
    if re.fullmatch(r'S-1(?:-\d+)+', sid) is None:
        raise RuntimeError('Unable to verify current Windows user')
    return sid


def owner_only(path, sid, *, directory=False):
    if path.is_symlink() or path.is_junction() or re.fullmatch(r'S-1(?:-\d+)+', sid) is None:
        raise ValueError('Invalid local credential path or owner')
    inheritance = 'OICI' if directory else ''
    descriptor = c.c_void_p()
    library = c.WinDLL('advapi32', use_last_error=True)
    convert = library.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = (w.LPCWSTR, w.DWORD, c.POINTER(c.c_void_p), c.c_void_p)
    convert.restype = w.BOOL
    extract = library.GetSecurityDescriptorDacl
    extract.argtypes = (c.c_void_p, c.POINTER(w.BOOL), c.POINTER(c.c_void_p), c.POINTER(w.BOOL))
    extract.restype = w.BOOL
    set_access = library.SetNamedSecurityInfoW
    set_access.argtypes = (w.LPCWSTR, c.c_int, w.DWORD, c.c_void_p, c.c_void_p, c.c_void_p, c.c_void_p)
    set_access.restype = w.DWORD
    if not convert(f'D:P(A;{inheritance};FA;;;{sid})', 1, c.byref(descriptor), None):
        raise c.WinError(c.get_last_error())
    try:
        present, defaulted, acl = w.BOOL(), w.BOOL(), c.c_void_p()
        if not extract(descriptor, c.byref(present), c.byref(acl), c.byref(defaulted)) or not present.value or not acl:
            raise RuntimeError('Failed to construct credential ACL')
        status = set_access(str(path), 1, 0x80000004, None, None, acl, None)
        if status:
            raise c.WinError(status)
    finally:
        free = c.WinDLL('kernel32').LocalFree
        free.argtypes = (c.c_void_p,)
        free.restype = c.c_void_p
        free(descriptor)


def _crypt(data, encrypt):
    if not data or len(data) > 64 * 1024:
        raise ValueError('Invalid credential payload size')
    library = c.WinDLL('crypt32', use_last_error=True)
    method = library.CryptProtectData if encrypt else library.CryptUnprotectData
    method.argtypes = (c.POINTER(Blob), c.c_void_p, c.c_void_p, c.c_void_p,
                       c.c_void_p, w.DWORD, c.POINTER(Blob))
    method.restype = w.BOOL
    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = (c.c_void_p,)
    kernel.LocalFree.restype = c.c_void_p
    buffer = c.create_string_buffer(data)
    source = Blob(len(data), c.addressof(buffer))
    result = Blob()
    try:
        if not method(c.byref(source), None, None, None, None, 1, c.byref(result)):
            raise c.WinError(c.get_last_error())
        return c.string_at(result.data, result.size)
    finally:
        c.memset(buffer, 0, len(buffer))
        if result.data:
            c.memset(result.data, 0, result.size)
            kernel.LocalFree(result.data)
