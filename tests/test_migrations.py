import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from backend.db import Base, SessionLocal, engine
from backend.models import User
from tests.test_auth import PASSLIB_HASH


@pytest.fixture
def alembic_config():
    yield Config("alembic.ini")
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))


def test_fresh_database_matches_the_models(alembic_config):
    command.upgrade(alembic_config, "head")
    assert {"users", "backtests"} <= set(inspect(engine).get_table_names())
    command.check(alembic_config)  # raises if a model change has no migration


def test_existing_database_keeps_its_users(alembic_config):
    Base.metadata.create_all(engine)  # how the app made tables before Alembic
    with SessionLocal() as session:
        session.add(User(username="old", email="old@example.com", hashed_password=PASSLIB_HASH))
        session.commit()

    command.upgrade(alembic_config, "head")

    with SessionLocal() as session:
        assert session.query(User).one().username == "old"
    command.check(alembic_config)
