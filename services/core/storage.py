"""Project PostgreSQL schema migration and revision-checked local settings."""
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

REVISION = '0001_foundation'
REQUIRED_TABLES = {'app_meta', 'settings', 'migration_event', 'alembic_version'}


class StorageMismatch(RuntimeError):
    pass


def verify(connection, engine_id: UUID):
    revision = MigrationContext.configure(connection, opts={'version_table_schema': 'prts'}).get_current_heads()
    if revision != (REVISION,):
        raise StorageMismatch('Unsupported PostgreSQL application revision')
    try:
        actual = connection.execute(text('SELECT engine_id FROM prts.app_meta WHERE singleton')).scalar_one()
    except SQLAlchemyError as error:
        raise StorageMismatch('Missing or unreadable PostgreSQL engine identity') from error
    if actual != engine_id:
        raise StorageMismatch('Unexpected PostgreSQL engine identity')


def migrate(engine, engine_id: UUID, application_version: str):
    with engine.begin() as connection:
        connection.execute(text('SELECT pg_advisory_xact_lock(1472785401)'))
        connection.execute(text('CREATE SCHEMA IF NOT EXISTS prts'))
        tables = set(inspect(connection).get_table_names(schema='prts'))
        if tables:
            if tables != REQUIRED_TABLES:
                raise StorageMismatch('Incomplete PostgreSQL application schema')
            verify(connection, engine_id)
            return
        config = Config()
        config.set_main_option('script_location', str(Path(__file__).with_name('migrations')))
        config.attributes.update(connection=connection, engine_id=engine_id,
                                 application_version=application_version)
        command.upgrade(config, REVISION)
        verify(connection, engine_id)


def read_settings(connection, engine_id: UUID):
    verify(connection, engine_id)
    return dict(connection.execute(text(
        'SELECT compact, revision FROM prts.settings WHERE singleton')).mappings().one())


def update_settings(connection, engine_id: UUID, revision: int, compact: bool):
    verify(connection, engine_id)
    return connection.execute(text(
        'UPDATE prts.settings SET compact = :compact, revision = revision + 1 '
        'WHERE singleton AND revision = :revision RETURNING revision'),
        {'compact': compact, 'revision': revision}).scalar_one_or_none()
