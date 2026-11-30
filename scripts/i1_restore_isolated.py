"""Restore the pinned I1 synthetic dump into one new, bounded, independent cluster."""
from contextlib import closing
from hashlib import file_digest
import json
import os
import secrets
import socket
import stat
import subprocess
import sys
from threading import Event, Thread
from time import monotonic

import i1_b4_benchmark as pg
from i1_validate_desktop import FORMAL, GIB, ROOT, WORK, memory_available

sys.path.insert(0, str(ROOT / 'services/core'))
from postgres_runtime import ADMIN, APP, AUTH, DATABASE, credentials, exact_tools, load_driver
from windows_secret import current_user_sid, owner_only

TARGET = pg.LOCAL / 'b4-benchmark-restore-01'
SOURCE = WORK / 'postgresql'
BACKUP = WORK / 'p1-restore/run-01/source.backup'
BACKUP_HASH = 'd683fa84a37337737a22065af8165cbc6e74b2779e3762f604ff05407980e3c8'
BUDGET = 768 * 1024**2
RESERVE = 136 * 1024**2


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def checked_tree(root):
    def report_error(error):
        raise error

    for path in (root, *root.parents):
        if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError('The approved path traverses a Windows reparse point')
    for folder, dirs, files in root.walk(on_error=report_error):
        for name in (*dirs, *files):
            item = folder / name
            metadata = item.lstat()
            if metadata.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise RuntimeError('A Windows reparse point was found in a measured tree')
            if stat.S_ISREG(metadata.st_mode):
                yield item


def source_snapshot():
    return {path.relative_to(SOURCE).as_posix(): digest(path) for path in checked_tree(SOURCE)}


def full_bytes():
    roots = (pg.PG, pg.LOCAL / 'b4-sign', FORMAL, ROOT / 'data/i1/core-tmp', ROOT / 'logs/i1',
             *pg.LOCAL.glob('b4-benchmark*'))
    def sizes(root):
        for item in root.rglob('*'):
            try:
                metadata = item.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(metadata.st_mode):
                yield metadata.st_size
    return sum(size for root in roots for size in sizes(root))


class Sampling:
    def __init__(self):
        self.done = Event()
        self.over = Event()
        self.reason = None
        self.worker = Thread(target=self.run)
        self.rows = []

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.worker.join()

    def run(self):
        start = monotonic()
        try:
            while not self.done.is_set():
                disk = full_bytes()
                sample = pg.resource(os.getpid())
                self.rows.append({'elapsed_s': monotonic() - start, 'disk_bytes': disk, **sample})
                if disk >= BUDGET - 32 * 1024**2:
                    self.reason = 'B4 reserve reached'
                elif sample['available_bytes'] < GIB or sample['private_bytes'] > GIB:
                    self.reason = 'memory guard'
                if self.reason:
                    self.over.set()
                self.done.wait(.5)
        except OSError:
            self.reason = 'resource observation failed'
            self.over.set()

    def check(self):
        if self.over.is_set():
            raise RuntimeError(self.reason)


def manage(name, arguments, sample, timeout=20, allow_error=False):
    sample.check()
    command = [str(pg.BIN / f'{name}.exe'), *map(str, arguments)]
    with (TARGET / f'{name}.log').open('ab') as output:
        result = subprocess.run(command, cwd=TARGET, stdout=output, stderr=subprocess.STDOUT, timeout=timeout,
                                stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    sample.check()
    if result.returncode and not allow_error:
        raise RuntimeError(f'{name} failed with exit {result.returncode}')
    return result.returncode


def run_restore(sample, source_engine):
    os.environ.update(TEMP=str(TARGET), TMP=str(TARGET))
    driver = load_driver(pg.BIN)
    cluster = TARGET / 'cluster'
    scratch = TARGET / 'scratch'
    scratch.mkdir()
    owner_only(scratch, current_user_sid(), directory=True)
    admin_password, app_password = secrets.token_hex(24), secrets.token_hex(24)
    pwfile = scratch / 'init-password'
    try:
        pwfile.write_text(admin_password + '\n', encoding='ascii')
        manage('initdb', ('-D', cluster, '--username=prts_admin', '--auth=scram-sha-256',
                          '--encoding=UTF8', '--locale=C', f'--pwfile={pwfile}'), sample)
    finally:
        pwfile.unlink(missing_ok=True)
    (cluster / 'pg_hba.conf').write_text(AUTH, encoding='ascii')
    with closing(socket.socket()) as choose:
        choose.bind(('127.0.0.1', 0))
        port = choose.getsockname()[1]

    def connect(database='postgres', as_app=False):
        return driver.connect(host='127.0.0.1', port=port, dbname=database, autocommit=True,
                              user=APP if as_app else ADMIN, password=app_password if as_app else admin_password,
                              connect_timeout=2, options='-c statement_timeout=2000')

    def admin(active_port):
        if active_port != port:
            raise RuntimeError('Unexpected restore port')
        return connect()

    pg.RUN, pg.CLUSTER = TARGET, cluster
    with (TARGET / 'server.log').open('xb') as pg.RUN_LOG:
        server = pg.start_pg(port, admin)
        try:
            return restore_databases(sample, driver, connect, port, source_engine, scratch, admin_password, app_password)
        finally:
            pg.stop_pg(server, port)


def restore_databases(sample, driver, connect, port, source_engine, scratch, admin_password, app_password):
    good = DATABASE
    conflict = 'prts_restore_conflict'
    with closing(connect()) as db:
        db.execute(driver.sql.SQL('CREATE ROLE prts_app LOGIN PASSWORD {}').format(driver.sql.Literal(app_password)))
        for name in (good, conflict):
            if db.execute('SELECT 1 FROM pg_database WHERE datname=%s', (name,)).fetchone():
                raise RuntimeError('Refusing to overwrite an existing database')
            db.execute(driver.sql.SQL('CREATE DATABASE {}').format(driver.sql.Identifier(name)))
    args = ('-w', '-h', '127.0.0.1', '-p', port, '-U', ADMIN, '--exit-on-error', '--single-transaction')
    password_file = scratch / 'pgpass.conf'
    try:
        password_file.write_text(f'127.0.0.1:{port}:*:{ADMIN}:{admin_password}\n', encoding='ascii')
        os.environ['PGPASSFILE'] = str(password_file)
        with closing(connect(conflict)) as db:
            db.execute('CREATE SCHEMA prts')
            db.execute('CREATE TABLE prts.settings (sentinel integer PRIMARY KEY)')
            db.execute('INSERT INTO prts.settings VALUES (42)')
        toc = subprocess.check_output([str(pg.BIN / 'pg_restore.exe'), '--list', str(BACKUP)],
                                      cwd=TARGET, text=True, encoding='ascii', timeout=4)
        selected = [line for line in toc.splitlines() if ' ACL ' not in line and
                    (' TABLE prts app_meta ' in line or ' TABLE prts settings ' in line)]
        assert len(selected) == 2 and 'app_meta' in selected[0]
        toc_path = TARGET / 'conflict-toc.txt'
        toc_path.write_text('\n'.join(selected) + '\n', encoding='ascii')
        failure_exit = manage('pg_restore', (*args, '-L', toc_path, '-d', conflict, BACKUP), sample, allow_error=True)
        if failure_exit != 1:
            raise RuntimeError('The populated target should fail the transactional restore')
        with closing(connect(conflict)) as db:
            assert db.execute("SELECT to_regclass('prts.app_meta')").fetchone() == (None,)
            assert db.execute('SELECT sentinel FROM prts.settings').fetchone() == (42,)
        restore_exit = manage('pg_restore', (*args, '-d', good, BACKUP), sample)
    finally:
        os.environ.pop('PGPASSFILE', None)
        password_file.unlink(missing_ok=True)
    with closing(connect(good, as_app=True)) as db:
        assert db.execute('SELECT engine_id, application_version FROM prts.app_meta').fetchone() == (source_engine, '0.1.0')
        assert db.execute('SELECT compact, revision FROM prts.settings').fetchone() == (False, 14)
        assert db.execute('SELECT version_num FROM prts.alembic_version').fetchone() == ('0001_foundation',)
        assert db.execute('SELECT revision FROM prts.migration_event').fetchall() == [('0001_foundation',)]
        with db.transaction(force_rollback=True):
            row = db.execute('UPDATE prts.settings SET revision=revision+1 RETURNING revision').fetchone()
            assert row == (15,)
        try:
            db.execute('DELETE FROM prts.settings')
        except driver.errors.InsufficientPrivilege:
            pass
        else:
            raise AssertionError('Restored role could delete settings')
        assert db.execute('SELECT revision FROM prts.settings').fetchone() == (14,)
    return {'restore_exit': restore_exit, 'conflict_exit': failure_exit, 'transaction_rolled_back': True,
            'backup_verified': True, 'settings_revision': 14, 'schema': '0001_foundation',
            'engine_and_roles_verified': True, 'portable_logical_restore': True}


def main():
    if TARGET.exists() or (FORMAL / 'cluster/postmaster.pid').exists() or (SOURCE / 'cluster/postmaster.pid').exists():
        raise SystemExit('Require one new target and both existing databases stopped')
    before = full_bytes()
    if before + RESERVE > BUDGET or memory_available() < 3 * GIB // 2:
        raise SystemExit('The disk or memory admission guard refused the new restore instance')
    tools = exact_tools(ROOT)
    manifest = json.loads((ROOT / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    pin = next(entry['sha256'] for entry in manifest['files'] if entry['path'] == 'bin/pg_restore.exe')
    if tools != pg.BIN or digest(tools / 'pg_restore.exe') != pin or digest(BACKUP) != BACKUP_HASH:
        raise SystemExit('The pinned restore binary or synthetic archive differs')
    source = source_snapshot()
    if 'credentials.dpapi' not in source:
        raise SystemExit('The synthetic source credentials must already exist')
    engine_id, _, _ = credentials(SOURCE / 'credentials.dpapi', SOURCE / 'cluster')
    TARGET.mkdir()
    owner_only(TARGET, current_user_sid(), directory=True)
    sample = Sampling()
    try:
        with sample:
            result = run_restore(sample, engine_id)
    finally:
        (TARGET / 'resource-samples.json').write_text(json.dumps(sample.rows), encoding='utf-8')
    same = source == source_snapshot()
    if not same or (TARGET / 'cluster/postmaster.pid').exists() or full_bytes() >= BUDGET:
        raise RuntimeError('Final source, clean shutdown or resource comparison failed')
    sample.check()
    result.update(source_unchanged=same, shutdown_verified=True, start_bytes=before, reserve_bytes=RESERVE,
                  max_sample_bytes=max(row['disk_bytes'] for row in sample.rows), end_bytes=full_bytes(),
                  samples=len(sample.rows), min_available_bytes=min(row['available_bytes'] for row in sample.rows),
                  max_private_bytes=max(row['private_bytes'] for row in sample.rows))
    (TARGET / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
