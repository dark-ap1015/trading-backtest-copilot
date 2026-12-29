"""Price bars around one trade, for the chart in the app."""

import pandas as pd

from backend.engine.bars import resample_bars
from backend.engine.sessions import EASTERN
from backend.market_data import DataError
from backend.market_data.store import Source, load_bars

BEFORE, AFTER = pd.Timedelta(hours=2), pd.Timedelta(hours=1)


def _clock(times: pd.Series) -> list[int]:
    """New York clock time written as if it were UTC, because the chart library only draws UTC."""
    wall = times.dt.tz_convert(EASTERN).dt.tz_localize(None)
    return ((wall - pd.Timestamp(0)) // pd.Timedelta(seconds=1)).tolist()


def trade_window(source: Source, symbol: str, minutes: int, entry: pd.Timestamp, leave: pd.Timestamp) -> dict:
    """Bars of the strategy's size around a trade, and which bars it was entered and closed in."""
    # The trading day can be later than the calendar date: evenings and weekends belong to the next one.
    first = entry.tz_localize(None).normalize()
    bars = load_bars(source, symbol, first, first + pd.Timedelta(days=4))
    at_entry = bars.loc[bars["ts"] == entry.tz_convert("UTC"), "trading_day"]
    if at_entry.empty:
        raise DataError("We couldn't find this trade's prices.")
    return window(bars[bars["trading_day"] == at_entry.iloc[0]], minutes, entry, leave)


def window(day_bars: pd.DataFrame, minutes: int, entry: pd.Timestamp, leave: pd.Timestamp) -> dict:
    """The same, from the 1-minute bars of the trade's day."""
    day = resample_bars(day_bars, minutes)
    shown = day[(day["end"] > entry - BEFORE) & (day["ts"] <= leave + AFTER)]
    times = _clock(shown["ts"])

    def holding(moment: pd.Timestamp) -> int:
        """The bar that was forming at this moment."""
        return times[max(0, int(shown["ts"].searchsorted(moment.tz_convert("UTC"), side="right")) - 1)]

    return {
        "bar_minutes": minutes,
        "bars": [
            {"time": t, "open": o, "high": h, "low": low, "close": c}
            for t, o, h, low, c in zip(times, shown["open"], shown["high"], shown["low"], shown["close"], strict=True)
        ],
        "entry_bar": holding(entry),
        "exit_bar": holding(leave),
    }
