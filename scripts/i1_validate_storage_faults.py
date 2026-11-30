"""Check storage rejection in the frozen workbench using reversible synthetic faults."""
import argparse
from contextlib import closing, contextmanager
from hashlib import file_digest
import json
from pathlib import Path
import socket
import stat
import subprocess
import sys
from time import monotonic, sleep
from uuid import UUID, uuid4

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

import i1_b4_benchmark as pg
from i1_restore_isolated import TARGET as RESTORE, BUDGET, digest, full_bytes
from i1_validate_desktop import EXE, FORMAL, GIB, LOG, ROOT, WORK, alive, listeners, memory_available, process_tree

EVIDENCE = WORK / 'p1-storage-faults-0005'
ISOLATED = WORK / 'postgresql'
FROZEN = '7aa92834d115a7a01d648acd1722e85415c5563981223980f6194cbe4358c6c8'
sys.path.insert(0, str(ROOT / 'services/core'))
from postgres_runtime import ADMIN, DATABASE, credentials, exact_tools, load_driver
from storage import StorageMismatch, migrate, read_settings


def regular(path):
    item = path.lstat()
    if not stat.S_ISREG(item.st_mode) or item.st_nlink != 1 or item.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError('The approved synthetic fixture path is not an ordinary single-link file')
    return item


def snapshot(path):
    regular(path)
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


@contextmanager
def controlled_fault(path, payload):
    before = snapshot(path)
    saved = path.with_name(path.name + '.review-0005-original')
    if saved.exists():
        raise RuntimeError('Existing backup preserved; manual inspection required')
    path.rename(saved)
    try:
        if payload is not None:
            with path.open('xb') as stream:
                stream.write(payload)
        yield
    finally:
        if path.exists():
            regular(path)
            if payload is None or path.read_bytes() != payload:
                raise RuntimeError('An unexpected file appeared; preserved the original backup')
            path.unlink()
        if snapshot(saved) != before:
            raise RuntimeError('Synthetic original changed before restoration')
        saved.rename(path)
        if snapshot(path) != before:
            raise RuntimeError('Synthetic original differs after restoration')


def stage_is_offline():
    stopped = not any(path.exists() for path in (
        FORMAL / 'cluster/postmaster.pid', ISOLATED / 'cluster/postmaster.pid', RESTORE / 'cluster/postmaster.pid'))
    if not stopped or memory_available() < 3 * GIB // 2:
        raise RuntimeError('Concurrent instance or memory guard')
    total = full_bytes()
    if total + 4 * 1024**2 >= BUDGET or total - pg.size(RESTORE) + 4 * 1024**2 >= 640 * 1024**2:
        raise RuntimeError('The isolated fault tests require unused capacity under both bounds')


def probe(folder, may_start_postgres=False):
    before = LOG.stat().st_size
    seen, ports = set(), set()
    postgres_owned = False
    max_bytes = 0
    start = monotonic()
    with (folder / 'stdout.log').open('xb') as out, (folder / 'stderr.log').open('xb') as err:
        app = subprocess.Popen([str(EXE), '--i1-validation', '3'], cwd=ROOT, stdout=out, stderr=err,
                               stdin=subprocess.DEVNULL)
        try:
            while app.poll() is None:
                own = process_tree(app.pid)
                pids = {item['pid'] for item in own}
                seen.update((item['pid'], item['created']) for item in own)
                for observation in listeners(pids):
                    if observation['address'] != '127.0.0.1':
                        raise RuntimeError('Unexpected IPv4 listener')
                    ports.add((observation['pid'], observation['port']))
                postgres_owned |= any(Path(item['path']).name.casefold() == 'postgres.exe' for item in own)
                peak = full_bytes()
                max_bytes = max(max_bytes, peak)
                if peak >= BUDGET - 4 * 1024**2 or memory_available() < GIB or monotonic() - start >= 50:
                    raise RuntimeError('Resource or application deadline')
                sleep(.5)
        finally:
            if app.poll() is None:
                # Keep the temporary fixture in place until the independent built-in timeout exits.
                app.wait(timeout=32)
    for _ in range(20):
        if not alive(seen):
            break
        sleep(.1)
    remaining = [(item['pid'], item['port']) for item in listeners({pid for pid, _ in seen})
                 if (item['pid'], item['port']) in ports]
    with LOG.open('rb') as evidence:
        evidence.seek(before)
        events = [json.loads(line)['code'] for line in evidence]
    output = (folder / 'stdout.log').read_text(encoding='utf-8')
    result = {'app_exit': app.returncode, 'elapsed_ms': round((monotonic() - start) * 1000),
              'ready_seen': 'I1_READY' in output, 'normal_close_confirmed': 'I1_CLOSE CONFIRMED' in output,
              'events': events, 'listener_count': len(ports), 'unreleased_ports': len(remaining),
              'survivors': len(alive(seen)), 'postgres_started': postgres_owned, 'peak_sampled_b4_bytes': max_bytes}
    (folder / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if (app.returncode != 4 or result['ready_seen'] or not result['normal_close_confirmed'] or not ports
            or remaining or result['survivors'] or postgres_owned and not may_start_postgres
            or 'postgres_unavailable' not in events or 'postgres_ready' in events or 'settings_saved' in events
            or events[-1:] != ['core_stopped']):
        raise RuntimeError('Frozen application did not exhibit the expected storage protection')


HOT_FIELDS = {
    'wrong-engine': ('SELECT engine_id FROM prts.app_meta', 'UPDATE prts.app_meta SET engine_id=%s WHERE singleton',
                     UUID('39bc2922-ab98-4ce9-9b98-514d60d231f5')),
    'unknown-revision': ('SELECT version_num FROM prts.alembic_version', 'UPDATE prts.alembic_version SET version_num=%s',
                         'review_0005_wrong_revision'),
}


@contextmanager
def local_database(folder):
    stage_is_offline()
    _, password, _ = credentials(ISOLATED / 'credentials.dpapi', ISOLATED / 'cluster')
    driver = load_driver(exact_tools(ROOT))
    with closing(socket.socket()) as picker:
        picker.bind(('127.0.0.1', 0))
        port = picker.getsockname()[1]

    def connect(active_port, database='postgres'):
        if active_port != port:
            raise RuntimeError('Unexpected synthetic PostgreSQL port')
        return driver.connect(host='127.0.0.1', port=port, dbname=database, user=ADMIN, password=password,
                              autocommit=True, connect_timeout=2, options='-c statement_timeout=2000')

    pg.RUN, pg.CLUSTER = folder, ISOLATED / 'cluster'
    with (folder / 'local-server.log').open('ab') as pg.RUN_LOG:
        app = pg.start_pg(port, connect)
        try:
            with closing(connect(port, DATABASE)) as client:
                yield client, lambda name: connect(port, name)
        finally:
            pg.stop_pg(app, port)


def sql_fixture(folder, query, mutation, invalid):
    def read_state(db):
        return (db.execute(query).fetchone()[0],
                db.execute('SELECT compact,revision FROM prts.settings WHERE singleton').fetchone(),
                db.execute('SELECT revision FROM prts.migration_event').fetchall())

    with local_database(folder) as (db, _):
        initial = read_state(db)
        if initial[0] == invalid:
            raise RuntimeError('The synthetic fixture is already invalid')
        (folder / 'rollback-metadata.json').write_text(json.dumps(initial, default=str), encoding='utf-8')
        if db.execute(mutation, (invalid,)).rowcount != 1:
            raise RuntimeError('The synthetic fixture did not update exactly one row')
    try:
        probe(folder, may_start_postgres=True)
    finally:
        with local_database(folder) as (db, _):
            current = read_state(db)
            if current != (invalid, *initial[1:]):
                raise RuntimeError('Unexpected mutation; left the synthetic copy for inspection')
            if db.execute(mutation, (initial[0],)).rowcount != 1 or read_state(db) != initial:
                raise RuntimeError('Failed to restore the original synthetic metadata')
    (folder / 'logical-match.json').write_text('{"unchanged_except_reversible_fixture":true}\n', encoding='utf-8')


def migrations(folder):
    name = 'prts_migration_review'
    identity = uuid4()

    def ensure_unchanged(connect):
        with closing(connect(name)) as client:
            assert client.execute("SELECT to_regnamespace('prts')").fetchone() == (None,)
            assert client.execute('SELECT id FROM public.migration_sentinel').fetchone() == (42,)

    with local_database(folder) as (_, connect):
        with closing(connect('postgres')) as admin:
            if admin.execute('SELECT 1 FROM pg_database WHERE datname=%s', (name,)).fetchone():
                raise RuntimeError('The migration target already exists')
            admin.execute('CREATE DATABASE prts_migration_review')
        with closing(connect(name)) as client:
            client.execute('CREATE TABLE public.migration_sentinel (id integer PRIMARY KEY)')
            client.execute('INSERT INTO public.migration_sentinel VALUES (42)')

        def restricted():
            client = connect(name)
            client.execute('SET ROLE prts_app')
            client.autocommit = False
            return client

        denied = create_engine('postgresql+psycopg://', poolclass=NullPool, creator=restricted, hide_parameters=True)
        try:
            migrate(denied, identity, '0.1.0')
        except DBAPIError as error:
            assert error.orig.sqlstate == '42501'
        else:
            raise AssertionError('The application role unexpectedly ran the migration')
        finally:
            denied.dispose()
        ensure_unchanged(connect)

        def normal():
            client = connect(name)
            client.autocommit = False
            return client

        engine = create_engine('postgresql+psycopg://', poolclass=NullPool, creator=normal, hide_parameters=True)
        interrupted = False

        def cut_after_ddl(connection, _cursor, statement, *_):
            nonlocal interrupted
            if statement.lstrip().startswith('CREATE TABLE prts.settings'):
                interrupted = True
                connection.invalidate()
                raise RuntimeError('synthetic disconnect after physical DDL')

        try:
            event.listen(engine, 'after_cursor_execute', cut_after_ddl)
            try:
                migrate(engine, identity, '0.1.0')
            except RuntimeError as error:
                assert str(error) == 'synthetic disconnect after physical DDL'
            else:
                raise AssertionError('The staged disconnect did not abort the migration')
            finally:
                event.remove(engine, 'after_cursor_execute', cut_after_ddl)
            assert interrupted
            ensure_unchanged(connect)
            migrate(engine, identity, '0.1.0')
            migrate(engine, identity, '0.1.0')
            with engine.begin() as client:
                assert read_settings(client, identity) == {'compact': False, 'revision': 0}
                client.execute(text('ALTER TABLE prts.settings RENAME TO staged_corrupt_settings'))
            try:
                migrate(engine, identity, '0.1.0')
            except StorageMismatch:
                pass
            else:
                raise AssertionError('The migration accepted a corrupted schema')
            finally:
                with engine.begin() as client:
                    assert client.execute(text('SELECT compact, revision FROM prts.staged_corrupt_settings')).one() == (False, 0)
                    client.execute(text('ALTER TABLE prts.staged_corrupt_settings RENAME TO settings'))
                    assert read_settings(client, identity) == {'compact': False, 'revision': 0}
        finally:
            engine.dispose()
    (folder / 'migration-result.json').write_text(json.dumps({
        'permission_refused': True, 'physical_ddl_disconnected_and_rolled_back': True,
        'sentinel_preserved': True, 'initial_and_idempotent': True, 'corrupted_schema_refused': True,
        'end_bytes': full_bytes(),
    }, indent=2), encoding='utf-8')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument('--sql-metadata', action='store_true')
    modes.add_argument('--migration', action='store_true')
    options = cli.parse_args()
    for path in (ISOLATED, ISOLATED / 'cluster', WORK):
        if path.resolve(strict=True) != path or path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise SystemExit('Unexpected synthetic root path')
    marker = WORK / 'validation.txt'
    regular(marker)
    if any((WORK / value).exists() or (WORK / value).is_symlink()
           for value in ('fixture-locked', 'fixture-close', 'stop-request')):
        raise SystemExit('An earlier isolation control marker is still present')
    if digest(EXE) != FROZEN or marker.read_bytes() != b'REVIEW-I1-0003\n':
        raise SystemExit('Mismatched frozen binary or validation root')
    stage_is_offline()
    if options.migration:
        if full_bytes() - pg.size(RESTORE) + 18 * 1024**2 >= 640 * 1024**2:
            raise SystemExit('Insufficient original allowance for the additional logical database')
        evidence = EVIDENCE.with_name(EVIDENCE.name + '-migration')
        evidence.mkdir()
        migrations(evidence)
        print('Permission denial, physical DDL rollback, corrupt schema rejection and idempotence verified', flush=True)
        return
    evidence = EVIDENCE.with_name(EVIDENCE.name + '-sql') if options.sql_metadata else EVIDENCE
    evidence.mkdir()
    if options.sql_metadata:
        for name, fields in HOT_FIELDS.items():
            folder = evidence / name
            folder.mkdir()
            sql_fixture(folder, *fields)
            print(f'{name}: refused readiness, no settings write; original logical state verified', flush=True)
        return

    cases = [('credentials-missing', ISOLATED / 'credentials.dpapi', None),
             ('credentials-damaged', ISOLATED / 'credentials.dpapi', b'invalid local synthetic fixture'),
             ('incompatible-storage-version', ISOLATED / 'cluster/PG_VERSION', b'0\n')]
    for name, path, payload in cases:
        stage_is_offline()
        folder = evidence / name
        folder.mkdir()
        with controlled_fault(path, payload):
            probe(folder)
        print(f'{name}: refused readiness, no settings write; original hash verified', flush=True)


if __name__ == '__main__':
    main()
