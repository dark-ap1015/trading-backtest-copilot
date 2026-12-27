"""Turns entry signals into trades: fills, costs, stops, targets and forced exits.

A trade does not depend on the account, only on prices. Each one keeps the path its open
profit took, so account rules can be replayed over it (see evaluation.py).

A 1-minute bar does not say whether its high or low came first, so there are two orders:
- "worst": the good price comes first, then the bad one, and a stop fills before a target.
- "best": the bad price comes first, then the good one, and a target fills before a stop.
"""

from dataclasses import dataclass
from datetime import time
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.engine.contracts import Contract
from backend.engine.sessions import EASTERN, session_schedule

Order = Literal["worst", "best"]
SIGNAL_COLUMNS = ["time", "direction", "stop", "target"]
MINUTE = pd.Timedelta(minutes=1)
MAX_FILL_DELAY = 5 * MINUTE  # an entry this late, because bars are missing, is not the same trade


class Costs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    commission_cents: int = Field(ge=0)  # one contract, one side, all fees included
    slippage_ticks: int = Field(default=1, ge=0)  # each side, on market and stop orders


class TradeRules(BaseModel):
    """How positions are sized and managed. Distances are in ticks."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contracts: int | None = Field(default=None, gt=0)
    risk_cents: int | None = Field(default=None, gt=0)  # size each trade to risk about this much
    max_trades_per_day: int | None = Field(default=None, gt=0)
    breakeven_after: int | None = Field(default=None, gt=0)
    breakeven_after_r: float | None = Field(default=None, gt=0)  # as a multiple of the first risk
    trail_distance: int | None = Field(default=None, gt=0)
    trail_after: int = Field(default=0, ge=0)
    flat_by_et: time | None = None

    @model_validator(mode="after")
    def _one_size(self):
        if (self.contracts is None) == (self.risk_cents is None):
            raise ValueError("Choose either a number of contracts or an amount to risk")
        if self.breakeven_after and self.breakeven_after_r:
            raise ValueError("Choose one breakeven rule")
        if self.flat_by_et and self.flat_by_et > time(17):
            raise ValueError("The flat time must be 17:00 ET or earlier")
        return self


@dataclass(slots=True)
class Trade:
    trading_day: pd.Timestamp
    direction: str
    contracts: int
    entry_time: pd.Timestamp
    entry_ticks: int  # real fill price, after slippage
    stop_ticks: int  # the first stop
    target_ticks: int | None
    exit_time: pd.Timestamp  # start of the minute it closed in
    exit_ticks: int
    exit_reason: str  # stop, target, flat or no_more_data
    # Open profit per contract in ticks: (minute, profit, jumped). "Jumped" means price opened
    # there, so nothing could fill on the way.
    path: list[tuple[pd.Timestamp, int, bool]]
    low: int
    high: int

    @property
    def profit_ticks(self) -> int:
        sign = 1 if self.direction == "long" else -1
        return sign * (self.exit_ticks - self.entry_ticks)


@dataclass
class TradeList:
    trades: list[Trade]
    skipped: dict[str, int]  # why signals did not become trades


def net_cents(trade: Trade, contract: Contract, costs: Costs) -> int:
    gross = contract.ticks_to_cents(trade.profit_ticks, trade.contracts)
    return gross - 2 * costs.commission_cents * trade.contracts


def _check_signals(signals: pd.DataFrame) -> pd.DataFrame:
    missing = set(SIGNAL_COLUMNS) - set(signals.columns)
    if missing:
        raise ValueError(f"Signals have no column called {', '.join(sorted(missing))}")
    if len(signals) == 0:
        return signals
    if not isinstance(signals["time"].dtype, pd.DatetimeTZDtype):
        raise ValueError("Signal times must have a time zone")
    if not signals["direction"].isin(["long", "short"]).all():
        raise ValueError("Signal direction must be long or short")
    if not np.isfinite(signals["stop"].astype("float64")).all():
        raise ValueError("Every signal needs a stop price")
    if np.isinf(signals["target"].astype("float64")).any():
        raise ValueError("Targets must be a real price, or empty for no target")
    if signals["time"].duplicated().any():
        raise ValueError("There are two signals at the same time")
    return signals.sort_values("time")


def _deadlines(days: pd.DatetimeIndex, flat_times: list[time | None]) -> pd.Series:
    """When any open position is closed: one minute before the flat time or the session's end."""
    schedule = session_schedule(days.min(), days.max()).reindex(days)
    deadline = schedule["close"]
    for flat in flat_times:
        if flat:
            clock = days + pd.Timedelta(hours=flat.hour, minutes=flat.minute)
            flat_utc = pd.Series(clock.tz_localize(EASTERN).tz_convert("UTC"), index=days)
            deadline = deadline.where(deadline < flat_utc, flat_utc)
    return deadline - MINUTE


def build_trades(
    bars: pd.DataFrame,
    signals: pd.DataFrame,
    contract: Contract,
    rules: TradeRules,
    costs: Costs,
    max_contracts: int,
    flat_by_et: time | None = None,
    order: Order = "worst",
) -> TradeList:
    """Trade every signal the rules allow, one position at a time.

    bars are cleaned 1-minute bars. A signal's `time` is when it is known (the end of the bar
    that caused it); it fills at the open of the next bar. flat_by_et is the firm's flat time.
    """
    if rules.contracts and rules.contracts > max_contracts:
        raise ValueError(f"{rules.contracts} contracts is over this account's limit of {max_contracts}")
    signals = _check_signals(signals)
    skipped: dict[str, int] = {}
    trades: list[Trade] = []
    if len(signals) == 0 or bars.empty:
        return TradeList(trades, skipped)

    def skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    tick = float(contract.tick)
    times = pd.DatetimeIndex(bars["ts"])
    day_codes, days = pd.factorize(bars["trading_day"])
    deadline_index = times.searchsorted(pd.DatetimeIndex(_deadlines(pd.DatetimeIndex(days), [rules.flat_by_et, flat_by_et])))
    day_end = np.append(np.flatnonzero(np.diff(day_codes)) + 1, len(bars)).tolist()
    codes = day_codes.tolist()

    # Shorts are flipped upside down, so one set of rules covers both directions.
    ticks = {c: contract.to_ticks(bars[c]) for c in ("open", "high", "low", "close")}
    prices = {
        "long": [ticks[c].tolist() for c in ("open", "high", "low", "close")],
        "short": [(-ticks[c]).tolist() for c in ("open", "low", "high", "close")],
    }
    slip = costs.slippage_ticks
    first_bar = times.searchsorted(pd.DatetimeIndex(signals["time"]))
    free_from = 0  # first bar where a new position may open
    trades_today: dict[int, int] = {}

    for signal, i in zip(signals.itertuples(), first_bar.tolist(), strict=True):
        if i >= len(bars) or times[i] - signal.time > MAX_FILL_DELAY:
            skip("no price within 5 minutes")
            continue
        if i < free_from:
            skip("already in a trade")
            continue
        day = codes[i]
        flat_at = int(deadline_index[day])
        if i >= flat_at:
            skip("too close to the flat time")
            continue
        if rules.max_trades_per_day and trades_today.get(day, 0) >= rules.max_trades_per_day:
            skip("daily trade limit reached")
            continue

        sign = 1 if signal.direction == "long" else -1
        opens, highs, lows, closes = prices[signal.direction]
        # Off-tick prices move further from the entry: a bigger loss, and a harder target.
        stop = first_stop = int(np.floor(sign * signal.stop / tick + 1e-6))
        has_target = signal.target is not None and not pd.isna(signal.target)
        target = int(np.ceil(sign * signal.target / tick - 1e-6)) if has_target else None
        if opens[i] <= stop:
            skip("price was already past the stop")
            continue
        if target is not None and opens[i] >= target:
            skip("price was already past the target")
            continue

        entry = opens[i] + slip
        if rules.contracts:
            size = rules.contracts
        else:
            loss = (entry - stop + slip) * contract.tick_value_cents + 2 * costs.commission_cents
            size = min(rules.risk_cents // loss, max_contracts)
        if size < 1:
            skip("one contract would risk too much" if max_contracts else "no contracts allowed")
            continue

        path: list[tuple[pd.Timestamp, int, bool]] = []
        best = entry
        breakeven = rules.breakeven_after
        if rules.breakeven_after_r:
            breakeven = int(np.ceil(rules.breakeven_after_r * (entry - stop)))
        end = day_end[day]
        j = i
        while True:
            if j >= end:  # bars ran out before the flat time
                j = end - 1
                exit_, reason = closes[j] - slip, "no_more_data"
                break
            now, open_ = times[j], opens[j]
            capped = open_ if target is None else min(open_, target)  # it would have filled at the target
            path.append((now, capped - entry, True))
            if j >= flat_at:
                exit_, reason = open_ - slip, "flat"
                break
            if open_ <= stop:  # opened past the stop, so the fill is worse
                exit_, reason = open_ - slip, "stop"
                break
            if target is not None and open_ > target:
                exit_, reason = target, "target"
                break

            high, low, close = highs[j], lows[j], closes[j]
            hit_stop = low <= stop
            hit_target = target is not None and high > target  # a touch is not enough to fill
            if target is not None and high > target:
                high = target
            if hit_stop and (order == "worst" or not hit_target):
                if order == "worst":
                    path.append((now, high - entry, False))
                path.append((now, stop - entry, False))
                exit_, reason = stop - slip, "stop"
                break
            if hit_target:
                if order == "worst":
                    path += [(now, target - entry, False), (now, low - entry, False)]
                path.append((now, target - entry, False))
                exit_, reason = target, "target"
                break
            first, second = (high, low) if order == "worst" else (low, high)
            path += [(now, first - entry, False), (now, second - entry, False), (now, close - entry, False)]

            # Stops move at the end of the minute, so they first count on the next bar.
            best = max(best, high)
            if breakeven and best - entry >= breakeven:
                stop = max(stop, entry)
            if rules.trail_distance and best - entry >= rules.trail_after:
                stop = max(stop, best - rules.trail_distance)
            j += 1

        profits = [p for _, p, _ in path]
        trades.append(
            Trade(
                trading_day=days[day], direction=signal.direction, contracts=int(size),
                entry_time=times[i], entry_ticks=sign * entry, stop_ticks=sign * first_stop,
                target_ticks=None if target is None else sign * target,
                exit_time=times[j], exit_ticks=sign * exit_, exit_reason=reason,
                path=path, low=min(profits), high=max(profits),
            )
        )  # fmt: skip
        trades_today[day] = trades_today.get(day, 0) + 1
        free_from = j + 1
    return TradeList(trades, skipped)
