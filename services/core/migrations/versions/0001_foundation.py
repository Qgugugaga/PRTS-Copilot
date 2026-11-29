"""The I1 application identity, settings and migration records."""
from alembic import context, op
import sqlalchemy as sa

revision = '0001_foundation'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('app_meta',
                    sa.Column('singleton', sa.Boolean(), primary_key=True),
                    sa.Column('engine_id', sa.Uuid(), nullable=False),
                    sa.Column('application_version', sa.String(16), nullable=False),
                    sa.CheckConstraint('singleton', name='app_meta_one_row'),
                    schema='prts')
    op.create_table('settings',
                    sa.Column('singleton', sa.Boolean(), primary_key=True),
                    sa.Column('compact', sa.Boolean(), nullable=False),
                    sa.Column('revision', sa.BigInteger(), nullable=False),
                    sa.CheckConstraint('singleton AND revision >= 0', name='settings_one_row'),
                    schema='prts')
    op.create_table('migration_event',
                    sa.Column('revision', sa.String(32), primary_key=True),
                    sa.Column('applied_at', sa.DateTime(timezone=True),
                              server_default=sa.func.now(), nullable=False),
                    schema='prts')
    connection = op.get_bind()
    settings = context.config.attributes
    connection.execute(sa.text('INSERT INTO prts.app_meta VALUES (true, :engine, :version)'),
                       {'engine': settings['engine_id'], 'version': settings['application_version']})
    connection.execute(sa.text('INSERT INTO prts.settings VALUES (true, false, 0)'))
    connection.execute(sa.text('INSERT INTO prts.migration_event (revision) VALUES (:revision)'),
                       {'revision': revision})


def downgrade():
    raise RuntimeError('Downgrade requires the approved backup/restore procedure')
