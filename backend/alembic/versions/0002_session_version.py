"""Invalidate existing sign-ins when access or passwords change."""

import sqlalchemy as sa
from alembic import op

revision = "0002_session_version"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade():
    op.drop_column("users", "session_version")
