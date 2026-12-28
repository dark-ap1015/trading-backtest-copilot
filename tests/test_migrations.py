import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from backend.db import Base, engine
from tests.test_auth import PASSLIB_HASH


@pytest.fixture
def alembic_config():
    yield Config("alembic.ini")
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))


def make_database_from_before_alembic(alembic_config, emails):
    """The baseline tables match what the app used to create at startup."""
    command.upgrade(alembic_config, "0001")
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE alembic_version"))
        for i, email in enumerate(emails):
            connection.execute(
                text(
                    "INSERT INTO users (username, email, hashed_password, created_at) "
                    "VALUES (:name, :email, :hash, '2026-01-01')"
                ),
                {"name": f"old{i}", "email": email, "hash": PASSLIB_HASH},
            )


def read_users():
    with engine.connect() as connection:
        return connection.execute(text("SELECT * FROM users ORDER BY id")).mappings().all()


def test_fresh_database_matches_the_models(alembic_config):
    command.upgrade(alembic_config, "head")
    assert {"users", "backtests", "runs", "strategy_drafts"} <= set(inspect(engine).get_table_names())
    command.check(alembic_config)  # raises if a model change has no migration


def test_existing_users_are_kept_and_emails_lowercased(alembic_config):
    make_database_from_before_alembic(alembic_config, ["Old@Example.com"])
    command.upgrade(alembic_config, "head")

    user = read_users()[0]
    assert (user["username"], user["email"]) == ("old0", "old@example.com")
    assert not user["marketing_opt_in"]
    assert user["approved"]  # an account from before the waitlist isn't locked out
    command.check(alembic_config)


def test_clashing_emails_stop_the_migration_without_changes(alembic_config):
    make_database_from_before_alembic(alembic_config, ["A@example.com", "a@example.com"])
    with pytest.raises(RuntimeError, match="differs only by capitals"):
        command.upgrade(alembic_config, "head")
    assert [u["email"] for u in read_users()] == ["A@example.com", "a@example.com"]
    assert "marketing_opt_in" not in read_users()[0]
