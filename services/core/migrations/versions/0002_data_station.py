"""Versioned season data and independent personal profiles."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0002_data_station'
down_revision = '0001_foundation'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('catalog_version',
                    sa.Column('version', sa.String(64), primary_key=True),
                    sa.Column('packet', JSONB(), nullable=False),
                    sa.Column('label', sa.String(80), nullable=False),
                    sa.Column('kind', sa.String(12), nullable=False),
                    schema='prts')
    op.create_table('catalog_state',
                    sa.Column('singleton', sa.Boolean(), primary_key=True),
                    sa.Column('version', sa.String(64), sa.ForeignKey('prts.catalog_version.version')),
                    sa.CheckConstraint('singleton', name='catalog_state_one_row'), schema='prts')
    op.execute('INSERT INTO prts.catalog_state VALUES (true, NULL)')
    op.create_table('personal_profile',
                    sa.Column('profile_id', sa.String(64), primary_key=True),
                    sa.Column('packet', JSONB(), nullable=False),
                    sa.Column('revision', sa.BigInteger(), nullable=False),
                    sa.Column('version', sa.String(64), sa.ForeignKey('prts.catalog_version.version'),
                              nullable=False),
                    sa.CheckConstraint('revision >= 1', name='profile_positive_revision'),
                    schema='prts')
    op.execute("INSERT INTO prts.migration_event (revision) VALUES ('0002_data_station')")


def downgrade():
    raise RuntimeError('Use isolated I1 storage or the approved backup/restore procedure')
