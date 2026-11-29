"""Use current-user Windows DPAPI for encrypted project secrets."""
import ctypes as c
from ctypes import wintypes as w


class Blob(c.Structure):
    _fields_ = [('size', w.DWORD), ('data', c.c_void_p)]


def protect(data: bytes) -> bytes:
    return _crypt(data, True)


def unprotect(data: bytes) -> bytes:
    return _crypt(data, False)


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
