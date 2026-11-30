"""Run the frozen debug workbench against the one approved synthetic B4 cluster."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import time

from i1_b4_benchmark import Entry, GIB, KERNEL, Memory, ProcessMemory, ROOT, total_space as cached_b4_bytes

WORK = ROOT / '.cache/i1/b4-benchmark-final-01'
EXE = ROOT / 'build/i1/desktop-dev/target/x86_64-pc-windows-msvc/debug/prts-copilot.exe'
LOG = WORK / 'logs/core.jsonl'
BUDGET = 640 * 1024**2
FORMAL = ROOT / 'data/i1/postgresql'

KERNEL.GetProcessTimes.argtypes = (w.HANDLE, *(c.POINTER(w.FILETIME),) * 4)
KERNEL.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD))
KERNEL.TerminateProcess.argtypes = (w.HANDLE, w.UINT)
TCP = c.WinDLL('iphlpapi').GetExtendedTcpTable
TCP.argtypes = (c.c_void_p, c.POINTER(w.DWORD), w.BOOL, w.ULONG, c.c_int, w.ULONG)
TCP.restype = w.DWORD


class FixtureObservationError(RuntimeError):
    """A fixed, non-sensitive observation failure suitable for the evidence record."""


def metadata(pid):
    handle = KERNEL.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        created, exited, kernel, user = (w.FILETIME() for _ in range(4))
        if not KERNEL.GetProcessTimes(handle, c.byref(created), c.byref(exited), c.byref(kernel), c.byref(user)):
            return None
        if exited.dwLowDateTime or exited.dwHighDateTime:
            return None
        name = c.create_unicode_buffer(4096)
        size = w.DWORD(len(name))
        memory = ProcessMemory()
        memory.size = c.sizeof(memory)
        if not KERNEL.QueryFullProcessImageNameW(handle, 0, name, c.byref(size)):
            return None
        valid = KERNEL.K32GetProcessMemoryInfo(handle, c.byref(memory), memory.size)
        return {'pid': pid, 'path': name.value,
                'created': created.dwHighDateTime << 32 | created.dwLowDateTime,
                'cpu_100ns': (kernel.dwHighDateTime << 32 | kernel.dwLowDateTime)
                + (user.dwHighDateTime << 32 | user.dwLowDateTime),
                'private_bytes': memory.field8 if valid else None}
    finally:
        KERNEL.CloseHandle(handle)


def process_tree(root_pid):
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
    owned = {root_pid}
    while new := {pid for pid, parent in parents.items() if parent in owned} - owned:
        owned.update(new)
    rows = []
    for pid in sorted(owned):
        if item := metadata(pid):
            item['parent'] = parents.get(pid)
            rows.append(item)
    return rows


def listeners(owned):
    size = w.DWORD()
    TCP(None, c.byref(size), 0, 2, 3, 0)
    data = c.create_string_buffer(size.value)
    if TCP(data, c.byref(size), 0, 2, 3, 0):
        raise RuntimeError('Could not read IPv4 listener table')
    values = memoryview(data.raw).cast('I')
    rows = []
    for offset in range(1, 1 + values[0] * 6, 6):
        _, address, port, _, _, pid = values[offset:offset + 6]
        if pid in owned:
            rows.append({'address': socket.inet_ntoa(address.to_bytes(4, 'little')),
                         'port': socket.ntohs(port & 0xffff), 'pid': pid})
    return rows


def memory_available():
    status = Memory()
    status.length = c.sizeof(status)
    if not KERNEL.GlobalMemoryStatusEx(c.byref(status)):
        raise c.WinError(c.get_last_error())
    return status.field1


def alive(identities):
    return [pid for pid, stamp in identities if (item := metadata(pid)) and item['created'] == stamp]


def total_space():
    return cached_b4_bytes() + sum(path.stat().st_size for directory in (FORMAL, ROOT / 'data/i1/core-tmp', ROOT / 'logs/i1')
                                  for path in directory.rglob('*') if path.is_file())


def preflight():
    current = total_space()
    if not WORK.exists():
        # This cluster's measured footprint is about 51 MiB. Allow another 32 MiB of WAL,
        # 14 MiB for the same-cluster restore database and 8 MiB for logs/dump/temp.
        estimate = 105 * 1024**2
        if current + estimate > BUDGET:
            raise RuntimeError('B4 lacks space for the new isolated cluster and restore')
        WORK.mkdir()
        (WORK / 'validation.txt').write_bytes(b'REVIEW-I1-0003\n')
    if WORK.resolve() != WORK or (WORK / 'validation.txt').read_bytes() != b'REVIEW-I1-0003\n':
        raise RuntimeError('Unexpected isolation root')
    if memory_available() < 3 * GIB // 2 or current >= BUDGET:
        raise RuntimeError('Resource guard blocked validation startup')
    if (FORMAL / 'cluster/postmaster.pid').exists():
        raise RuntimeError('Formal PostgreSQL must remain stopped during the isolated test')
    if (WORK / 'postgresql/cluster/postmaster.pid').exists() or any((WORK / item).exists() for item in
            ('stop-request', 'fixture-locked', 'fixture-close')):
        raise RuntimeError('An unfinished isolated run requires review')


def read_until(path, text, seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if path.exists() and text in path.read_bytes():
            return
        time.sleep(.015)
    raise RuntimeError('Isolated fixture did not observe a required lifecycle marker')


def isolated_postgres(child_pid):
    sys.path.insert(0, str(ROOT / 'services/core'))
    from postgres_runtime import ADMIN, DATABASE, credentials, exact_tools, load_driver
    cluster = WORK / 'postgresql/cluster'
    fields = (cluster / 'postmaster.pid').read_text().splitlines()
    owned = {x['pid'] for x in process_tree(child_pid)}
    if (Path(fields[1]).resolve() != cluster or fields[5] != '127.0.0.1'
            or int(fields[0]) not in owned):
        raise RuntimeError('Could not confirm ownership of the synthetic PostgreSQL')
    _, password, _ = credentials(cluster.parent / 'credentials.dpapi', cluster)
    location = exact_tools(ROOT)
    return cluster, fields, password, location, load_driver(location)


def locked_write(folder, child_pid):
    from postgres_runtime import ADMIN, DATABASE
    out = folder / 'stdout.log'
    read_until(out, b'I1_LOCK_READY', 29)
    _, fields, password, _, driver = isolated_postgres(child_pid)
    with closing(driver.connect(host='127.0.0.1', port=int(fields[3]), user=ADMIN,
                                password=password, dbname=DATABASE, connect_timeout=2)) as lock, closing(
            driver.connect(host='127.0.0.1', port=int(fields[3]), user=ADMIN,
                           password=password, dbname=DATABASE, connect_timeout=2, autocommit=True)) as observer:
        lock.execute('LOCK TABLE prts.settings IN SHARE MODE')
        (WORK / 'fixture-locked').write_text('synthetic', encoding='ascii')
        try:
            limit = time.monotonic() + 2
            wait = False
            while not wait and time.monotonic() < limit:
                wait = observer.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE usename = 'prts_app' "
                    "AND wait_event_type = 'Lock' AND query LIKE 'UPDATE prts.settings%')").fetchone()[0]
                if not wait:
                    time.sleep(.015)
            if not wait:
                raise RuntimeError('No actual blocked application UPDATE')
            (WORK / 'fixture-close').write_text('synthetic', encoding='ascii')
            read_until(out, b'I1_NEW_WRITE_REFUSED', .85)
            lock.commit()
            return True
        finally:
            (WORK / 'fixture-locked').unlink(missing_ok=True)
            (WORK / 'fixture-close').unlink(missing_ok=True)


def database_interruption(folder, child_pid):
    out = folder / 'stdout.log'
    read_until(out, b'I1_READY ', 29)
    cluster, old, _, location, _ = isolated_postgres(child_pid)
    original = metadata(int(old[0]))
    if original is None:
        raise FixtureObservationError('Cannot identify the original PostgreSQL creation time')
    started = time.monotonic()
    command = [str(location / 'pg_ctl.exe'), '-D', str(cluster), '-w', '-t', '5', '-m', 'immediate', 'stop']
    with (folder / 'fixture-pgctl.log').open('xb') as evidence:
        subprocess.run(command, cwd=WORK, stdin=subprocess.DEVNULL, stdout=evidence, stderr=subprocess.STDOUT,
                       timeout=8, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    until = time.monotonic() + 2
    owner = (original['pid'], original['created'])
    while alive([owner]) and time.monotonic() < until:
        time.sleep(.025)
    if alive([owner]):
        raise FixtureObservationError('The original synthetic database is still running after pg_ctl')
    interrupted = time.monotonic()
    recovered = None
    until = interrupted + 25
    while time.monotonic() < until:
        try:
            fields = (cluster / 'postmaster.pid').read_text().splitlines()
        except FileNotFoundError:
            fields = []
        if len(fields) >= 8 and fields[0] != old[0] and fields[7].strip() == 'ready':
            recovered = time.monotonic()
            break
        time.sleep(.25)
    if recovered is None:
        raise FixtureObservationError('No replacement PostgreSQL became ready within the isolated deadline')
    read_until(out, b'I1_SAMPLE ', 36)
    _, current, _, _, _ = isolated_postgres(child_pid)
    if current[:1] == old[:1]:
        raise RuntimeError('Isolated database owner PID did not change')
    (folder / 'fixture-pgctl.json').write_text(json.dumps({
        'command': command, 'exit': 0, 'prior_pid': int(old[0]), 'recovered_pid': int(current[0]),
        'prior_port': int(old[3]), 'recovered_port': int(current[3]),
        'pgctl_duration_ms': round(1000 * (interrupted - started)),
        'postgres_ready_after_confirmed_stop_ms': round(1000 * (recovered - interrupted)),
    }, indent=2), encoding='utf-8')
    return True


def core_interruption(folder, child_pid):
    out = folder / 'stdout.log'
    read_until(out, b'I1_READY ', 29)
    _, database, _, _, _ = isolated_postgres(child_pid)
    processes = process_tree(child_pid)
    python = {item['pid'] for item in processes if Path(item['path']).name.casefold() == 'python.exe'}
    old_port, = listeners(python)
    core, = [item for item in processes if item['pid'] == old_port['pid']]
    if old_port['address'] != '127.0.0.1' or int(database[0]) not in {p['pid'] for p in process_tree(core['pid'])}:
        raise RuntimeError('Core could not be bound to the isolated database and desktop')
    handle = KERNEL.OpenProcess(0x1000 | 1, False, core['pid'])
    if not handle:
        raise c.WinError(c.get_last_error())
    try:
        created, exited, kernel, user = (w.FILETIME() for _ in range(4))
        if (not KERNEL.GetProcessTimes(handle, c.byref(created), c.byref(exited), c.byref(kernel), c.byref(user))
                or (created.dwHighDateTime << 32 | created.dwLowDateTime) != core['created']):
            raise RuntimeError('Creation time could not be matched on the isolated Core handle')
        if not KERNEL.TerminateProcess(handle, 29):
            raise c.WinError(c.get_last_error())
    finally:
        KERNEL.CloseHandle(handle)
    read_until(out, b'I1_SAMPLE ', 40)
    _, after, _, _, _ = isolated_postgres(child_pid)
    python = {item['pid'] for item in process_tree(child_pid) if Path(item['path']).name.casefold() == 'python.exe'}
    new_port, = listeners(python)
    if new_port['pid'] == core['pid'] or after[0] == database[0]:
        raise RuntimeError('An isolated Core or database process was not replaced')
    (folder / 'fixture-core.json').write_text(json.dumps({
        'terminated_core': core['pid'], 'core_created': core['created'], 'exit_injected': 29,
        'previous_core_port': old_port['port'], 'new_core_port': new_port['port'], 'new_core': new_port['pid'],
        'prior_database': int(database[0]), 'new_database': int(after[0])}, indent=2), encoding='utf-8')
    return True


def duplicate_instance(folder, child_pid):
    read_until(folder / 'stdout.log', b'I1_READY ', 29)
    original, database, _, _, _ = isolated_postgres(child_pid)
    before = {(row['pid'], row['port']) for row in listeners({p['pid'] for p in process_tree(child_pid)})}
    command = [str(EXE), '--i1-validation', '3']
    with (folder / 'duplicate.log').open('xb') as output:
        child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=output, stderr=output)
        code = child.wait(timeout=5)
    _, current, _, _, _ = isolated_postgres(child_pid)
    after = {(row['pid'], row['port']) for row in listeners({p['pid'] for p in process_tree(child_pid)})}
    if code != 0 or len(before) != 2 or before != after or current[:4] != database[:4]:
        raise RuntimeError('The duplicate did not preserve the single desktop and database')
    if original != WORK / 'postgresql/cluster' or (folder / 'duplicate.log').stat().st_size:
        raise RuntimeError('The duplicate produced unexpected startup activity')
    (folder / 'duplicate-check.json').write_text(json.dumps({
        'command': command, 'duplicate_pid': child.pid, 'exit': code,
        'original_listeners_preserved': True, 'database_identity_preserved': True}, indent=2), encoding='utf-8')
    return True


def database_restore(folder, child_pid):
    sys.path.insert(0, str(ROOT / 'services/core'))
    from postgres_runtime import ADMIN, DATABASE, credentials
    from windows_secret import current_user_sid, owner_only
    read_until(folder / 'stdout.log', b'I1_READY ', 29)
    cluster, fields, password, location, driver = isolated_postgres(child_pid)
    with closing(driver.connect(host='127.0.0.1', port=int(fields[3]), user=ADMIN,
                                password=password, dbname=DATABASE, autocommit=True, connect_timeout=2)) as measure:
        source_bytes = measure.execute('SELECT pg_database_size(current_database())').fetchone()[0]
    # Reserve two WAL segments and space for the new database, dump and evidence.
    if total_space() + 2 * source_bytes + 35 * 1024**2 > BUDGET:
        raise RuntimeError('Insufficient B4 headroom for the isolated restore')
    manifest = json.loads((ROOT / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    pins = {entry['path']: entry['sha256'] for entry in manifest['files']}
    for name in ('pg_dump.exe', 'pg_restore.exe'):
        with (location / name).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != pins['bin/' + name]:
                raise RuntimeError('Unapproved PostgreSQL backup tool')
    port = int(fields[3])
    restore = 'prts_validation_restore'
    engine, _, app_password = credentials(cluster.parent / 'credentials.dpapi', cluster)

    def connection(database, user=ADMIN, secret=password, write=False):
        return closing(driver.connect(host='127.0.0.1', port=port, user=user, password=secret, dbname=database,
                                      autocommit=True, connect_timeout=2,
                                      options=None if write else '-c default_transaction_read_only=on'))

    def state(db):
        return (db.execute('SELECT engine_id, application_version FROM prts.app_meta').fetchone(),
                db.execute('SELECT compact, revision FROM prts.settings').fetchone(),
                db.execute('SELECT version_num FROM prts.alembic_version').fetchone()[0])

    with connection(DATABASE) as source, connection('postgres', write=True) as admin:
        expected = state(source)
        if expected[0][0] != engine or expected[2] != '0001_foundation':
            raise RuntimeError('Source engine or revision mismatch')
        if admin.execute('SELECT 1 FROM pg_database WHERE datname = %s', (restore,)).fetchone():
            raise RuntimeError('Refusing to overwrite a previous backup restore target')
        admin.execute(driver.sql.SQL('CREATE DATABASE {}').format(driver.sql.Identifier(restore)))
    with connection(DATABASE, 'prts_app', app_password, write=True) as restricted:
        try:
            restricted.execute('CREATE TABLE prts.permission_probe (id int)')
        except driver.errors.InsufficientPrivilege:
            least_privilege = True
        else:
            restricted.execute('DROP TABLE prts.permission_probe')
            raise RuntimeError('The app role unexpectedly has schema creation privilege')
    scratch = folder / 'private-scratch'
    scratch.mkdir()
    owner_only(scratch, current_user_sid(), directory=True)
    password_file = scratch / 'pgpass.conf'
    backup = folder / 'source.backup'
    arguments = ['-w', '-h', '127.0.0.1', '-p', str(port), '-U', ADMIN]
    commands = [[str(location / 'pg_dump.exe'), *arguments, '-Fc', '-f', str(backup), DATABASE],
                [str(location / 'pg_restore.exe'), *arguments, '--exit-on-error', '--single-transaction',
                 '-d', restore, str(backup)]]
    try:
        password_file.write_text(f'127.0.0.1:{port}:*:{ADMIN}:{password}\n', encoding='ascii')
        env = dict(os.environ, PGPASSFILE=str(password_file), TEMP=str(scratch), TMP=str(scratch))
        with (folder / 'backup-restore.log').open('xb') as log:
            for command in commands:
                subprocess.run(command, cwd=WORK, env=env, stdin=subprocess.DEVNULL, stdout=log,
                               stderr=subprocess.STDOUT, timeout=12, check=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
    finally:
        password_file.unlink(missing_ok=True)
    with connection(DATABASE) as source, connection(restore) as copy:
        matches = state(copy) == expected and state(source) == expected
    if not matches:
        raise RuntimeError('Restored engine, settings or schema does not match the source')
    with backup.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    (folder / 'restore-check.json').write_text(json.dumps({
        'source_remained_identical': True, 'restore_target': restore, 'engine_verified': True,
        'settings_revision': expected[1][1], 'schema': expected[2], 'least_privilege_verified': least_privilege,
        'commands': commands, 'exit': 0, 'backup_sha256': digest,
    }, indent=2), encoding='utf-8')
    return True


def one(folder, seconds, digest, fixture_kind=None, executable=EXE):
    folder.mkdir()
    initial_log_size = LOG.stat().st_size if LOG.exists() else 0
    seen, ports, private, ready_private = set(), set(), [], []
    stop_reason = None
    non_loopback = False
    peak_disk = 0
    started = time.monotonic()
    ready_before = None
    next_budget = started
    cmd = [str(executable), '--i1-validation', 'pending' if fixture_kind == 'pending' else str(seconds)]
    with ThreadPoolExecutor(max_workers=1) as workers, (folder / 'stdout.log').open('xb') as out, (
            folder / 'stderr.log').open('xb') as err, (
            folder / 'samples.jsonl').open('x', encoding='utf-8') as samples:
        child = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        fixture = None
        if fixture_kind:
            sys.path.insert(0, str(ROOT / 'services/core'))
            action = {'pending': locked_write, 'recovery': database_interruption, 'restore': database_restore,
                      'core-crash': core_interruption, 'duplicate': duplicate_instance}[fixture_kind]
            fixture = workers.submit(action, folder, child.pid)
        while child.poll() is None:
            now = time.monotonic()
            tree = process_tree(child.pid)
            owned = {row['pid'] for row in tree}
            seen.update((row['pid'], row['created']) for row in tree)
            current_ports = listeners(owned)
            ports.update((p['pid'], p['port']) for p in current_ports)
            non_loopback |= any(p['address'] != '127.0.0.1' for p in current_ports)
            available = memory_available()
            used = sum(row['private_bytes'] or 0 for row in tree)
            private.append(used)
            if ready_before is not None:
                ready_private.append(used)
            elif b'I1_READY ' in (folder / 'stdout.log').read_bytes():
                ready_before = now
            if available < GIB:
                stop_reason = 'system available memory below 1 GiB'
            if used > GIB:
                stop_reason = 'owned private memory above 1 GiB'
            if now >= next_budget:
                next_budget = now + 2
                peak_disk = max(peak_disk, total_space())
                if peak_disk >= BUDGET - 2 * 1024**2:
                    stop_reason = 'B4 disk guard reserve reached'
            if now - started > seconds + 75:
                stop_reason = 'validation deadline'
            if stop_reason and not (WORK / 'stop-request').exists():
                (WORK / 'stop-request').write_text(stop_reason, encoding='ascii')
            samples.write(json.dumps({'elapsed_s': now - started, 'available_bytes': available,
                                      'private_bytes': used, 'processes': tree, 'listeners': current_ports,
                                      'stop_reason': stop_reason}) + '\n')
            samples.flush()
            if now - started > seconds + 105:
                raise RuntimeError('The isolated signal did not close the workbench; no force termination')
            time.sleep(.15 if seconds < 30 else 2)
        try:
            fixture_pass = fixture.result() if fixture else None
            fixture_error = None
        except Exception as error:
            fixture_pass = False
            fixture_error = str(error) if isinstance(error, FixtureObservationError) else type(error).__name__
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and (survivors := alive(seen)):
        time.sleep(.10)
    survivors = alive(seen)
    remaining = sorted((p['pid'], p['port']) for p in listeners({pid for pid, _ in seen})
                       if (p['pid'], p['port']) in ports)
    stdout = (folder / 'stdout.log').read_text(encoding='utf-8')
    lines = stdout.splitlines()
    ready = next((line.split()[1:] for line in lines if line.startswith('I1_READY ')), [])
    last = [line.split()[1:] for line in lines if line.startswith('I1_SAMPLE ')]
    with LOG.open('rb') as stream:
        stream.seek(initial_log_size)
        events = [json.loads(line) for line in stream]
    codes = [item['code'] for item in events]
    ordered = ['writes_disabled', 'transactions_drained', 'postgres_stopped', 'core_stopped']
    iterator = iter(codes)
    ack = all(code in iterator for code in ordered)
    result = {'argv': cmd, 'sha256': digest, 'elapsed_s': time.monotonic() - started,
              'exit': child.returncode, 'ready_elapsed_ms': int(ready[0]) if ready else None,
              'read_revision': int(ready[1]) if ready else None,
              'stored_revision': int(ready[2]) if ready else None,
              'actual_ready_duration_ms': int(last[-1][0]) if last else None,
              'samples': len(private), 'ready_samples': len(ready_private),
              'peak_private_bytes': max(private, default=0),
              'ready_private_p50_bytes': statistics.median(ready_private) if ready_private else None,
              'ready_private_p95_bytes': sorted(ready_private)[(len(ready_private) * 95 + 99) // 100 - 1]
              if ready_private else None,
              'listeners': sorted(ports), 'remaining': remaining, 'survivors': survivors,
              'non_loopback_observed': non_loopback, 'core_events': codes, 'stop_reason': stop_reason,
              'fixture': fixture_kind, 'peak_disk_sample_bytes': max(peak_disk, total_space()),
              'fixture_pass': fixture_pass, 'fixture_error': fixture_error}
    evidence = (fixture_pass and 'I1_PENDING_WRITE_COMMITTED' in lines and 'I1_NEW_WRITE_REFUSED' in lines
                if fixture_kind == 'pending' else bool(ready and last) and int(last[-1][0]) >= seconds * 1000)
    if fixture_kind == 'recovery':
        evidence = evidence and fixture_pass and codes.count('postgres_ready') == 2 and 'postgres_unavailable' in codes
    if fixture_kind in ('restore', 'core-crash', 'duplicate'):
        evidence = evidence and fixture_pass
    result['pass'] = (child.returncode == 0 and evidence
                      and not survivors and not remaining and not non_loopback and len({p for _, p in ports}) >= 2
                      and 'I1_STOPPING' in lines and 'I1_CLOSE CONFIRMED' in lines
                      and ack and not stop_reason and not (WORK / 'postgresql/cluster/postmaster.pid').exists())
    (folder / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch')
    fixtures = {'pending': 3, 'recovery': 35, 'restore': 35, 'core-crash': 35, 'duplicate': 8}
    parser.add_argument('phase', choices=('smoke', 'ten', 'stable', *fixtures))
    parser.add_argument('sha256')
    parser.add_argument('--clean-output', action='store_true')
    args = parser.parse_args()
    if not args.batch.isascii() or not args.batch.replace('-', '').isalnum():
        raise SystemExit('Invalid evidence label')
    executable = EXE
    if args.clean_output:
        if args.phase != 'smoke':
            parser.error('The clean output comparison only supports smoke validation')
        build = ROOT / 'build/i1/desktop-dev'
        executable = build / 'clean-target' / EXE.relative_to(build / 'target')
    with executable.open('rb') as binary:
        digest = hashlib.file_digest(binary, 'sha256').hexdigest()
    if digest != args.sha256:
        raise SystemExit('The development executable hash differs')
    preflight()
    evidence = WORK / args.batch
    evidence.mkdir()
    for run in range(10 if args.phase == 'ten' else 1):
        duration = 1800 if args.phase == 'stable' else fixtures.get(args.phase, 3)
        fixture = args.phase if args.phase in fixtures else None
        result = one(evidence / f'run-{run + 1:02}', duration, digest, fixture, executable)
        print(json.dumps({k: result[k] for k in ('pass', 'exit', 'ready_elapsed_ms', 'actual_ready_duration_ms',
                                                 'peak_private_bytes', 'ready_private_p95_bytes')}), flush=True)
        if not result['pass']:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
