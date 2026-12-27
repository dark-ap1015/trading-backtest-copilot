"""Replays trades through a prop firm evaluation, from one start date or from all of them.

All money is in cents. The account's live equity is its balance plus open profit, after costs.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import median
from typing import Literal

import pandas as pd

from backend.engine.contracts import Contract
from backend.engine.profiles import PropProfile
from backend.engine.trades import Costs, Order, Trade, TradeList, TradeRules, build_trades, net_cents

ENGINE_VERSION = "3"  # raise this whenever a change could alter any result

Status = Literal["passed", "failed", "unfinished"]
MIN_TRADES = 100


@dataclass(slots=True)
class Breach:
    rule: Literal["drawdown", "daily_loss", "time_limit"]
    time: pd.Timestamp
    trade: int | None  # index in the trade list
    equity: int  # when the rule was broken
    limit: int  # the floor or daily loss level at that moment
    final_balance: int  # after closing the position, including slippage


@dataclass(slots=True)
class TradeResult:
    trade: int
    net: int
    balance: int
    floor: int
    closed_by: str  # the trade's own exit reason, or drawdown or daily_loss


@dataclass(slots=True)
class DayResult:
    trading_day: pd.Timestamp
    balance: int
    floor: int  # the floor that applied at the end of the day, before any end-of-day rise


@dataclass(slots=True)
class Evaluation:
    start: pd.Timestamp
    status: Status
    end: pd.Timestamp
    days: int  # trading days used, counting the first and last
    trade_count: int
    balance: int
    breach: Breach | None = None
    # Filled in only when detail is asked for.
    closest_to_floor: int | None = None
    trades: list[TradeResult] = field(default_factory=list)
    day_results: list[DayResult] = field(default_factory=list)


def simulate(
    trades: Sequence[Trade],
    days: Sequence[pd.Timestamp],
    start: int,
    profile: PropProfile,
    contract: Contract,
    costs: Costs,
    detail: bool = False,
    _by_day: dict | None = None,
) -> Evaluation:
    """One evaluation that begins on days[start]. `days` are all the trading days in the data."""
    by_day = _by_day if _by_day is not None else _group(trades)
    size = profile.account_size * 100
    goal = profile.profit_target * 100
    drawdown = profile.max_drawdown * 100
    lock = None if profile.drawdown_lock_balance is None else profile.drawdown_lock_balance * 100
    daily_limit = None if profile.daily_loss_limit is None else profile.daily_loss_limit * 100
    intraday = profile.drawdown_mode == "intraday_trailing"

    def floor_from(high_point: int) -> int:
        level = high_point - drawdown
        return level if lock is None else min(level, lock)

    balance = size
    floor = size - drawdown
    best_day = traded_days = count = 0
    closest = drawdown
    trade_results: list[TradeResult] = []
    day_results: list[DayResult] = []

    def finish(status: Status, day_index: int, breach: Breach | None = None) -> Evaluation:
        if detail and (not day_results or day_results[-1].trading_day != days[day_index]):
            day_results.append(DayResult(days[day_index], balance, floor))
        return Evaluation(
            days[start], status, days[day_index], day_index - start + 1, count, balance, breach,
            closest if detail else None, trade_results, day_results,
        )  # fmt: skip

    for d in range(start, len(days)):
        if profile.max_calendar_days and (days[d] - days[start]).days >= profile.max_calendar_days:
            expired = Breach("time_limit", days[d], None, balance, floor, balance)
            return finish("failed", max(start, d - 1), expired)

        day_start = balance
        day_level = None if daily_limit is None else day_start - daily_limit
        traded_days += days[d] in by_day

        for index, trade in by_day.get(days[d], ()):
            count += 1
            per_tick = contract.tick_value_cents * trade.contracts
            commission = costs.commission_cents * trade.contracts
            before = balance
            base = balance - commission
            limit = floor if day_level is None else max(floor, day_level)
            closed_by = trade.exit_reason
            breach = None

            # Skip the minute-by-minute walk when even the worst moment is clear of every limit.
            highest_floor = max(floor, floor_from(base + trade.high * per_tick)) if intraday else floor
            safe = base + trade.low * per_tick > max(limit, highest_floor)
            if safe and not detail:
                if intraday:
                    floor = highest_floor
            else:
                for moment, profit, jumped in trade.path:
                    equity = base + profit * per_tick
                    limit = floor if day_level is None else max(floor, day_level)
                    if equity > limit:
                        if intraday:
                            floor = max(floor, floor_from(equity))
                        closest = min(closest, equity - floor)
                        continue
                    if not jumped:  # price passed through the limit, so it was closed there
                        profit = (limit - base) // per_tick
                        equity = base + profit * per_tick
                    rule = "drawdown" if equity <= floor else "daily_loss"
                    level = floor if rule == "drawdown" else day_level
                    balance = base + (profit - costs.slippage_ticks) * per_tick - commission
                    breach = Breach(rule, moment, index, equity, level, balance)
                    closed_by = rule
                    break

            if breach is None:
                balance = base + trade.profit_ticks * per_tick - commission
            # Exit costs can push the final balance through a limit that open profit had cleared.
            if (breach is None or breach.rule == "daily_loss") and balance <= floor:
                breach = Breach("drawdown", trade.exit_time if breach is None else breach.time, index, balance, floor, balance)
            elif breach is None and day_level is not None and balance <= day_level:
                breach = Breach("daily_loss", trade.exit_time, index, balance, day_level, balance)
            closest = min(closest, balance - floor)

            if detail:
                trade_results.append(TradeResult(index, balance - before, balance, floor, closed_by))
            if breach:
                if breach.rule == "drawdown" or profile.daily_loss_action == "fail":
                    return finish("failed", d, breach)
                break  # done for today; the account carries on tomorrow

            profit_so_far = balance - size
            best = max(best_day, balance - day_start)
            consistent = not profile.consistency_pct or best * 100 <= profile.consistency_pct * profit_so_far
            if profit_so_far >= goal and consistent and traded_days >= profile.min_trading_days:
                return finish("passed", d)

        best_day = max(best_day, balance - day_start)
        if detail:
            day_results.append(DayResult(days[d], balance, floor))
        if profile.drawdown_mode == "eod_trailing":
            floor = max(floor, floor_from(balance))

    return finish("unfinished", len(days) - 1)


def _group(trades: Sequence[Trade]) -> dict[pd.Timestamp, list[tuple[int, Trade]]]:
    by_day: dict[pd.Timestamp, list[tuple[int, Trade]]] = {}
    for i, trade in enumerate(trades):
        by_day.setdefault(trade.trading_day, []).append((i, trade))
    return by_day


@dataclass
class PassRate:
    """How the same strategy did from every start date. A historical count, not a probability."""

    evaluations: list[Evaluation]
    trades: TradeList
    net_profit: int  # every trade after costs, with no account rules applied

    @property
    def start_dates(self) -> int:
        return len(self.evaluations)

    @property
    def counts(self) -> dict[str, int]:
        found = Counter(e.status for e in self.evaluations)
        return {status: found[status] for status in ("passed", "failed", "unfinished")}

    @property
    def failures(self) -> dict[str, int]:
        """Failures by rule, most common first."""
        return dict(Counter(e.breach.rule for e in self.evaluations if e.status == "failed").most_common())

    @property
    def percent_passed(self) -> float:
        """Share of all start dates, so unfinished ones count against it."""
        return 100 * self.counts["passed"] / self.start_dates if self.start_dates else 0.0

    @property
    def median_days_to_pass(self) -> float | None:
        days = [e.days for e in self.evaluations if e.status == "passed"]
        return median(days) if days else None


@dataclass
class BacktestResult:
    profile: PropProfile
    worst: PassRate  # the headline
    best: PassRate
    warnings: list[str]

    @property
    def order_dependent(self) -> int:
        """Start dates whose verdict depends on price order inside a single minute."""
        pairs = zip(self.worst.evaluations, self.best.evaluations, strict=True)
        return sum(a.status != b.status for a, b in pairs)


def run_backtest(
    bars: pd.DataFrame,
    signals: pd.DataFrame,
    contract: Contract,
    profile: PropProfile,
    rules: TradeRules,
    costs: Costs,
) -> BacktestResult:
    """Start a new evaluation on every trading day in the data, in both price orders."""
    days = list(pd.DatetimeIndex(bars["trading_day"].unique()))
    limit = profile.contract_limit(contract)

    def run(order: Order) -> PassRate:
        made = build_trades(bars, signals, contract, rules, costs, limit, profile.flat_by_et, order)
        by_day = _group(made.trades)
        evaluations = [
            simulate(made.trades, days, i, profile, contract, costs, _by_day=by_day) for i in range(len(days))
        ]
        return PassRate(evaluations, made, sum(net_cents(t, contract, costs) for t in made.trades))

    worst = run("worst")
    result = BacktestResult(profile, worst, run("best"), [])
    result.warnings = _warnings(result, contract, costs)
    return result


def _warnings(result: BacktestResult, contract: Contract, costs: Costs) -> list[str]:
    trades = result.worst.trades.trades
    if not trades:
        return ["The strategy made no trades."]
    warnings = []
    if len(trades) < MIN_TRADES:
        warnings.append(f"Only {len(trades)} trades. Below {MIN_TRADES}, luck can easily explain the result.")
    total = result.worst.net_profit
    if total > 0:
        by_trade = [net_cents(t, contract, costs) for t in trades]
        by_day: Counter = Counter()
        for trade, net in zip(trades, by_trade, strict=True):
            by_day[trade.trading_day] += net
        if max(by_trade) * 2 > total:
            warnings.append("One trade made more than half of the profit.")
        elif max(by_day.values()) * 2 > total:
            warnings.append("One day made more than half of the profit.")
    if result.order_dependent:
        warnings.append(
            f"The verdict on {result.order_dependent} start dates depends on price order inside one minute, "
            "which this data can't show."
        )
    if not result.profile.verified_on and result.profile.id != "custom":
        warnings.append(f"Nobody has checked the {result.profile.label} rules on the firm's site yet.")
    return warnings
