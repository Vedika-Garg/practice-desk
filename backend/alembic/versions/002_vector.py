"""Enable PostgreSQL vector support without taking ownership of a shared extension."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade():
    # The database may have other applications that depend on this extension.
    return None
