"""Step 4 output: one plain dictionary with every number the app and the review may use. Money is in dollars."""

from collections.abc import Iterable

import pandas as pd

from backend.engine.contracts import Contract
from backend.engine.evaluation import BacktestResult, Evaluation, simulate
from backend.engine.profiles import PropProfile
from backend.engine.sessions import EASTERN
from backend.engine.trades import Costs, Trade, net_cents


def _money(cents: int) -> float:
    return round(cents / 100, 2)


def _when(moment: pd.Timestamp) -> str:
    return (moment.tz_convert(EASTERN) if moment.tzinfo else moment).strftime("%Y-%m-%d %H:%M")


def verdict(result: BacktestResult) -> dict:
    worst = result.worst
    return {
        "historical_pass_rate_percent": round(worst.percent_passed, 1),
        "pass_rate_if_order_inside_minutes_was_favourable": round(result.best.percent_passed, 1),
        "start_dates": worst.start_dates,
        **worst.counts,
        "failed_by_rule": worst.failures,
        "median_trading_days_to_pass": worst.median_days_to_pass,
        "trades": len(worst.trades.trades),
        "net_after_costs": _money(worst.net_profit),
    }


def _groups(rows: Iterable[tuple[str, int]]) -> list[dict]:
    frame = pd.DataFrame(rows, columns=["group", "net"])
    return [
        {"group": name, "trades": len(g), "winners": int((g["net"] > 0).sum()), "net": _money(int(g["net"].sum()))}
        for name, g in frame.groupby("group", sort=True)
    ]


def _longest_losing_streak(nets: list[int]) -> int:
    longest = current = 0
    for net in nets:
        current = current + 1 if net < 0 else 0
        longest = max(longest, current)
    return longest


def _trade_row(number: int, trade: Trade, net: int, contract: Contract) -> dict:
    return {
        "number": number, "direction": trade.direction, "contracts": trade.contracts,
        "entry_time": _when(trade.entry_time), "entry_price": float(contract.to_price(trade.entry_ticks)),
        "stop": float(contract.to_price(trade.stop_ticks)),
        "target": None if trade.target_ticks is None else float(contract.to_price(trade.target_ticks)),
        "exit_time": _when(trade.exit_time), "exit_price": float(contract.to_price(trade.exit_ticks)),
        "exit_reason": trade.exit_reason, "net": _money(net),
        "best_open_profit": _money(contract.ticks_to_cents(trade.high, trade.contracts)),
        "worst_open_profit": _money(contract.ticks_to_cents(trade.low, trade.contracts)),
    }  # fmt: skip


_ENTRY = ("number", "direction", "contracts", "entry_time", "entry_price", "stop", "target")


def _typical(result: BacktestResult) -> int:
    """The account to show: the first one that ended the most common way."""
    evaluations = result.worst.evaluations
    counts = result.worst.counts
    status = max(("failed", "passed", "unfinished"), key=lambda s: counts[s])
    rule = next(iter(result.worst.failures), None) if status == "failed" else None
    return next(i for i, e in enumerate(evaluations) if e.status == status and (not rule or e.breach.rule == rule))


def _account(e: Evaluation, trade_rows: list[dict]) -> dict:
    breach = None
    if e.breach:
        breach = {
            "rule": e.breach.rule, "time": _when(e.breach.time), "equity": _money(e.breach.equity),
            "limit": _money(e.breach.limit), "balance_after_closing": _money(e.breach.final_balance),
            # The account was closed before this trade's own exit, so that exit is left out.
            "trade": None if e.breach.trade is None else {k: trade_rows[e.breach.trade][k] for k in _ENTRY},
        }  # fmt: skip
    return {
        "start": str(e.start.date()), "end": str(e.end.date()), "status": e.status, "trading_days": e.days,
        "final_balance": _money(e.balance), "closest_to_floor": _money(e.closest_to_floor), "breach": breach,
        "trades": [
            {"number": t.trade + 1, "net": _money(t.net), "balance": _money(t.balance), "floor": _money(t.floor), "closed_by": t.closed_by}
            for t in e.trades
        ],
        "days": [{"day": str(d.trading_day.date()), "balance": _money(d.balance), "floor": _money(d.floor)} for d in e.day_results],
    }  # fmt: skip


def build_result(
    result: BacktestResult, days: list, profile: PropProfile, contract: Contract, costs: Costs, skipped: dict[str, int]
) -> dict:
    trades = result.worst.trades.trades
    nets = [net_cents(t, contract, costs) for t in trades]
    rows = [_trade_row(i + 1, t, net, contract) for i, (t, net) in enumerate(zip(trades, nets, strict=True))]
    account = simulate(trades, days, _typical(result), profile, contract, costs, detail=True)
    entered = [t.entry_time.tz_convert(EASTERN) for t in trades]
    return {
        "verdict": verdict(result),
        "example_account": _account(account, rows),
        "groups": {
            "entry_hour": _groups((f"{t.hour:02}:00", n) for t, n in zip(entered, nets, strict=True)),
            "weekday": _groups((t.strftime("%A"), n) for t, n in zip(entered, nets, strict=True)),
            "direction": _groups((t.direction, n) for t, n in zip(trades, nets, strict=True)),
            "exit_reason": _groups((t.exit_reason, n) for t, n in zip(trades, nets, strict=True)),
        } if trades else {},
        "winners": sum(n > 0 for n in nets),
        "longest_losing_streak": _longest_losing_streak(nets),
        "signals_skipped": skipped | result.worst.trades.skipped,
        "warnings": result.warnings,
        "trades": rows,
    }  # fmt: skip
