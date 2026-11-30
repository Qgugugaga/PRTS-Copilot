"""Own the fixed local PostgreSQL deployment and its application connections."""
from contextlib import closing
import ctypes as c
import ctypes.util
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from storage import I2_REVISION, REVISION, migrate, read_settings, update_settings, verify
from windows_secret import current_user_sid, owner_only, protect, unprotect

GIB = 1024**3
DATABASE = 'prts_i1'
ADMIN = 'prts_admin'
APP = 'prts_app'
DLLS = ('libpq.dll', 'libssl-3-x64.dll', 'libcrypto-3-x64.dll')
AUTH = f'host all {ADMIN} 127.0.0.1/32 scram-sha-256\nhost {DATABASE} {APP} 127.0.0.1/32 scram-sha-256\n'


class PhysicalMemory(c.Structure):
    _fields_ = [('size', w.DWORD), ('load', w.DWORD), ('total', c.c_uint64), ('available', c.c_uint64),
                ('other', c.c_uint64 * 5)]


def available_memory():
    value = PhysicalMemory()
    value.size = c.sizeof(value)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    if not kernel.GlobalMemoryStatusEx(c.byref(value)):
        raise c.WinError(c.get_last_error())
    return value.available


def exact_tools(root):
    manifest = json.loads((root / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    pins = {item['path']: item['sha256'] for item in manifest['files']}
    bin_dir = (root / '.cache/i1/pg-17.12-2/bin').resolve(strict=True)
    for name in ('postgres.exe', 'initdb.exe', 'pg_ctl.exe', *DLLS):
        path = bin_dir / name
        with path.open('rb') as stream:
            if path.is_symlink() or hashlib.file_digest(stream, 'sha256').hexdigest() != pins[f'bin/{name}']:
                raise RuntimeError('PostgreSQL component fingerprint mismatch')
    return bin_dir


def load_driver(bin_dir):
    system = Path(os.environ['SystemRoot']) / 'System32'
    os.environ['PATH'] = os.pathsep.join((str(bin_dir), str(system)))
    os.environ['PSYCOPG_IMPL'] = 'python'
    if Path(ctypes.util.find_library('libpq.dll') or 'missing').resolve() != bin_dir / 'libpq.dll':
        raise RuntimeError('The approved libpq is unavailable')
    with os.add_dll_directory(str(bin_dir)):
        import psycopg
    if psycopg.pq.__impl__ != 'python':
        raise RuntimeError('Unexpected Psycopg implementation')
    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.GetModuleHandleW.argtypes, kernel.GetModuleHandleW.restype = (w.LPCWSTR,), w.HMODULE
    kernel.GetModuleFileNameW.argtypes = (w.HMODULE, w.LPWSTR, w.DWORD)
    for name in DLLS:
        module = kernel.GetModuleHandleW(name)
        path = c.create_unicode_buffer(4096)
        if not module or not kernel.GetModuleFileNameW(module, path, len(path)) or Path(path.value).resolve() != bin_dir / name:
            raise RuntimeError('Unexpected native PostgreSQL library')
    return psycopg


def credentials(path, cluster, sid=None):
    if not path.exists():
        if cluster.exists():
            raise RuntimeError('Refusing to regenerate credentials for an existing PostgreSQL directory')
        payload = {'engine': str(uuid.uuid4()), 'admin': secrets.token_hex(24), 'app': secrets.token_hex(24)}
        with NamedTemporaryFile(dir=path.parent, prefix='pg-encrypted-', delete=False) as temporary:
            pending = Path(temporary.name)
        try:
            if sid is not None:
                owner_only(pending, sid)
            with pending.open('wb') as secured:
                secured.write(protect(json.dumps(payload).encode('ascii')))
                secured.flush()
                os.fsync(secured.fileno())
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)
    if sid is not None:
        owner_only(path, sid)
    with path.open('rb') as stream:
        result = json.loads(unprotect(stream.read(64 * 1024 + 1)))
    if set(result) != {'engine', 'admin', 'app'} or any(
            re.fullmatch('[0-9a-f]{48}', result[key]) is None for key in ('admin', 'app')):
        raise RuntimeError('Invalid protected PostgreSQL credentials')
    return uuid.UUID(result['engine']), result['admin'], result['app']


class Postgres:
    def __init__(self, root, runtime=None, station=False):
        if station and runtime not in (root / 'data/i2', root / 'build/i2/validation'):
            raise RuntimeError('I2 requires a dedicated PostgreSQL workspace')
        self.directory = (runtime or root / 'data/i1') / 'postgresql'
        self.directory.mkdir(parents=True, exist_ok=True)
        if self.directory.resolve() != self.directory:
            raise RuntimeError('PostgreSQL data path redirects outside its approved location')
        self.owner_sid = current_user_sid()
        owner_only(self.directory, self.owner_sid, directory=True)
        if any(self.directory.glob('init-*')):
            raise RuntimeError('Previous initialization scratch data requires inspection')
        self.cluster = self.directory / 'cluster'
        self.bin = exact_tools(root)
        self.driver = load_driver(self.bin)
        self.engine_id, self.admin_secret, self.app_secret = credentials(
            self.directory / 'credentials.dpapi', self.cluster, self.owner_sid)
        self.process = None
        self.app_engine = None
        self.port = None
        self.station = station
        self.revision = I2_REVISION if station else REVISION

    def command(self, name, *args, timeout):
        return subprocess.run([str(self.bin / f'{name}.exe'), *map(str, args)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              cwd=self.directory, timeout=timeout, check=True, creationflags=subprocess.CREATE_NO_WINDOW)

    def initialize(self):
        if self.cluster.exists():
            if (self.cluster / 'PG_VERSION').read_text(encoding='ascii').strip() != '17':
                raise RuntimeError('Incompatible PostgreSQL data version')
            if (self.cluster / 'pg_hba.conf').read_text(encoding='ascii') != AUTH:
                raise RuntimeError('Unexpected project PostgreSQL access configuration')
            return
        if available_memory() < 3 * GIB // 2:
            raise RuntimeError('Insufficient physical memory to initialize the local PostgreSQL instance')
        incoming = self.directory / 'initializing'
        if incoming.exists():
            raise RuntimeError('An interrupted initialization requires inspection')
        scratch = self.directory / f'init-{uuid.uuid4().hex}'
        scratch.mkdir()
        password = scratch / 'pw'
        try:
            owner_only(scratch, self.owner_sid, directory=True)
            password.write_text(self.admin_secret + '\n', encoding='ascii')
            self.command('initdb', '-D', incoming, '--username=' + ADMIN, '--auth=scram-sha-256',
                         '--encoding=UTF8', '--locale=C', f'--pwfile={password}', timeout=20)
        finally:
            password.unlink(missing_ok=True)
            scratch.rmdir()
        (incoming / 'pg_hba.conf').write_text(AUTH, encoding='ascii')
        incoming.rename(self.cluster)

    def connect(self, user, secret, database, autocommit=False):
        return self.driver.connect(host='127.0.0.1', port=self.port, dbname=database,
                                   user=user, password=secret, autocommit=autocommit, connect_timeout=2,
                                   options='-c statement_timeout=2000 -c lock_timeout=1500')

    def engine(self, user, secret):
        return create_engine('postgresql+psycopg://', poolclass=NullPool, echo=False, hide_parameters=True,
                             creator=lambda: self.connect(user, secret, DATABASE))

    def pidfile(self):
        try:
            return (self.cluster / 'postmaster.pid').read_text(encoding='ascii').splitlines()
        except FileNotFoundError:
            return []

    def start(self, application_version):
        self.initialize()
        with closing(socket.socket()) as pick:
            pick.bind(('127.0.0.1', 0))
            self.port = pick.getsockname()[1]
        self.process = subprocess.Popen(
            [str(self.bin / 'postgres.exe'), '-D', str(self.cluster), '-h', '127.0.0.1', '-p', str(self.port),
             '-c', 'log_min_error_statement=panic', '-c', 'logging_collector=off', '-c', 'shared_buffers=32MB',
             '-c', 'max_connections=12', '-c', 'password_encryption=scram-sha-256'],
            cwd=self.directory, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        until = monotonic() + 8
        while monotonic() < until and self.process.poll() is None:
            lines = self.pidfile()
            if len(lines) >= 8 and lines[0] == str(self.process.pid) and lines[7].strip() == 'ready':
                break
            sleep(.05)
        else:
            raise RuntimeError('Project PostgreSQL did not become ready')
        with closing(self.connect(ADMIN, self.admin_secret, 'postgres', autocommit=True)) as conn:
            if conn.execute('SHOW listen_addresses').fetchone()[0] != '127.0.0.1':
                raise RuntimeError('Unexpected PostgreSQL listener')
            if not conn.execute('SELECT 1 FROM pg_roles WHERE rolname = %s', (APP,)).fetchone():
                conn.execute(self.driver.sql.SQL('CREATE ROLE prts_app LOGIN PASSWORD {}').format(
                    self.driver.sql.Literal(self.app_secret)))
            if not conn.execute('SELECT 1 FROM pg_database WHERE datname = %s', (DATABASE,)).fetchone():
                conn.execute('CREATE DATABASE prts_i1')
        admin = self.engine(ADMIN, self.admin_secret)
        try:
            migrate(admin, self.engine_id, application_version, self.revision)
            with admin.begin() as conn:
                conn.execute(text('GRANT USAGE ON SCHEMA prts TO prts_app'))
                conn.execute(text('GRANT SELECT ON ALL TABLES IN SCHEMA prts TO prts_app'))
                conn.execute(text('GRANT UPDATE (compact, revision) ON prts.settings TO prts_app'))
                if self.station:
                    conn.execute(text('GRANT INSERT ON prts.catalog_version, prts.personal_profile TO prts_app'))
                    conn.execute(text('GRANT UPDATE (version) ON prts.catalog_state TO prts_app'))
                    conn.execute(text('GRANT UPDATE (packet, revision) ON prts.personal_profile TO prts_app'))
        finally:
            admin.dispose()
        self.app_engine = self.engine(APP, self.app_secret)
        if self.station:
            from i2_station import ensure_reference
            with self.app_engine.begin() as conn:
                ensure_reference(conn)
        self.read()

    def read(self):
        with self.app_engine.connect() as connection:
            return read_settings(connection, self.engine_id, self.revision)

    def write(self, revision, compact):
        with self.app_engine.begin() as connection:
            return update_settings(connection, self.engine_id, revision, compact, self.revision)

    def data_station(self, request):
        if not self.station:
            raise RuntimeError('I2 storage is not active')
        from i2_station import execute
        with self.app_engine.begin() as connection:
            verify(connection, self.engine_id, self.revision)
            return execute(connection, request)

    def close(self):
        if self.app_engine is not None:
            self.app_engine.dispose()
        if self.process is not None and self.process.poll() is None:
            if self.pidfile()[:1] != [str(self.process.pid)]:
                raise RuntimeError('Did not confirm the owned PostgreSQL PID for normal shutdown')
            self.command('pg_ctl', '-D', self.cluster, '-w', '-t', 5, '-m', 'fast', 'stop', timeout=7)
            if self.process.wait(timeout=2) != 0:
                raise RuntimeError('Unexpected PostgreSQL exit status')
