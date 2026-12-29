import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.settings import Settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("secret", ["", "too-short"])
def test_production_needs_a_strong_secret(secret):
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(environment="production", session_secret=secret)


def test_errors_do_not_reveal_settings():
    with pytest.raises(ValidationError) as error:
        Settings(environment="production", session_secret="short", database_url="postgresql://u:hunter2@db/app")
    assert "hunter2" not in str(error.value)
    assert "input_value" not in str(error.value)


@pytest.mark.parametrize("environment", ["development", "production"])
def test_published_secret_is_rejected(environment):
    with pytest.raises(ValidationError, match="published example"):
        Settings(environment=environment, session_secret="dev-secret-change-this")


def test_development_without_a_secret_gets_a_random_one():
    first = Settings(environment="development", session_secret="").session_secret
    second = Settings(environment="development", session_secret="").session_secret
    assert len(first) >= 32
    assert first != second


SAFE = {"environment": "production", "session_secret": "x" * 32, "cors_origins": "https://app.test"}


def test_safe_production_settings_start():
    assert Settings(**SAFE).secure_cookies


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"cors_origins": "http://localhost:5173"}, "CORS_ORIGINS"),
        ({"market_data_source": "databento"}, "blocked"),
    ],
)
def test_unsafe_production_settings_are_refused(change, problem):
    with pytest.raises(ValidationError, match=problem):
        Settings(**SAFE | change)


def test_email_links_must_be_https_in_production():
    email = {"gmail_address": "a@example.com", "gmail_app_password": "x" * 16}
    with pytest.raises(ValueError, match="APP_URL"):
        Settings(**SAFE | email)
    assert Settings(**SAFE | email | {"app_url": "https://app.example.com"}).email_enabled


def test_licensed_data_is_an_explicit_choice():
    assert Settings(**SAFE | {"market_data_source": "databento", "allow_public_market_data": True})


def test_sign_ups_are_closed_online_and_open_in_development_unless_set():
    assert Settings(**SAFE).signup_mode == "closed"
    assert Settings(**SAFE | {"signups": "waitlist"}).signup_mode == "waitlist"
    assert Settings(environment="development", session_secret="x" * 32).signup_mode == "open"


REAL = SAFE | {"market_data_source": "databento"}


def test_private_use_of_real_data_needs_closed_sign_ups():
    assert Settings(**REAL | {"private_use_data": True}).private_use_data
    for mode in ("open", "waitlist"):
        with pytest.raises(ValidationError, match="SIGNUPS=closed"):
            Settings(**REAL | {"private_use_data": True, "signups": mode})


def test_secure_cookies_only_in_production():
    assert not Settings(environment="development", session_secret="x" * 32).secure_cookies


@pytest.mark.parametrize("scheme", ["postgresql", "postgres"])
def test_plain_postgres_urls_use_the_installed_driver(scheme):
    settings = Settings(database_url=f"{scheme}://localhost/app")
    assert settings.sqlalchemy_url == "postgresql+psycopg://localhost/app"


def test_cors_origins_are_split_and_trimmed():
    settings = Settings(cors_origins="http://a.test/, http://b.test")
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_dotenv_is_loaded_before_the_clients_are_created(tmp_path):
    """Copies the backend next to a throwaway .env and starts it from another folder."""
    shutil.copytree(ROOT / "backend", tmp_path / "backend", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=from-dotenv\nDATABASE_URL=sqlite:///from-dotenv.db\n")
    code = (
        "import backend.api, backend.db, anthropic; "
        "print(anthropic.Anthropic().api_key, backend.db.engine.url)"
    )
    env = {k: v for k, v in os.environ.items() if k not in {"ANTHROPIC_API_KEY", "DATABASE_URL"}}
    env["PYTHONPATH"] = str(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=elsewhere, env=env, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "from-dotenv sqlite:///from-dotenv.db"
