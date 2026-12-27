"""Baseline: the users and backtests tables.

Databases made before Alembic already have these tables, because the app used to
create them at startup. Existing tables are left exactly as they are.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("username", sa.String(), nullable=False),
            sa.Column("email", sa.String(), nullable=False),
            sa.Column("hashed_password", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_users_id", "users", ["id"])
        op.create_index("ix_users_username", "users", ["username"], unique=True)
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    if not inspector.has_table("backtests"):
        op.create_table(
            "backtests",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("strategy", sa.String(), nullable=False),
            sa.Column("ticker", sa.String(), nullable=False),
            sa.Column("start_date", sa.String(), nullable=False),
            sa.Column("end_date", sa.String(), nullable=False),
            sa.Column("stats", sa.String(), nullable=False),
            sa.Column("explanation", sa.String(), nullable=False),
            sa.Column("equity_curve", sa.JSON(), nullable=False),
            sa.Column("trades", sa.JSON(), nullable=False),
            sa.Column("classifier", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_backtests_id", "backtests", ["id"])


def downgrade() -> None:
    raise NotImplementedError("Undoing the baseline would delete all users and backtests.")
