"""Log in by email: lowercase emails, optional username, product update choice.

Revision ID: 0002
Revises: 0001
"""

from collections import defaultdict

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

users = sa.table("users", sa.column("id", sa.Integer), sa.column("email", sa.String))


def upgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(sa.select(users.c.id, users.c.email)).all()

    ids_by_email = defaultdict(list)
    for row in rows:
        ids_by_email[row.email.strip().lower()].append(row.id)
    clashes = [ids for ids in ids_by_email.values() if len(ids) > 1]
    if clashes:
        raise RuntimeError(
            f"These user ids share an email that differs only by capitals or spaces: {clashes}. "
            "Nothing was changed. Give each account a different email, then run this again."
        )

    for row in rows:
        email = row.email.strip().lower()
        if email != row.email:
            connection.execute(users.update().where(users.c.id == row.id).values(email=email))

    with op.batch_alter_table("users") as table:
        table.alter_column("username", existing_type=sa.String(), nullable=True)
        table.add_column(
            sa.Column("marketing_opt_in", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    raise NotImplementedError("Accounts made without a username cannot fit the old table.")
