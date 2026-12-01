import asyncio
import ctypes as c
from ctypes import wintypes as w
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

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


class _AclSizeInfo(c.Structure):
    _fields_ = [('AceCount', w.DWORD), ('AclBytesInUse', w.DWORD), ('AclBytesFree', w.DWORD)]


class _AceHeader(c.Structure):
    _fields_ = [('AceType', c.c_ubyte), ('AceFlags', c.c_ubyte), ('AceSize', w.WORD)]


class _AccessAllowedAce(c.Structure):
    _fields_ = [('Header', _AceHeader), ('Mask', w.DWORD), ('SidStart', w.DWORD)]


def credential_aces(path):
    """Return (dacl_protected, [(ace_type, ace_flags, mask, sid_string), ...]) from Win32 DACL."""
    adv = c.WinDLL('advapi32', use_last_error=True)
    adv.GetNamedSecurityInfoW.argtypes = (w.LPCWSTR, c.c_int, w.DWORD, c.c_void_p, c.c_void_p,
                                          c.POINTER(c.c_void_p), c.c_void_p, c.POINTER(c.c_void_p))
    adv.GetNamedSecurityInfoW.restype = w.DWORD
    adv.GetSecurityDescriptorControl.argtypes = (c.c_void_p, c.POINTER(w.WORD), c.POINTER(w.DWORD))
    adv.GetSecurityDescriptorControl.restype = w.BOOL
    adv.GetAclInformation.argtypes = (c.c_void_p, c.c_void_p, w.DWORD, c.c_int)
    adv.GetAclInformation.restype = w.BOOL
    adv.GetAce.argtypes = (c.c_void_p, w.DWORD, c.POINTER(c.c_void_p))
    adv.GetAce.restype = w.BOOL
    adv.ConvertSidToStringSidW.argtypes = (c.c_void_p, c.POINTER(w.LPCWSTR))
    adv.ConvertSidToStringSidW.restype = w.BOOL
    free = c.WinDLL('kernel32', use_last_error=True).LocalFree
    free.argtypes = (c.c_void_p,)
    free.restype = c.c_void_p
    descriptor, dacl = c.c_void_p(), c.c_void_p()
    status = adv.GetNamedSecurityInfoW(str(path), 1, 4, None, None, c.byref(dacl), None, c.byref(descriptor))
    if status:
        raise c.WinError(status)
    try:
        ctrl, rev = w.WORD(), w.DWORD()
        if not adv.GetSecurityDescriptorControl(descriptor, c.byref(ctrl), c.byref(rev)):
            raise c.WinError(c.get_last_error())
        protected = bool(ctrl.value & 0x1000)  # SE_DACL_PROTECTED
        info = _AclSizeInfo()
        if not adv.GetAclInformation(dacl, c.byref(info), c.sizeof(info), 2):
            raise c.WinError(c.get_last_error())
        aces = []
        for idx in range(info.AceCount):
            ace_ptr = c.c_void_p()
            if not adv.GetAce(dacl, idx, c.byref(ace_ptr)):
                raise c.WinError(c.get_last_error())
            ace = c.cast(ace_ptr, c.POINTER(_AccessAllowedAce)).contents
            sid_ptr = ace_ptr.value + _AccessAllowedAce.SidStart.offset
            sid_text = w.LPCWSTR()
            if not adv.ConvertSidToStringSidW(sid_ptr, c.byref(sid_text)):
                raise c.WinError(c.get_last_error())
            try:
                aces.append((ace.Header.AceType, ace.Header.AceFlags, ace.Mask, sid_text.value))
            finally:
                free(c.cast(sid_text, c.c_void_p))
        return protected, aces
    finally:
        free(descriptor)


class ProtectedCredentialsTest(unittest.TestCase):
    def test_existing_acl_can_be_tightened_without_changing_bytes(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/i1') as test:
            directory = Path(test)
            old = directory / 'credentials.dpapi'
            old.write_bytes(b'legacy synthetic opaque bytes')
            before = old.read_bytes()
            self.assertFalse(credential_dacl(old).startswith('D:P'))
            sid = current_user_sid()
            owner_only(directory, sid, directory=True)
            owner_only(old, sid)
            self.assertEqual(old.read_bytes(), before)
            acl = credential_dacl(old)
            self.assertTrue(acl.startswith('D:P'))
            self.assertEqual(acl.count('('), 1)
            protected, aces = credential_aces(old)
            self.assertTrue(protected)
            self.assertEqual(aces, [(0, 0, 0x001F01FF, sid)])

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
            protected, aces = credential_aces(path)
            self.assertTrue(protected)
            self.assertEqual(aces, [(0, 0, 0x001F01FF, sid)])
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
    async def test_inflight_health_read_does_not_report_recovery_after_stop(self):
        entered = Event()
        finish = Event()

        class HealthyDatabase:
            def read(self):
                entered.set()
                if not finish.wait(3):
                    raise RuntimeError('fixture timed out')

        storage = prts_core.ManagedStorage(ROOT)
        storage.database = HealthyDatabase()
        storage.ready = True
        with patch('postgres_runtime.available_memory', return_value=2 * 1024**3), patch(
                'prts_core.record_event') as events:
            worker = asyncio.create_task(storage.run())
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 2))
                storage.request_stop()
            finally:
                finish.set()
                storage.request_stop()
                await worker
        self.assertFalse(storage.ready)
        self.assertEqual([event.args[0] for event in events.call_args_list], ['writes_disabled'])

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

    async def test_simulated_available_memory_delays_start_and_recovery(self):
        gib = 1024**3
        memory = 5 * gib // 4
        starts = []

        class ResourceFixture:
            def __init__(self, _root, _runtime):
                pass

            def start(self, _version):
                starts.append('database_started')

            def read(self):
                return None

            def close(self):
                pass

        storage = prts_core.ManagedStorage(ROOT)

        async def until_ready(expected, timeout):
            deadline = asyncio.get_running_loop().time() + timeout
            while storage.ready != expected and asyncio.get_running_loop().time() < deadline:
                await asyncio.sleep(.03)
            self.assertEqual(storage.ready, expected)

        with patch('postgres_runtime.Postgres', ResourceFixture), patch(
                'postgres_runtime.available_memory', side_effect=lambda: memory):
            worker = asyncio.create_task(storage.run())
            try:
                await asyncio.sleep(1.1)
                self.assertFalse(starts)
                memory = 2 * gib
                await until_ready(True, 2)
                memory = gib - 1
                await until_ready(False, 2)
                with self.assertRaises(RuntimeError):
                    await storage.operation('write', 0, True)
                memory = 3 * gib // 2
                await asyncio.sleep(14)
                self.assertFalse(storage.ready)
                await until_ready(True, 3)
                self.assertEqual(starts, ['database_started'])
            finally:
                storage.request_stop()
                await worker
                await storage.close()


class DiagnosticLogTest(unittest.TestCase):
    def test_rotating_log_retains_only_configured_generations(self):
        logger = prts_core.LOG
        prior = logger.level, logger.propagate, prts_core.LOG_WRITABLE
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/i1') as test:
            path = Path(test)
            prts_core.runtime_logging(path, path)
            handler = logger.handlers[-1]
            try:
                limit = 5 * 1024**2
                self.assertEqual((handler.maxBytes, handler.backupCount), (limit, 3))
                record = json.dumps({'code': 'synthetic_rotation', 'fixture_padding': '0' * 1024**2})
                for _ in range(18):
                    logger.info(record)
                names = ['core.jsonl', *(f'core.jsonl.{i}' for i in range(1, 4))]
                files = path.joinpath('logs')
                self.assertCountEqual([item.name for item in files.iterdir()], names)
                for name in names:
                    item = files / name
                    self.assertLess(item.stat().st_size, limit)
                    with item.open(encoding='utf-8') as lines:
                        self.assertEqual(json.loads(next(lines))['code'], 'synthetic_rotation')
            finally:
                logger.removeHandler(handler)
                handler.close()
                logger.setLevel(prior[0])
                logger.propagate = prior[1]
                prts_core.LOG_WRITABLE = prior[2]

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
