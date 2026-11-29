"""Run a bounded PostgreSQL/SQLite comparison on new synthetic databases only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
import ctypes as c
import ctypes.util
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import statistics
import subprocess
import sys
from threading import Event, Thread
from time import perf_counter, sleep

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.cache/i1'
PG = LOCAL / 'pg-17.12-2'
BIN = PG / 'bin'
RUN = LOCAL / ('b4-benchmark-recovery' if '--recovery' in sys.argv else
               'b4-benchmark-retest' if '--retest' in sys.argv else 'b4-benchmark')
CLUSTER = RUN / 'cluster'
SYSTEM = Path(os.environ['SystemRoot']) / 'System32'
GIB = 1024**3
ROWS = (100, 1000, 10000)


class Memory(c.Structure):
    _fields_ = [('length', w.DWORD), ('load', w.DWORD)] + [(f'field{i}', c.c_uint64) for i in range(7)]


class Entry(c.Structure):
    _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('pid', w.DWORD), ('heap', c.c_size_t),
                ('module', w.DWORD), ('threads', w.DWORD), ('parent', w.DWORD), ('priority', w.LONG),
                ('flags', w.DWORD), ('exe', w.WCHAR * 260)]


class ProcessMemory(c.Structure):
    _fields_ = [('size', w.DWORD), ('faults', w.DWORD)] + [(f'field{i}', c.c_size_t) for i in range(9)]


KERNEL = c.WinDLL('kernel32', use_last_error=True)
KERNEL.CreateToolhelp32Snapshot.argtypes, KERNEL.CreateToolhelp32Snapshot.restype = (w.DWORD, w.DWORD), w.HANDLE
KERNEL.Process32FirstW.argtypes = (w.HANDLE, c.POINTER(Entry))
KERNEL.Process32NextW.argtypes = (w.HANDLE, c.POINTER(Entry))
KERNEL.OpenProcess.argtypes, KERNEL.OpenProcess.restype = (w.DWORD, w.BOOL, w.DWORD), w.HANDLE
KERNEL.K32GetProcessMemoryInfo.argtypes = (w.HANDLE, c.POINTER(ProcessMemory), w.DWORD)
KERNEL.CloseHandle.argtypes = (w.HANDLE,)


def resource(pid):
    system = Memory()
    system.length = c.sizeof(system)
    if not KERNEL.GlobalMemoryStatusEx(c.byref(system)):
        raise c.WinError(c.get_last_error())
    snapshot = KERNEL.CreateToolhelp32Snapshot(2, 0)
    if snapshot == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    parents = {}
    try:
        entry = Entry()
        entry.size = c.sizeof(entry)
        ok = KERNEL.Process32FirstW(snapshot, c.byref(entry))
        while ok:
            parents[entry.pid] = entry.parent
            ok = KERNEL.Process32NextW(snapshot, c.byref(entry))
    finally:
        KERNEL.CloseHandle(snapshot)
    own = {pid}
    while children := {child for child, parent in parents.items() if parent in own} - own:
        own.update(children)
    private, processes = 0, 0
    for number in own:
        handle = KERNEL.OpenProcess(0x1000, False, number)
        if not handle:
            continue
        try:
            values = ProcessMemory()
            values.size = c.sizeof(values)
            if KERNEL.K32GetProcessMemoryInfo(handle, c.byref(values), values.size):
                private += values.field8
                processes += 1
        finally:
            KERNEL.CloseHandle(handle)
    return {'private_bytes': private, 'processes': processes, 'available_bytes': system.field1}


def size(path):
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file())


def total_space():
    return size(PG) + size(LOCAL / 'b4-sign') + sum(size(p) for p in LOCAL.glob('b4-benchmark*'))


def guard(start=False):
    current = resource(os.getpid())
    if current['available_bytes'] < (3 * GIB // 2 if start else GIB):
        raise RuntimeError('B4 memory protection')
    if total_space() > 512 * 1024**2:
        raise RuntimeError('B4 disk protection')


def journal(root_pid):
    stop = Event()
    rows = []

    def sample():
        while not stop.is_set():
            rows.append(resource(root_pid))
            stop.wait(.10)

    worker = Thread(target=sample, daemon=True)
    worker.start()
    return stop, worker, rows


def timed(rows, key, operation):
    started = perf_counter()
    result = operation()
    rows.setdefault(key, []).append(round(1000 * (perf_counter() - started), 3))
    return result


def run_tool(name, *arguments):
    result = subprocess.run([str(BIN / f'{name}.exe'), *map(str, arguments)], cwd=RUN,
                            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
    with (RUN / f'{name}.log').open('a', encoding='utf-8') as out:
        out.write(result.stdout + '\n' + result.stderr + '\n')
    if result.returncode:
        raise RuntimeError(f'{name} exited {result.returncode}')
    return result


def restrict_secret_dir(path):
    sid_csv = subprocess.check_output([str(SYSTEM / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'], text=True)
    sid = list(csv.reader(sid_csv.splitlines()))[-1][-1]
    if not sid.startswith('S-1-'):
        raise ValueError('Could not determine the local test owner SID')
    subprocess.run([str(SYSTEM / 'icacls.exe'), str(path), '/inheritance:r', '/grant:r', f'*{sid}:(OI)(CI)F'],
                   check=True, capture_output=True, timeout=10)


def exact_libpq():
    whitelist = json.loads((ROOT / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    pins = {Path(item['path']).name.casefold(): item for item in whitelist['files'] if item['path'].startswith('bin/')}
    selected = ctypes.util.find_library('libpq.dll')
    if not selected or Path(selected).resolve() != (BIN / 'libpq.dll').resolve():
        raise RuntimeError('Psycopg did not locate the project libpq')
    import psycopg
    if psycopg.pq.__impl__ != 'python':
        raise ValueError('Driver did not select pure Python')
    KERNEL.GetModuleHandleW.argtypes, KERNEL.GetModuleHandleW.restype = (w.LPCWSTR,), w.HMODULE
    KERNEL.GetModuleFileNameW.argtypes = (w.HMODULE, w.LPWSTR, w.DWORD)
    loaded = {}
    for dll in ('libpq.dll', 'libcrypto-3-x64.dll', 'libssl-3-x64.dll'):
        buffer = c.create_unicode_buffer(4096)
        handle = KERNEL.GetModuleHandleW(dll)
        if not handle or not KERNEL.GetModuleFileNameW(handle, buffer, len(buffer)):
            raise RuntimeError(f'Unable to confirm native module: {dll}')
        actual = Path(buffer.value).resolve()
        if actual != (BIN / dll).resolve() or hashlib.sha256(actual.read_bytes()).hexdigest() != pins[dll]['sha256']:
            raise RuntimeError(f'Unexpected loaded module: {dll}')
        loaded[dll] = {'path': str(actual), 'sha256': pins[dll]['sha256']}
    return psycopg, loaded


def exercise(connect, engine, times):
    param = '%s' if engine == 'postgresql' else '?'
    for count in ROWS:
        guard()
        with closing(connect()) as conn:
            conn.execute('DROP TABLE IF EXISTS events')
            conn.execute('CREATE TABLE events (id INTEGER PRIMARY KEY, bucket INTEGER NOT NULL, payload TEXT NOT NULL)')
            conn.execute('CREATE INDEX events_bucket ON events(bucket)')
            conn.commit()

            def bulk():
                data = [(i, i % 10, f'synthetic-{i:06d}') for i in range(1, count + 1)]
                with closing(conn.cursor()) as cursor:
                    cursor.executemany(f'INSERT INTO events VALUES ({param},{param},{param})', data)
                conn.commit()

            timed(times, f'bulk_{count}', bulk)
            for _ in range(7):
                assert timed(times, f'indexed_{count}', lambda: conn.execute(
                    f'SELECT COUNT(*) FROM events WHERE bucket={param}', (3,)).fetchone())[0] == count // 10
            conn.execute(f'INSERT INTO events VALUES ({param},{param},{param})', (count+1, 0, 'short'))
            assert conn.execute(f'SELECT payload FROM events WHERE id={param}', (count+1,)).fetchone()[0] == 'short'
            conn.execute(f'DELETE FROM events WHERE id={param}', (count+1,))
            conn.commit()
            conn.execute(f'UPDATE events SET payload={param} WHERE id=1', ('rollback',))
            conn.rollback()
            assert conn.execute('SELECT payload FROM events WHERE id=1').fetchone()[0] == 'synthetic-000001'
            conn.execute('ALTER TABLE events ADD COLUMN revision INTEGER NOT NULL DEFAULT 1')
            conn.commit()

        def independent(write):
            with closing(connect()) as connection:
                if write:
                    connection.execute('UPDATE events SET revision=2 WHERE id=1')
                    connection.commit()
                else:
                    assert connection.execute('SELECT COUNT(*) FROM events').fetchone()[0] == count

        def concurrent():
            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(independent, (False, False, True)))
        timed(times, f'concurrent_{count}', concurrent)


def snap(conn):
    rows = conn.execute('SELECT id,bucket,payload,revision FROM events ORDER BY id').fetchall()
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def assert_abnormal_rollback(connect, spec, expected):
    broken = subprocess.run([sys.executable, '-I', '-B', __file__, '--abnormal-client'],
                            input=json.dumps(spec).encode(), cwd=RUN, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=10)
    if broken.returncode != 23:
        raise RuntimeError('Synthetic client failed before its deliberate exit')
    with closing(connect()) as live:
        assert snap(live) == expected


def abnormal_client():
    params = json.loads(sys.stdin.buffer.readline(4096))
    if params['engine'] == 'sqlite':
        target = Path(params['path']).resolve()
        if not target.is_relative_to(LOCAL) or target.name != 'sqlite.db':
            raise ValueError('Unexpected SQLite path')
        conn = sqlite3.connect(target)
    elif params['engine'] == 'postgresql':
        with os.add_dll_directory(str(BIN)):
            driver, _ = exact_libpq()
            conn = driver.connect(host='127.0.0.1', port=params['port'], dbname='prts_test', user='prts_app',
                                  password=params['password'], connect_timeout=2)
            conn.execute('UPDATE events SET revision=999 WHERE id=1')
            assert conn.execute('SELECT revision FROM events WHERE id=1').fetchone() == (999,)
            os._exit(23)
    else:
        raise ValueError('Unexpected test engine')
    conn.execute('UPDATE events SET revision=999 WHERE id=1')
    assert conn.execute('SELECT revision FROM events WHERE id=1').fetchone() == (999,)
    os._exit(23)


def start_pg(port, admin):
    def connect():
        return admin(port)
    process = subprocess.Popen([str(BIN / 'postgres.exe'), '-D', str(CLUSTER), '-p', str(port), '-h', '127.0.0.1',
                                '-c', 'log_min_error_statement=panic', '-c', 'logging_collector=off',
                                '-c', 'shared_buffers=32MB'], cwd=RUN,
                               stdout=RUN_LOG, stderr=subprocess.STDOUT)
    try:
        deadline = perf_counter() + 10
        while perf_counter() < deadline:
            if process.poll() is not None:
                break
            pidfile = CLUSTER / 'postmaster.pid'
            if pidfile.exists():
                lines = pidfile.read_text().splitlines()
                if len(lines) >= 8 and lines[0] == str(process.pid) and lines[7].strip() == 'ready':
                    with closing(connect()) as owned:
                        assert owned.execute('SHOW listen_addresses').fetchone()[0] == '127.0.0.1'
                    return process
            sleep(.05)
        raise RuntimeError('Project database did not become ready within bound')
    except BaseException:
        if process.poll() is None:
            run_tool('pg_ctl', '-D', CLUSTER, '-w', '-m', 'fast', 'stop')
            process.wait(timeout=20)
        raise


def stop_pg(process, port):
    run_tool('pg_ctl', '-D', CLUSTER, '-w', '-m', 'fast', 'stop')
    assert process.wait(timeout=20) == 0
    with closing(socket.socket()) as probe:
        assert probe.connect_ex(('127.0.0.1', port)) != 0


def benchmark_pg(psycopg, secrets_dir):
    guard(start=True)
    admin_secret, app_secret = secrets.token_hex(24), secrets.token_hex(24)
    pwfile = secrets_dir / 'init-password'
    pwfile.write_text(admin_secret + '\n', encoding='ascii')
    timings = {}
    try:
        timed(timings, 'initdb', lambda: run_tool('initdb', '-D', CLUSTER, '--username=prts_admin',
                                                  '--auth=scram-sha-256', '--encoding=UTF8', '--locale=C', f'--pwfile={pwfile}'))
    finally:
        pwfile.unlink(missing_ok=True)
    hba = CLUSTER / 'pg_hba.conf'
    hba.write_text('host all prts_admin 127.0.0.1/32 scram-sha-256\nhost all prts_app 127.0.0.1/32 scram-sha-256\n', encoding='ascii')
    with closing(socket.socket()) as pick:
        pick.bind(('127.0.0.1', 0))
        port = pick.getsockname()[1]

    def admin(active_port):
        return psycopg.connect(host='127.0.0.1', port=active_port, dbname='postgres', user='prts_admin',
                               password=admin_secret, autocommit=True, connect_timeout=2)

    def app(database='prts_test'):
        return psycopg.connect(host='127.0.0.1', port=port, dbname=database, user='prts_app',
                               password=app_secret, connect_timeout=2)

    process = timed(timings, 'start', lambda: start_pg(port, admin))
    stop, worker, measured = journal(process.pid)
    pgpass = secrets_dir / 'pgpass.conf'
    try:
        sleep(3)
        idle = measured.copy()
        with closing(admin(port)) as conn:
            for key in ('fsync', 'synchronous_commit', 'full_page_writes'):
                assert conn.execute(f'SHOW {key}').fetchone()[0] == 'on'
            conn.execute(psycopg.sql.SQL('CREATE ROLE prts_app LOGIN PASSWORD {}').format(psycopg.sql.Literal(app_secret)))
            conn.execute('CREATE DATABASE prts_test OWNER prts_app')
            conn.execute('CREATE DATABASE prts_restore OWNER prts_app')
        with closing(app()) as conn:
            assert conn.execute('SELECT rolsuper, rolcreatedb FROM pg_roles WHERE rolname=current_user').fetchone() == (False, False)
        exercise(app, 'postgresql', timings)
        with closing(app()) as conn:
            logical = snap(conn)
        assert_abnormal_rollback(app, {'engine': 'postgresql', 'port': port, 'password': app_secret}, logical)
        dump = RUN / 'postgres.dump'
        pgpass.write_text(f'127.0.0.1:{port}:*:prts_app:{app_secret}\n', encoding='ascii')
        os.environ['PGPASSFILE'] = str(pgpass)
        tools = ('-h', '127.0.0.1', '-p', port, '-U', 'prts_app', '-w')
        timed(timings, 'backup', lambda: run_tool('pg_dump', *tools, '-Fc', '-f', dump, 'prts_test'))
        timed(timings, 'restore', lambda: run_tool('pg_restore', *tools, '--exit-on-error', '--single-transaction',
                                                  '-d', 'prts_restore', dump))
        with closing(app('prts_restore')) as conn:
            assert snap(conn) == logical
    finally:
        os.environ.pop('PGPASSFILE', None)
        if pgpass.exists():
            pgpass.unlink()
        stop.set()
        worker.join(2)
        stop_pg(process, port)
    process = timed(timings, 'start', lambda: start_pg(port, admin))
    try:
        with closing(app()) as conn:
            assert snap(conn) == logical
    finally:
        stop_pg(process, port)
    controlled_recovery = None
    if '--recovery' in sys.argv:
        guard(start=True)
        process = start_pg(port, admin)
        try:
            with closing(admin(port)) as conn:
                assert conn.execute("SELECT COUNT(*) FROM pg_stat_activity WHERE backend_type='client backend' "
                                    'AND pid<>pg_backend_pid()').fetchone()[0] == 0
                conn.execute('CHECKPOINT')
            run_tool('pg_ctl', '-D', CLUSTER, '-w', '-m', 'immediate', 'stop')
            shutdown_exit = process.wait(timeout=20)
            process = start_pg(port, admin)
            with closing(app()) as conn:
                assert snap(conn) == logical
            controlled_recovery = {'quiescent_checkpoint': True, 'immediate_exit': shutdown_exit,
                                   'logical_hash_preserved': True}
        finally:
            if process.poll() is None:
                stop_pg(process, port)
    return {'raw_ms': timings, 'group_memory_samples': measured, 'idle_3s_samples': idle, 'rows_sha256': logical,
            'cluster_bytes': size(CLUSTER), 'clean_restart': True, 'port_released': True, 'abnormal_client_rollback': True,
            'controlled_server_recovery': controlled_recovery}


def benchmark_sqlite():
    path, copy = RUN / 'sqlite.db', RUN / 'sqlite-backup.db'
    times = {}

    def connect():
        conn = sqlite3.connect(path, timeout=4)
        conn.execute('PRAGMA synchronous=FULL')
        return conn

    stop, worker, measured = journal(os.getpid())
    try:
        with closing(timed(times, 'start', connect)) as conn:
            assert conn.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        sleep(3)
        idle = measured.copy()
        exercise(connect, 'sqlite', times)
        with closing(connect()) as src, closing(sqlite3.connect(copy)) as dest:
            logical = snap(src)
            timed(times, 'backup', lambda: src.backup(dest))
        with closing(sqlite3.connect(copy)) as source, closing(sqlite3.connect(RUN / 'sqlite-restore.db')) as dest:
            timed(times, 'restore', lambda: source.backup(dest))
            assert snap(dest) == logical and dest.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        with closing(timed(times, 'start', connect)) as base:
            assert snap(base) == logical
        assert_abnormal_rollback(connect, {'engine': 'sqlite', 'path': str(path)}, logical)
    finally:
        stop.set()
        worker.join(2)
    return {'raw_ms': times, 'group_memory_samples': measured, 'idle_3s_samples': idle, 'rows_sha256': logical,
            'db_bytes': path.stat().st_size, 'clean_reopen': True, 'abnormal_client_rollback': True}


def statistics_for(result):
    metrics = {}
    for key, sample in result['raw_ms'].items():
        ordered = sorted(sample)
        metrics[key] = {'n': len(ordered), 'p50': statistics.median(ordered), 'p95': ordered[(95 * len(ordered) + 99)//100 - 1]}
    result['metrics_ms'] = metrics
    result['sampled_peak_private_bytes'] = max((row['private_bytes'] for row in result['group_memory_samples']), default=None)


if __name__ == '__main__':
    if '--abnormal-client' in sys.argv:
        abnormal_client()
    guard(start=True)
    RUN.mkdir(exist_ok=False)
    secrets_dir = RUN / 'credentials'
    secrets_dir.mkdir()
    restrict_secret_dir(secrets_dir)
    os.environ['TEMP'] = os.environ['TMP'] = str(RUN)
    os.environ['PATH'] = os.pathsep.join((str(BIN), str(SYSTEM)))
    os.environ['PSYCOPG_IMPL'] = 'python'
    with os.add_dll_directory(str(BIN)):
        driver, libraries = exact_libpq()
        with (RUN / 'server.log').open('xb') as RUN_LOG:
            postgres = benchmark_pg(driver, secrets_dir)
        sqlite = benchmark_sqlite()
    assert postgres['rows_sha256'] == sqlite['rows_sha256']
    for result in (postgres, sqlite):
        statistics_for(result)
    report = {'postgresql': postgres, 'sqlite': sqlite, 'levels': ROWS, 'same_logical_data': True, 'loaded_dlls': libraries,
              'bytes': total_space()}
    destination = RUN / 'results.json'
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    guard()
    print(f'Validated {ROWS}, same logical data and restore hash {postgres["rows_sha256"]}; see {destination}')
