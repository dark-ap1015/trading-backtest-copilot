"""Whether real market data may be used on this server right now.

The data licence covers the owner's own use. Online, that means sign-ups closed and exactly one account,
unless there is a licence to show the data to others. On the owner's own computer nothing is restricted.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import User
from backend.settings import settings


def data_problem(db: Session, source: str) -> str | None:
    """Why data from this source can't be used or shown, or None if it can."""
    if source != "databento" or settings.environment != "production" or settings.allow_public_market_data:
        return None
    if not settings.private_use_data:
        return "Real market data is switched off on this server."
    if settings.signup_mode != "closed":
        return "Real market data is for private use only, so sign-ups must be closed."
    accounts = db.scalar(select(func.count()).select_from(User))
    if accounts != 1:
        return f"Real market data is for private use only, so there must be exactly one account. There are {accounts}."
    return None
