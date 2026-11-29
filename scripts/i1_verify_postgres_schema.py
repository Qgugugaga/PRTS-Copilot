"""Exercise the I1 Alembic schema against a new synthetic PostgreSQL instance."""
import argparse
from contextlib import closing
import hashlib
import json
import os
import secrets
import socket
import sys
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

import i1_b4_benchmark as local

sys.path.insert(0, str(local.ROOT / 'services/core'))
from storage import StorageMismatch, migrate, read_settings, update_settings


def verify_setup(psycopg, port, admin_password, app_secret, admin, secrets_dir):
    def engine_for(user, secret, db='prts_schema_test'):
        return create_engine('postgresql+psycopg://', poolclass=NullPool, creator=lambda: psycopg.connect(
            host='127.0.0.1', port=port, dbname=db, user=user, password=secret, connect_timeout=2))

    with closing(admin(port)) as connection:
        connection.execute(psycopg.sql.SQL('CREATE ROLE prts_app LOGIN PASSWORD {}').format(
            psycopg.sql.Literal(app_secret)))
        connection.execute('CREATE DATABASE prts_schema_test')
        connection.execute('CREATE DATABASE prts_schema_restore')
        connection.execute('CREATE DATABASE prts_schema_interruption')

    db_admin = engine_for('prts_admin', admin_password)
    db_app = engine_for('prts_app', app_secret)
    engine_id = uuid4()
    migrate(db_admin, engine_id, '0.1.0')
    migrate(db_admin, engine_id, '0.1.0')
    try:
        migrate(db_admin, uuid4(), '0.1.0')
    except StorageMismatch:
        pass
    else:
        raise AssertionError('The migration accepted a different database identity')
    with db_admin.begin() as connection:
        connection.execute(text('GRANT USAGE ON SCHEMA prts TO prts_app'))
        connection.execute(text('GRANT SELECT ON ALL TABLES IN SCHEMA prts TO prts_app'))
        connection.execute(text('GRANT UPDATE (compact, revision) ON prts.settings TO prts_app'))
    with db_app.begin() as connection:
        assert read_settings(connection, engine_id) == {'compact': False, 'revision': 0}
        assert update_settings(connection, engine_id, 0, True) == 1
        assert update_settings(connection, engine_id, 0, False) is None
    with db_app.connect() as connection:
        assert update_settings(connection, engine_id, 1, False) == 2
        connection.rollback()
    with db_app.begin() as connection:
        assert read_settings(connection, engine_id) == {'compact': True, 'revision': 1}
        try:
            connection.execute(text('DELETE FROM prts.app_meta'))
        except DBAPIError as error:
            if error.orig.sqlstate != '42501':
                raise
        else:
            raise AssertionError('App role could modify the engine identity')
    dump = local.RUN / 'schema.backup'
    pgpass = secrets_dir / 'pgpass.conf'
    pgpass.write_text(f'127.0.0.1:{port}:*:prts_admin:{admin_password}\n', encoding='ascii')
    os.environ['PGPASSFILE'] = str(pgpass)
    try:
        args = ('-w', '-h', '127.0.0.1', '-p', port, '-U', 'prts_admin')
        local.run_tool('pg_dump', *args, '-Fc', '-f', dump, 'prts_schema_test')
        local.run_tool('pg_restore', *args, '--exit-on-error', '--single-transaction',
                       '-d', 'prts_schema_restore', dump)
    finally:
        os.environ.pop('PGPASSFILE')
        pgpass.unlink()
    restored = engine_for('prts_admin', admin_password, 'prts_schema_restore')
    with restored.connect() as connection:
        assert read_settings(connection, engine_id) == {'compact': True, 'revision': 1}
    restored.dispose()
    interruption = engine_for('prts_admin', admin_password, 'prts_schema_interruption')
    with interruption.begin() as connection:
        connection.execute(text('CREATE TABLE public.keep_row (value int)'))
        connection.execute(text('INSERT INTO public.keep_row VALUES (42)'))
    try:
        migrate(interruption, engine_id, 'synthetic-version-column-overflow')
    except DBAPIError as error:
        if error.orig.sqlstate != '22001':
            raise
    else:
        raise AssertionError('Induced migration error did not abort')
    with interruption.connect() as connection:
        assert connection.execute(text("SELECT to_regnamespace('prts')")).scalar() is None
        assert connection.execute(text('SELECT value FROM public.keep_row')).scalar_one() == 42
    interruption.dispose()
    with db_admin.begin() as connection:
        connection.execute(text("UPDATE prts.alembic_version SET version_num = 'unsupported_test_revision'"))
    try:
        with db_app.begin() as connection:
            update_settings(connection, engine_id, 1, False)
    except StorageMismatch:
        pass
    else:
        raise AssertionError('The app wrote to an incompatible schema')
    with db_admin.begin() as connection:
        assert connection.execute(text('SELECT revision FROM prts.settings')).scalar_one() == 1
    db_app.dispose()
    db_admin.dispose()


def main(run):
    local.RUN = local.LOCAL / f'b4-benchmark-schema-{run:02}'
    local.CLUSTER = local.RUN / 'cluster'
    local.guard(start=True)
    manifest = json.loads((local.ROOT / 'reports/I1/B4-postgres-whitelist.json').read_text(encoding='utf-8'))
    expected = {row['path']: row['sha256'] for row in manifest['files']}
    for name in ('postgres', 'initdb', 'pg_ctl', 'pg_dump', 'pg_restore'):
        member = f'bin/{name}.exe'
        with (local.PG / member).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected[member]:
                raise ValueError('Installed PostgreSQL executable differs from the B4 whitelist')
    local.RUN.mkdir()
    secrets_dir = local.RUN / 'credentials'
    secrets_dir.mkdir()
    local.restrict_secret_dir(secrets_dir)
    os.environ.update(TEMP=str(local.RUN), TMP=str(local.RUN), PSYCOPG_IMPL='python',
                      PATH=os.pathsep.join((str(local.BIN), str(local.SYSTEM))))
    with os.add_dll_directory(str(local.BIN)):
        driver, _ = local.exact_libpq()
        admin_password, app_password = secrets.token_hex(24), secrets.token_hex(24)
        pwfile = secrets_dir / 'init-password'
        pwfile.write_text(admin_password + '\n', encoding='ascii')
        try:
            local.run_tool('initdb', '-D', local.CLUSTER, '--username=prts_admin',
                           '--auth=scram-sha-256', '--encoding=UTF8', '--locale=C', f'--pwfile={pwfile}')
        finally:
            pwfile.unlink()
        local.guard()
        (local.CLUSTER / 'pg_hba.conf').write_text(
            'host all prts_admin 127.0.0.1/32 scram-sha-256\n'
            'host prts_schema_test prts_app 127.0.0.1/32 scram-sha-256\n', encoding='ascii')
        with closing(socket.socket()) as picker:
            picker.bind(('127.0.0.1', 0))
            port = picker.getsockname()[1]

        def admin(active_port):
            return driver.connect(host='127.0.0.1', port=active_port, dbname='postgres',
                                  user='prts_admin', password=admin_password, autocommit=True, connect_timeout=2)

        with (local.RUN / 'server.log').open('xb') as local.RUN_LOG:
            server = local.start_pg(port, admin)
            try:
                verify_setup(driver, port, admin_password, app_password, admin, secrets_dir)
            finally:
                local.stop_pg(server, port)
    local.guard()
    result = ('Pass: initial and repeated migration, engine and schema rejection, settings revision conflict, '
              'rollback, app role privilege, isolated backup restore, migration transaction rollback, '
              'clean PostgreSQL exit and port release.')
    (local.RUN / 'results.txt').write_text(result + '\n', encoding='utf-8')
    print(result)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run', type=int, choices=range(1, 5))
    main(cli.parse_args().run)
