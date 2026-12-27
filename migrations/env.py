from alembic import context

import backend.models  # noqa: F401  (registers the tables on Base)
from backend.db import Base, engine


def run_migrations() -> None:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported. Run against a database.")

run_migrations()
