import asyncio
import ctypes as c
from ctypes import wintypes as w
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'services/core'))

import prts_core
from postgres_runtime import credentials
from windows_secret import current_user_sid, owner_only


def credential_dacl(path):
    library = c.WinDLL('advapi32')
    query = library.GetNamedSecurityInfoW
    query.argtypes = (w.LPCWSTR, c.c_int, w.DWORD, c.c_void_p, c.c_void_p, c.c_void_p, c.c_void_p,
                      c.POINTER(c.c_void_p))
    query.restype = w.DWORD
    convert = library.ConvertSecurityDescriptorToStringSecurityDescriptorW
    convert.argtypes = (c.c_void_p, w.DWORD, w.DWORD, c.POINTER(c.c_void_p), c.c_void_p)
    convert.restype = w.BOOL
    free = c.WinDLL('kernel32').LocalFree
    free.argtypes = (c.c_void_p,)
    free.restype = c.c_void_p
    descriptor, text = c.c_void_p(), c.c_void_p()
    status = query(str(path), 1, 4, None, None, None, None, c.byref(descriptor))
    if status:
        raise c.WinError(status)
    try:
        if not convert(descriptor, 1, 4, c.byref(text), None):
            raise c.WinError()
        return c.wstring_at(text)
    finally:
        if text:
            free(text)
        free(descriptor)


class ProtectedCredentialsTest(unittest.TestCase):
    def test_roundtrip_and_corruption_preserves_existing_database(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/i1') as test:
            directory = Path(test)
            sid = current_user_sid()
            owner_only(directory, sid, directory=True)
            path = directory / 'credentials.dpapi'
            database = directory / 'cluster'
            engine, admin, app = credentials(path, database, sid)
            self.assertNotEqual(admin, app)
            encrypted = path.read_bytes()
            self.assertNotIn(admin.encode('ascii'), encrypted)
            self.assertNotIn(app.encode('ascii'), encrypted)
            acl = credential_dacl(path)
            self.assertTrue(acl.startswith('D:P'))
            self.assertEqual(acl.count('('), 1)
            self.assertIn(f'(A;;FA;;;{sid})', acl)
            database.mkdir()
            self.assertEqual(credentials(path, database, sid), (engine, admin, app))
            sentinel = database / 'existing_data'
            sentinel.write_bytes(b'fixture')
            corrupted = b'corrupted-credential-fixture'
            path.write_bytes(corrupted)
            with self.assertRaises(OSError):
                credentials(path, database, sid)
            self.assertEqual(path.read_bytes(), corrupted)
            self.assertEqual(sentinel.read_bytes(), b'fixture')
            self.assertEqual(list(directory.glob('pg-encrypted-*')), [])

    def test_existing_database_without_credentials_is_not_initialized(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/i1') as test:
            directory = Path(test)
            cluster = directory / 'cluster'
            cluster.mkdir()
            path = directory / 'credentials.dpapi'
            with self.assertRaises(RuntimeError):
                credentials(path, cluster)
            self.assertFalse(path.exists())


class ShutdownOrderingTest(unittest.IsolatedAsyncioTestCase):
    async def test_stop_refuses_new_write_and_waits_for_inflight_work(self):
        allow_finish = Event()
        entered = Event()
        calls = []

        class StorageFixture:
            def write(self, *_):
                entered.set()
                if not allow_finish.wait(3):
                    raise RuntimeError('fixture timed out')
                calls.append('write_finished')

            def close(self):
                calls.append('database_closed')

        storage = prts_core.ManagedStorage(ROOT)
        storage.database = StorageFixture()
        storage.ready = True
        first = asyncio.create_task(storage.operation('write', 0, True))
        self.assertTrue(await asyncio.to_thread(entered.wait, 2))
        storage.request_stop()
        with self.assertRaises(RuntimeError):
            await storage.operation('write', 0, False)
        shutdown = asyncio.create_task(storage.close())
        await asyncio.sleep(0)
        self.assertEqual(calls, [])
        allow_finish.set()
        await first
        await shutdown
        self.assertTrue(storage.clean_close)
        self.assertEqual(calls, ['write_finished', 'database_closed'])


class DiagnosticLogTest(unittest.TestCase):
    def test_unavailable_log_directory_keeps_bounded_diagnostics(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/i1') as test:
            root = Path(test)
            (root / 'logs').write_text('fixture', encoding='ascii')
            prts_core.runtime_logging(root)
            self.assertEqual(prts_core.EVENTS[-1]['code'], 'log_open_failed')
            for _ in range(40):
                prts_core.record_event('fixture', request_id='0' * 24)
            self.assertEqual(len(prts_core.EVENTS), 30)
            self.assertTrue(json.dumps(list(prts_core.EVENTS)))
