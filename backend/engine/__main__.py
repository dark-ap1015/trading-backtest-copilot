"""Try the engine from the command line with one fixed example strategy.

    python -m backend.engine ES --preset topstep-50k --commission 2.50

The example is an opening range breakout. It is here to check the engine, not as a suggestion.
"""

import argparse
import sys
from datetime import time

import pandas as pd

from backend.db import SessionLocal
from backend.engine.bars import resample_bars
from backend.engine.contracts import CONTRACTS, Contract, get_contract
from backend.engine.evaluation import BacktestResult, run_backtest, simulate
from backend.engine.profiles import all_presets
from backend.engine.sessions import EASTERN
from backend.engine.trades import Costs, TradeRules, net_cents
from backend.market_data import DataError
from backend.market_data.store import load_bars
from backend.private_use import data_problem


def opening_range_breakout(bars: pd.DataFrame, minutes: int = 15) -> pd.DataFrame:
    """First 5-minute close outside the 09:30 range each day. Stop at the other side, target twice the risk."""
    five = resample_bars(bars, 5, rth=True)
    signals = []
    for _, day in five.groupby("trading_day"):
        clock = day["ts"].dt.tz_convert(EASTERN)
        opened = clock.iloc[0].normalize() + pd.Timedelta(hours=9, minutes=30)
        in_range = clock < opened + pd.Timedelta(minutes=minutes)
        if clock.iloc[0] != opened or not in_range.any():
            continue
        high, low = day.loc[in_range, "high"].max(), day.loc[in_range, "low"].min()
        later = day[~in_range]
        broke = later[(later["close"] > high) | (later["close"] < low)]
        if len(broke):
            bar = broke.iloc[0]
            up = bar["close"] > high
            stop = low if up else high
            signals.append((bar["end"], "long" if up else "short", stop, bar["close"] + 2 * (bar["close"] - stop)))
    return pd.DataFrame(signals, columns=["time", "direction", "stop", "target"])


def dollars(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}${abs(cents) / 100:,.2f}"


def report(result: BacktestResult, contract: Contract, costs: Costs, days: list, show: int) -> None:
    worst, best = result.worst, result.best
    trades = worst.trades.trades
    print(f"{result.profile.label}, {contract.symbol}")
    print(f"  Historical pass rate: {worst.percent_passed:.0f}% of {worst.start_dates} start dates")
    print("  " + "   ".join(f"{k.capitalize()}: {v}" for k, v in worst.counts.items()))
    if worst.failures:
        print("  Failed by rule: " + ", ".join(f"{k} {v}" for k, v in worst.failures.items()))
    if worst.median_days_to_pass is not None:
        print(f"  Median trading days to pass: {worst.median_days_to_pass:g}")
    print(f"  If price order inside each minute were favourable: {best.percent_passed:.0f}%")
    print(f"  Trades: {len(trades)}   Net after costs, ignoring account rules: {dollars(worst.net_profit)}")
    for reason, count in worst.trades.skipped.items():
        print(f"  Signals skipped, {reason}: {count}")
    for warning in result.warnings:
        print(f"  Note: {warning}")

    first_failure = next((i for i, e in enumerate(worst.evaluations) if e.status == "failed"), None)
    if first_failure is not None:
        run = simulate(trades, days, first_failure, result.profile, contract, costs, detail=True)
        when = run.breach.time.tz_convert(EASTERN) if run.breach.time.tzinfo else run.breach.time
        print(f"\nExample failure, starting {run.start.date()}: {run.breach.rule} at {when:%Y-%m-%d %H:%M}")
        print(f"  Equity {dollars(run.breach.equity)}, limit {dollars(run.breach.limit)}, ", end="")
        print(f"after closing {dollars(run.breach.final_balance)}")

    if show:
        print(f"\nFirst {min(show, len(trades))} trades (times in New York)")
    for t in trades[:show]:
        entered, left = t.entry_time.tz_convert(EASTERN), t.exit_time.tz_convert(EASTERN)
        prices = f"{contract.to_price(t.entry_ticks):,.2f} -> {contract.to_price(t.exit_ticks):,.2f}"
        net = dollars(net_cents(t, contract, costs))
        print(f"  {entered:%Y-%m-%d %H:%M} to {left:%H:%M}  {t.direction:5} {t.contracts} at {prices}  {t.exit_reason:6} {net}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.engine", description=__doc__.splitlines()[0])
    parser.add_argument("symbol", choices=list(CONTRACTS))
    parser.add_argument("--preset", choices=list(all_presets()), required=True)
    parser.add_argument("--commission", type=float, required=True, help="dollars per contract, per side")
    parser.add_argument("--slippage", type=int, default=1, help="ticks per side")
    parser.add_argument("--contracts", type=int, default=1)
    parser.add_argument("--flat-by", type=time.fromisoformat, help="your own flat time in New York, such as 15:55")
    parser.add_argument("--source", choices=["synthetic", "databento"], default="synthetic")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--trades", type=int, default=5, help="how many trades to list")
    args = parser.parse_args()
    with SessionLocal() as db:
        if problem := data_problem(db, args.source):
            print(f"Stopped: {problem}", file=sys.stderr)
            return 1
    try:
        contract = get_contract(args.symbol)
        profile = all_presets()[args.preset]
        costs = Costs(commission_cents=round(args.commission * 100), slippage_ticks=args.slippage)
        rules = TradeRules(contracts=args.contracts, max_trades_per_day=1, flat_by_et=args.flat_by)
        bars = load_bars(args.source, args.symbol, args.start, args.end)
        result = run_backtest(bars, opening_range_breakout(bars), contract, profile, rules, costs)
    except (DataError, ValueError) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1
    if args.source == "synthetic":
        print("SYNTHETIC DATA: random prices. These results mean nothing about a real strategy.\n")
    report(result, contract, costs, list(pd.DatetimeIndex(bars["trading_day"].unique())), args.trades)
    return 0


if __name__ == "__main__":
    sys.exit(main())
