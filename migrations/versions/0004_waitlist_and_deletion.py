"""Waitlist approval, and anonymous usage counts kept when an account is deleted.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Everyone who already has an account stays approved.
    op.add_column("users", sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table(
        "deleted_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("deleted_usage")
    op.drop_column("users", "approved")
