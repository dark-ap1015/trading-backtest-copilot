"""Approving people from the waitlist, and deleting an account with everything in it."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.auth import get_user_by_email
from backend.models import Backtest, DeletedUsage, Run, StrategyDraft, User


def waiting(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.approved.is_(False)).order_by(User.created_at)))


def approve(db: Session, email: str) -> bool:
    user = get_user_by_email(db, email)
    if user is None:
        return False
    user.approved = True
    db.commit()
    return True


def has_running_test(db: Session, user: User) -> bool:
    """An account can't be deleted while the worker is still writing to one of its tests."""
    query = select(Run.id).where(Run.user_id == user.id, Run.status.in_(["queued", "running"])).limit(1)
    return db.scalar(query) is not None


def delete_account(db: Session, user: User) -> None:
    """Remove the user, their tests, readings and old backtests. This can't be undone."""
    since = datetime.now(UTC) - timedelta(days=1)
    runs = db.scalars(select(Run).where(Run.user_id == user.id, Run.created_at >= since))
    db.add_all(DeletedUsage(kind="run", created_at=r.created_at) for r in runs if r.status != "failed" or r.output_tokens)
    drafts = db.scalars(select(StrategyDraft).where(StrategyDraft.user_id == user.id, StrategyDraft.created_at >= since))
    db.add_all(DeletedUsage(kind="draft", created_at=d.created_at) for d in drafts)

    db.execute(update(Run).where(Run.user_id == user.id).values(parent_id=None))  # final checks point at their test
    for table in (Run, StrategyDraft, Backtest):
        db.execute(delete(table).where(table.user_id == user.id))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
