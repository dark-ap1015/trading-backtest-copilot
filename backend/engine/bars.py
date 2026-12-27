"""Longer bars and prior-day levels, built from 1-minute bars.

Input bars have: ts (UTC start of the minute), open, high, low, close, volume, contract,
trading_day. Nothing here reads a later bar to describe an earlier one.
"""

import pandas as pd

from backend.engine.sessions import session_schedule


def _with_session(bars: pd.DataFrame) -> pd.DataFrame:
    schedule = session_schedule(bars["trading_day"].min(), bars["trading_day"].max())
    return bars.join(schedule[["open", "close", "rth_open", "rth_close"]].add_prefix("session_"), on="trading_day")


def rth_only(bars: pd.DataFrame) -> pd.DataFrame:
    """Bars from 09:30 to 16:00 ET, or to the early close."""
    if bars.empty:
        return bars.copy()
    s = _with_session(bars)
    return bars[(s["ts"] >= s["session_rth_open"]) & (s["ts"] < s["session_rth_close"])]


def resample_bars(bars: pd.DataFrame, minutes: int, rth: bool = False) -> pd.DataFrame:
    """Combine 1-minute bars, never across two trading days.

    Bars are counted from the 18:00 ET open, or from 09:30 ET when rth is True, so a
    60-minute RTH bar starts at 09:30. `ts` is when a bar starts. `end` is when it is
    finished: a strategy must not use the bar before then.
    """
    if minutes < 1:
        raise ValueError("Bar size must be at least 1 minute")
    source = rth_only(bars) if rth else bars
    if source.empty:
        return source.assign(end=source["ts"])
    s = _with_session(source)
    anchor = s["session_rth_open"] if rth else s["session_open"]
    closes = s["session_rth_close"] if rth else s["session_close"]
    size = pd.Timedelta(minutes=minutes)
    s["ts"] = anchor + ((s["ts"] - anchor) // size) * size
    s["end"] = (s["ts"] + size).where(s["ts"] + size < closes, closes)
    return s.groupby("ts", as_index=False, sort=True).agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        contract=("contract", "first"),
        trading_day=("trading_day", "first"),
        end=("end", "first"),
    )


def prior_day_levels(bars: pd.DataFrame) -> pd.DataFrame:
    """Yesterday's regular-hours high, low and close for each trading day in the data.

    "Yesterday" is the last day the US stock market was open. Levels are empty when that
    day is missing, or traded a different contract, because those prices are not comparable.
    """
    days = bars.groupby("trading_day")["contract"].first()
    daily = rth_only(bars).groupby("trading_day").agg(
        prior_high=("high", "max"), prior_low=("low", "min"), prior_close=("close", "last"),
        prior_contract=("contract", "first"),
    )
    # Look back far enough to cover a long holiday weekend before the first day.
    schedule = session_schedule(days.index.min() - pd.Timedelta(days=10), days.index.max())
    stock_day = schedule.index.to_series().where(schedule["stocks_open"] & schedule["rth_open"].notna())
    previous = stock_day.ffill().shift(1)

    out = daily.reindex(previous.reindex(days.index))
    out.index = days.index
    comparable = out.pop("prior_contract") == days
    return out.where(comparable)
