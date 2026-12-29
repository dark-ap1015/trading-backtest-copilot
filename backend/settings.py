"""Application settings, read from environment variables (see .env.example)."""

import logging
import secrets
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("uvicorn.error")

# This value was published in the repository, so it must never sign a session.
_PUBLISHED_SECRET = "dev-secret-change-this"
_MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, protected_namespaces=(), hide_input_in_errors=True)

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql://localhost/backtest_copilot"
    session_secret: str = ""
    cors_origins: str = "http://localhost:5173"
    data_dir: Path = Path("data")
    market_data_source: Literal["synthetic", "databento"] = "synthetic"
    model_code: str = "claude-opus-5-6"
    model_text: str = "claude-sonnet-5-6"
    model_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    e2b_template: str = "strategy-signals"
    runs_per_day: int = 5
    drafts_per_day: int = 40
    # Across all users, so many accounts can't run up the AI bill.
    runs_per_day_total: int = 30
    drafts_per_day_total: int = 200
    new_tests_enabled: bool = True  # the off switch

    session_days: int = 14  # how long a login lasts
    # Who can make an account: anyone (open), anyone but they wait for approval (waitlist), or nobody (closed).
    # Unset: open in development, closed in production. Closed still lets existing accounts log in.
    signups: Literal["open", "waitlist", "closed"] | None = None
    proxy_hops: int = 0  # how many trusted proxies sit in front of the server
    # Real data online. The first is for showing it to other people and needs a licence that says so.
    allow_public_market_data: bool = False
    # The second is for the owner alone: sign-ups closed and exactly one account. See backend/private_use.py.
    private_use_data: bool = False
    error_webhook_url: str = ""  # server errors are announced here

    # Waitlist emails, sent through Gmail. Both empty means no email is sent.
    gmail_address: str = ""
    gmail_app_password: str = ""
    app_url: str = "http://localhost:5173"  # where the links in emails point
    signup_emails_per_day: int = 50  # a sign-up form can be abused to email strangers

    @model_validator(mode="after")
    def _check_session_secret(self) -> "Settings":
        if self.session_secret == _PUBLISHED_SECRET:
            raise ValueError("SESSION_SECRET is a published example value. Generate a new one.")
        if self.environment == "production":
            if len(self.session_secret) < _MIN_SECRET_LENGTH:
                raise ValueError(
                    f"SESSION_SECRET must be at least {_MIN_SECRET_LENGTH} characters in production. "
                    "Generate one with: openssl rand -hex 32"
                )
            self._check_production()
        elif not self.session_secret:
            self.session_secret = secrets.token_hex(32)
            logger.warning("SESSION_SECRET is not set. Users will be logged out on every restart.")
        return self

    def _check_production(self) -> None:
        origins = self.cors_origin_list
        if not origins or any(not o.startswith("https://") for o in origins):
            raise ValueError("In production CORS_ORIGINS must list your https:// website address")
        if self.market_data_source == "databento" and not self.allow_public_market_data and not self.private_use_data:
            raise ValueError(
                "Real market data is blocked online. Use MARKET_DATA_SOURCE=synthetic, set PRIVATE_USE_DATA=true "
                "if only you will use it, or ALLOW_PUBLIC_MARKET_DATA=true with a licence to show it to others."
            )
        if self.private_use_data and not self.allow_public_market_data and self.signup_mode != "closed":
            raise ValueError("PRIVATE_USE_DATA needs SIGNUPS=closed")
        if self.email_enabled and not self.app_url.startswith("https://"):
            raise ValueError("In production APP_URL must be your https:// website address, for the links in emails")

    @property
    def email_enabled(self) -> bool:
        return bool(self.gmail_address and self.gmail_app_password)

    @property
    def signup_mode(self) -> Literal["open", "waitlist", "closed"]:
        return self.signups or ("closed" if self.environment == "production" else "open")

    @property
    def sqlalchemy_url(self) -> str:
        """Name the installed Postgres driver, so plain postgresql:// URLs work."""
        for prefix in ("postgresql://", "postgres://"):
            if self.database_url.startswith(prefix):
                return "postgresql+psycopg://" + self.database_url.removeprefix(prefix)
        return self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def data_path(self) -> Path:
        """Where price data lives. A relative DATA_DIR starts at the project root."""
        return Path(__file__).resolve().parent.parent / self.data_dir

    @property
    def secure_cookies(self) -> bool:
        return self.environment == "production"


settings = Settings()
