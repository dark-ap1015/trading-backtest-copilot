from sqlalchemy import JSON, DateTime, ForeignKey, Text, false, true
from sqlalchemy.orm import relationship, Mapped, mapped_column
from datetime import datetime, timezone
from backend.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # Only accounts made before email login have a username.
    username: Mapped[str | None] = mapped_column(unique=True, index=True)
    email: Mapped[str] = mapped_column(unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column()
    marketing_opt_in: Mapped[bool] = mapped_column(default=False, server_default=false())
    # False while waiting on the waitlist. Accounts made before the waitlist stay approved.
    approved: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    backtests: Mapped[list["Backtest"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Backtest(Base):
    __tablename__ = "backtests"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    strategy: Mapped[str] = mapped_column()
    ticker: Mapped[str] = mapped_column()
    start_date: Mapped[str] = mapped_column()
    end_date: Mapped[str] = mapped_column()

    stats: Mapped[str] = mapped_column()
    explanation: Mapped[str] = mapped_column()
    equity_curve: Mapped[list] = mapped_column(JSON)
    trades: Mapped[list] = mapped_column(JSON)
    classifier: Mapped[dict] = mapped_column(JSON)

    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship(back_populates="backtests")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class StrategyDraft(Base):
    """One reading of a strategy description, before the user confirms it."""

    __tablename__ = "strategy_drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    description: Mapped[str] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSON)  # empty when the reading failed
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Run(Base):
    """One backtest of a confirmed strategy, with everything needed to repeat it."""

    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id"))  # set on a final check
    kind: Mapped[str] = mapped_column()  # test or final_check

    description: Mapped[str] = mapped_column(Text)
    spec: Mapped[dict] = mapped_column(JSON)
    profile: Mapped[dict] = mapped_column(JSON)
    costs: Mapped[dict] = mapped_column(JSON)
    period: Mapped[dict | None] = mapped_column(JSON)

    status: Mapped[str] = mapped_column()  # queued, running, done or failed
    stage: Mapped[str | None] = mapped_column()
    error: Mapped[str | None] = mapped_column(Text)
    code: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSON)
    review: Mapped[dict | None] = mapped_column(JSON)

    engine_version: Mapped[str | None] = mapped_column()
    data_version: Mapped[str | None] = mapped_column()
    data_source: Mapped[str] = mapped_column()
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeletedUsage(Base):
    """A test or reading by an account that was since deleted. It has no link to the person.

    It only stops deleting an account from resetting the daily limit across all users.
    """

    __tablename__ = "deleted_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column()  # run or draft
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
