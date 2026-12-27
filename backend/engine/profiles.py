"""Prop firm evaluation rules, as data. Presets live in backend/presets/*.json.

To change a preset, add a new file with a higher version. Never edit an old one: saved runs
keep a full copy of the rules they used.
"""

from datetime import date, time
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.engine.contracts import Contract

PRESETS = Path(__file__).resolve().parent.parent / "presets"


class PropProfile(BaseModel):
    """Money is in whole dollars. An empty (null) limit means the rule does not apply."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    version: int = 1
    firm: str
    label: str
    account_size: int = Field(gt=0)
    profit_target: int = Field(gt=0)
    max_drawdown: int = Field(gt=0)
    drawdown_mode: Literal["eod_trailing", "intraday_trailing", "static"]
    drawdown_lock_balance: int | None = None  # the floor stops rising here
    daily_loss_limit: int | None = Field(default=None, gt=0)
    daily_loss_action: Literal["stop_for_day", "fail"] = "stop_for_day"
    consistency_pct: int | None = Field(default=None, gt=0, le=100)  # best day's largest share of profit
    min_trading_days: int = Field(default=0, ge=0)
    max_calendar_days: int | None = Field(default=None, gt=0)
    max_minis: int | None = Field(default=None, ge=0)  # null here means "not known", see contract_limit
    max_micros: int | None = Field(default=None, ge=0)
    flat_by_et: time | None = None  # positions are always closed before the session ends as well
    source_url: str | None = None
    verified_on: date | None = None  # when a person checked every value on the firm's own site
    notes: list[str] = []

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.max_drawdown >= self.account_size:
            raise ValueError("The drawdown must be smaller than the account")
        lock = self.drawdown_lock_balance
        if lock is not None and lock < self.account_size - self.max_drawdown:
            raise ValueError("The floor can't lock below where it starts")
        if self.flat_by_et and not time(9, 30) < self.flat_by_et <= time(17):
            raise ValueError("The flat time must be between 09:30 and 17:00 ET")
        return self

    def contract_limit(self, contract: Contract) -> int:
        limit = self.max_micros if contract.is_micro else self.max_minis
        if limit is None:
            kind = "micro" if contract.is_micro else "mini"
            raise ValueError(f"{self.label} has no {kind} contract limit yet. Enter one before running.")
        return limit


@lru_cache
def all_presets() -> dict[str, PropProfile]:
    """The newest version of every preset, including ones nobody has verified."""
    newest: dict[str, PropProfile] = {}
    for path in sorted(PRESETS.glob("*.json")):
        profile = PropProfile.model_validate_json(path.read_text())
        if profile.id not in newest or profile.version > newest[profile.id].version:
            newest[profile.id] = profile
    return newest


def public_presets() -> dict[str, PropProfile]:
    """Only presets a person has checked on the firm's site. Show users these, never the rest."""
    return {id: profile for id, profile in all_presets().items() if profile.verified_on}
