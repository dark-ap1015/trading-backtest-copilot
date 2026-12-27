"""CME equity index trading days, in Eastern time so daylight saving is handled.

A trading day opens at 18:00 ET the evening before and closes at 17:00 ET, so Sunday
evening belongs to Monday. Holidays and early closes come from pandas_market_calendars.
"""

from functools import lru_cache

import pandas as pd
import pandas_market_calendars as mcal

EASTERN = "America/New_York"
_RTH_OPEN = pd.Timedelta(hours=9, minutes=30)
_RTH_CLOSE = pd.Timedelta(hours=16)
_FULL_CLOSE = pd.Timedelta(hours=17)

# Sessions the calendar library has wrong: trading day -> (open, close) in Eastern time.
# 2025-01-09, National Day of Mourning: the library shows it closed, but CME equity futures
# traded overnight and shut at 08:30 CT.
_SHORT_SESSIONS = {"2025-01-09": ("2025-01-08 18:00", "2025-01-09 09:30")}
# Early closes at 13:15 ET that the library puts at 13:00: the day after Thanksgiving, Christmas Eve
# and the day before Independence Day. Imported Databento bars show trading until 13:14.
# 2026-12-24 is listed by the same pattern; the first download stopped at 13:00 that day.
_CLOSES_1315 = (
    "2022-11-25", "2023-07-03", "2023-11-24", "2024-07-03", "2024-11-29", "2024-12-24",
    "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24",
)  # fmt: skip


@lru_cache(maxsize=32)
def _schedule(start: str, end: str) -> pd.DataFrame:
    raw = mcal.get_calendar("CME_Equity").schedule(start, end, market_times="all")
    for day, hours in _SHORT_SESSIONS.items():
        if start <= day <= end:
            opens, closes = (pd.Timestamp(t, tz=EASTERN).tz_convert("UTC") for t in hours)
            # Equal break times mean there was no pause.
            raw.loc[pd.Timestamp(day), ["market_open", "market_close", "break_start", "break_end"]] = [
                opens, closes, closes, closes,
            ]  # fmt: skip
    for day in _CLOSES_1315:
        if start <= day <= end:
            closes = pd.Timestamp(f"{day} 13:15", tz=EASTERN).tz_convert("UTC")
            raw.loc[pd.Timestamp(day), ["market_close", "break_start", "break_end"]] = closes
    raw = raw.sort_index()
    days = raw.index
    midnight = days.tz_localize(EASTERN)

    out = pd.DataFrame(index=days.rename("trading_day"))
    out["open"] = raw["market_open"]
    out["close"] = raw["market_close"]
    # Until June 2021 trading paused from 16:15 to 16:30 ET. Where start == end there was no pause.
    out["break_start"] = raw["break_start"]
    out["break_end"] = raw["break_end"]

    # Add hours to the clock time, not to midnight, so 09:30 stays 09:30 on every date.
    rth_open = (days + _RTH_OPEN).tz_localize(EASTERN).tz_convert("UTC")
    rth_close = (days + _RTH_CLOSE).tz_localize(EASTERN).tz_convert("UTC")
    out["rth_open"] = rth_open
    out["rth_close"] = out["close"].where(out["close"] < rth_close, rth_close)
    no_rth = out["close"] <= out["rth_open"]  # e.g. a Good Friday that shuts at 09:15 ET
    out.loc[no_rth, ["rth_open", "rth_close"]] = pd.NaT

    out["early_close"] = (out["close"].dt.tz_convert(EASTERN) - midnight) < _FULL_CLOSE
    out["stocks_open"] = days.isin(mcal.get_calendar("NYSE").valid_days(start, end, tz=None))
    return out


def session_schedule(start, end) -> pd.DataFrame:
    """One row per trading day from start to end, both included. Times are UTC.

    Columns: open, close, break_start, break_end, rth_open, rth_close (both empty when the
    day shuts before 09:30), early_close, and stocks_open (False on US stock holidays).
    """
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    if first > last:
        raise ValueError("The start date is after the end date")
    return _schedule(str(first.date()), str(last.date())).copy()


def assign_trading_days(ts: pd.Series, schedule: pd.DataFrame) -> pd.Series:
    """The trading day each bar start belongs to, or NaT when the market was closed."""
    utc = pd.DatetimeIndex(ts)
    position = schedule["open"].searchsorted(utc, side="right") - 1
    row = schedule.iloc[position.clip(min=0)]
    inside = (position >= 0) & (utc < pd.DatetimeIndex(row["close"]))
    paused = (utc >= pd.DatetimeIndex(row["break_start"])) & (utc < pd.DatetimeIndex(row["break_end"]))
    return pd.Series(row.index, index=ts.index).where(inside & ~paused)
