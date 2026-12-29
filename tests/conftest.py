"""Test setup. Environment values are set before the backend is imported, so a
developer's real .env (database, API keys) is never used by the tests."""

import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=f"sqlite:///{Path(_tmp.name) / 'test.db'}",
    SESSION_SECRET="test-secret-" + "x" * 32,
    DATA_DIR=str(Path(_tmp.name) / "data"),
    DATABENTO_API_KEY="not-a-real-key",
    CORS_ORIGINS="http://localhost:5173",
    ANTHROPIC_API_KEY="not-a-real-key",
    E2B_API_KEY="not-a-real-key",
    # Empty, so a developer's .env can't switch on email, close sign-ups or use real data.
    GMAIL_ADDRESS="",
    GMAIL_APP_PASSWORD="",
    SIGNUPS="",
    PRIVATE_USE_DATA="",
    ALLOW_PUBLIC_MARKET_DATA="",
    MARKET_DATA_SOURCE="synthetic",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.api import app  # noqa: E402
from backend.db import Base, SessionLocal, engine  # noqa: E402
from backend.rate_limit import login_failures_by_account, login_failures_by_ip, signup_emails, signups_by_ip  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.create_all(engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(engine)


@pytest.fixture
def client(db):
    for limiter in (login_failures_by_account, login_failures_by_ip, signups_by_ip, signup_emails):
        limiter.reset()
    with TestClient(app) as test_client:
        yield test_client
