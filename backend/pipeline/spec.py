"""The strategy a user confirms. Everything the engine does comes from these fields."""

import re
from datetime import time
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.engine.contracts import Contract, get_contract
from backend.engine.trades import TradeRules


def session_minutes(clock: str | time) -> int:
    """Minutes since the trading day opened at 18:00 ET, so 02:00 comes after 19:00."""
    hour, minute = (clock.hour, clock.minute) if isinstance(clock, time) else map(int, clock.split(":"))
    return (hour * 60 + minute - 18 * 60) % (24 * 60)


class Assumption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(description="The strategy field this fills in, such as target or flat_by_et")
    text: str = Field(description="What was assumed, in one short sentence")


class StrategySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80, description="Short name, such as 'ES opening range breakout'")
    symbol: Literal["ES", "MES", "NQ", "MNQ"]
    bar_minutes: Literal[1, 2, 3, 5, 10, 15, 30, 60]
    direction: Literal["long", "short", "both"]
    window_start_et: str = Field(description="First time an entry signal is allowed, HH:MM in New York")
    window_end_et: str = Field(description="Last time an entry signal is allowed, HH:MM in New York")
    entry_rules: list[str] = Field(
        min_length=1, max_length=12, description="Exact entry conditions in plain words, one per item"
    )
    stop: str = Field(min_length=1, max_length=500, description="Exactly where the stop loss goes")
    target: str | None = Field(description="Exactly where the profit target goes, or null for none")
    breakeven_after_points: float | None = Field(gt=0, description="Move the stop to entry after this many points")
    breakeven_after_r: float | None = Field(gt=0, description="Or after this multiple of the first risk")
    trail_points: float | None = Field(gt=0, description="Trail the stop this many points behind the best price")
    trail_after_points: float | None = Field(ge=0, description="Start trailing after this many points of profit")
    contracts: int | None = Field(gt=0, le=1000, description="Fixed number of contracts")
    risk_dollars: float | None = Field(gt=0, le=1_000_000, description="Or dollars to risk on each trade")
    max_trades_per_day: int | None = Field(gt=0, le=1000)
    flat_by_et: str = Field(description="Close any open position by this time, HH:MM in New York, 17:00 at the latest")
    assumptions: list[Assumption] = Field(max_length=20)

    @field_validator("window_start_et", "window_end_et", "flat_by_et")
    @classmethod
    def _clock(cls, value: str) -> str:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("must be a time such as 09:30")
        return value

    @field_validator("entry_rules")
    @classmethod
    def _short_rules(cls, value: list[str]) -> list[str]:
        if any(not rule.strip() or len(rule) > 1000 for rule in value):
            raise ValueError("each rule must have 1 to 1000 characters")
        return value

    @model_validator(mode="after")
    def _check(self) -> Self:
        start, end, flat = map(session_minutes, (self.window_start_et, self.window_end_et, self.flat_by_et))
        closes = 23 * 60  # 17:00 ET
        if start > end:
            raise ValueError("window_start_et must come before window_end_et in a trading day that opens at 18:00 ET")
        if not 0 < flat <= closes:
            raise ValueError("flat_by_et must be 17:00 or earlier")
        if start >= flat:
            raise ValueError("window_start_et must be before flat_by_et")
        if (self.contracts is None) == (self.risk_dollars is None):
            raise ValueError("set exactly one of contracts and risk_dollars")
        if self.breakeven_after_points and self.breakeven_after_r:
            raise ValueError("set only one breakeven rule")
        if self.trail_after_points and not self.trail_points:
            raise ValueError("trail_after_points needs trail_points")
        return self

    @property
    def contract(self) -> Contract:
        return get_contract(self.symbol)

    def trade_rules(self) -> TradeRules:
        def ticks(points: float | None) -> int | None:
            return None if points is None else max(1, round(points / float(self.contract.tick)))

        return TradeRules(
            contracts=self.contracts,
            risk_cents=None if self.risk_dollars is None else round(self.risk_dollars * 100),
            max_trades_per_day=self.max_trades_per_day,
            breakeven_after=ticks(self.breakeven_after_points),
            breakeven_after_r=self.breakeven_after_r,
            trail_distance=ticks(self.trail_points),
            trail_after=ticks(self.trail_after_points or None) or 0,
            flat_by_et=time.fromisoformat(self.flat_by_et),
        )


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    options: list[str] = Field(description="Two to four short answers to choose from")


class Unsupported(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str = Field(description="What the user asked for")
    reason: str = Field(description="Why it can't be tested, in one sentence")
    alternative: str | None = Field(description="The closest rule that can be tested, or null")


class ParsedStrategy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "needs_answers", "unsupported", "not_a_strategy"]
    message: str = Field(description="One or two plain sentences to the user about this status")
    spec: StrategySpec | None
    questions: list[Question] = Field(max_length=4)
    unsupported: list[Unsupported] = Field(max_length=10)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status == "ready" and (self.spec is None or self.questions or self.unsupported):
            raise ValueError("ready needs a spec, no questions and no unsupported items")
        if self.status == "needs_answers" and not self.questions:
            raise ValueError("needs_answers must ask at least one question")
        if self.status == "unsupported" and not self.unsupported:
            raise ValueError("unsupported must list what is unsupported")
        return self
