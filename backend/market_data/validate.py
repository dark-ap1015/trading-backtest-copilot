"""Checks raw 1-minute bars and reports exactly what is missing or was left out.

Nothing is filled in. Bars we can't trust are left out and counted.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from backend.engine.contracts import Contract
from backend.engine.sessions import EASTERN, assign_trading_days, session_schedule
from backend.market_data import DataError

PRICES = ["open", "high", "low", "close"]
RAW_COLUMNS = ["ts", *PRICES, "volume", "contract"]
BAR_COLUMNS = [*RAW_COLUMNS, "trading_day"]

MAX_BAD_SHARE = 0.01  # more than this suggests the whole file is wrong
MAX_MISSING_RTH = 2  # minutes; these contracts trade in nearly every regular-hours minute
MAX_GAP = 60  # minutes, at any time of day
MINUTE = pd.Timedelta(minutes=1)


@dataclass
class CoverageReport:
    symbol: str
    source: str
    days: pd.DataFrame
    left_out: dict[str, int] = field(default_factory=dict)
    outside_hours: dict[str, int] = field(default_factory=dict)

    def summary(self) -> str:
        d = self.days
        counts = d["status"].value_counts()
        lines = [
            f"Coverage report: {self.symbol} ({self.source})",
            f"  Trading days: {len(d)}, from {d.index[0].date()} to {d.index[-1].date()}",
            f"  Complete: {counts.get('ok', 0)}   Incomplete: {counts.get('incomplete', 0)}"
            f"   Missing: {counts.get('missing', 0)}",
            f"  1-minute bars: {d['bars'].sum():,}",
            f"  Early closes: {d['early_close'].sum()}   Contract rolls: {d['roll'].sum()}",
        ]
        if d["roll"].any():
            rolls = ", ".join(f"{day.date()} to {row.contract}" for day, row in d[d["roll"]].iterrows())
            lines.append(f"  Rolls: {rolls}")
        for reason, count in self.left_out.items():
            lines.append(f"  Left out: {count:,} bars, {reason}")
        if self.outside_hours:
            lines.append("  Bars outside the calendar's trading hours (the calendar may be wrong for these dates):")
            lines += [f"    {day}: {count}" for day, count in self.outside_hours.items()]
        problems = d[d["status"] != "ok"]
        if len(problems):
            lines.append("  Days to check:")
            for day, row in problems.head(20).iterrows():
                lines.append(
                    f"    {day.date()} {row.status}: {row.missing_rth} regular-hours minutes missing, "
                    f"longest gap {row.longest_gap} min"
                )
            if len(problems) > 20:
                lines.append(f"    ...and {len(problems) - 20} more. See the CSV file for every day.")
        return "\n".join(lines)


def clean_bars(
    raw: pd.DataFrame, contract: Contract, source: str, start, end
) -> tuple[pd.DataFrame, CoverageReport]:
    """Return the usable bars for the trading days start to end, and a report on the rest."""
    missing = set(RAW_COLUMNS) - set(raw.columns)
    if missing:
        raise DataError(f"The data has no column called {', '.join(sorted(missing))}")
    if not isinstance(raw["ts"].dtype, pd.DatetimeTZDtype) or str(raw["ts"].dt.tz) != "UTC":
        raise DataError("Bar times must be in UTC")
    schedule = session_schedule(start, end)
    if schedule.empty:
        raise DataError("There are no trading days between those dates")
    if raw.empty:
        raise DataError("The file has no bars in it")

    bars = raw[RAW_COLUMNS].sort_values("ts", kind="stable").reset_index(drop=True)
    left_out: dict[str, int] = {}

    def leave_out(bad: pd.Series, reason: str) -> None:
        nonlocal bars
        if bad.any():
            left_out[reason] = int(bad.sum())
            bars = bars[~bad].reset_index(drop=True)

    leave_out(~np.isfinite(bars[PRICES]).all(axis=1) | (bars[PRICES] <= 0).any(axis=1), "price missing, zero or negative")
    exact = bars[PRICES] / float(contract.tick)
    leave_out(((exact - exact.round()).abs() > 1e-6).any(axis=1), "price not on a valid tick")
    leave_out(
        (bars["high"] < bars[PRICES].max(axis=1)) | (bars["low"] > bars[PRICES].min(axis=1)),
        "high or low does not contain the open and close",
    )
    leave_out(~(bars["volume"] >= 0), "volume missing or negative")
    leave_out(bars["contract"].isna(), "contract unknown")
    leave_out(bars["ts"] != bars["ts"].dt.floor("min"), "time is not the start of a minute")
    leave_out(bars.duplicated(), "exact copy of another bar")
    leave_out(bars.duplicated("ts", keep=False), "two different bars for the same minute")
    bad = sum(count for reason, count in left_out.items() if reason != "exact copy of another bar")
    if bad > MAX_BAD_SHARE * len(raw):
        details = "; ".join(f"{count:,} {reason}" for reason, count in left_out.items())
        raise DataError(f"Too many bad bars to trust this file ({bad:,} of {len(raw):,}): {details}")

    bars["trading_day"] = assign_trading_days(bars["ts"], schedule)
    outside = bars["trading_day"].isna()
    outside_dates = bars.loc[outside, "ts"].dt.tz_convert(EASTERN).dt.strftime("%Y-%m-%d")
    outside_hours = {day: int(n) for day, n in outside_dates.value_counts().sort_index().items()}
    bars = bars[~outside].reset_index(drop=True)

    # Continuous contracts switch at midnight UTC, an hour or two into the trading day. Keep only
    # the contract the day finished on, so a day never mixes two price levels.
    final = bars.groupby("trading_day")["contract"].transform("last")
    leave_out(bars["contract"] != final, "old contract in the first hours of a roll day")

    bars["volume"] = bars["volume"].astype("int64")
    days = _coverage(bars, schedule)
    return bars[BAR_COLUMNS], CoverageReport(contract.symbol, source, days, left_out, outside_hours)


def _minutes(delta: pd.Timedelta) -> int:
    return 0 if pd.isna(delta) else int(delta / MINUTE)


def _coverage(bars: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    by_day = {day: group for day, group in bars.groupby("trading_day")}
    rows = []
    previous_contract = None
    for day, session in schedule.iterrows():
        group = by_day.get(day)
        times = group["ts"] if group is not None else pd.Series([], dtype=bars["ts"].dtype)
        paused = session["break_end"] - session["break_start"]
        expected = _minutes(session["close"] - session["open"] - paused)
        expected_rth = _minutes(session["rth_close"] - session["rth_open"])
        in_rth = int(((times >= session["rth_open"]) & (times < session["rth_close"])).sum())

        # Minutes since the open, with any 16:15 pause removed so it does not look like a gap.
        after_pause = times >= session["break_end"]
        offsets = ((times - session["open"] - after_pause * paused) / MINUTE).to_numpy()
        gap = int(np.diff(np.concatenate([[-1], offsets, [expected]])).max() - 1)

        contract = group["contract"].iloc[0] if group is not None else None
        missing_rth = expected_rth - in_rth
        if group is None:
            status = "missing"
        elif gap > MAX_GAP or (session["stocks_open"] and missing_rth > MAX_MISSING_RTH):
            status = "incomplete"
        else:
            status = "ok"
        rows.append(
            {
                "status": status,
                "contract": contract,
                "roll": bool(contract and previous_contract and contract != previous_contract),
                "early_close": bool(session["early_close"]),
                "stocks_open": bool(session["stocks_open"]),
                "bars": len(times),
                "missing_bars": expected - len(times),
                "missing_rth": missing_rth,
                "longest_gap": gap,
            }
        )
        previous_contract = contract or previous_contract
    return pd.DataFrame(rows, index=schedule.index)
