"""Prop firm rules, checked against hand-worked accounts. One ES tick is $12.50, one point is $50."""

import json
import random

import pandas as pd
import pytest

from backend.engine.contracts import get_contract
from backend.engine.evaluation import run_backtest, simulate
from backend.engine.profiles import PRESETS, PropProfile, all_presets, public_presets
from backend.engine.trades import Costs, Trade, TradeRules
from tests.test_trades import make_bars, signal

ES = get_contract("ES")
FREE = Costs(commission_cents=0, slippage_ticks=0)
DAYS = list(pd.bdate_range("2024-02-05", periods=40))
K = 100  # cents in a dollar


def rules(**changes):
    base = dict(
        id="custom", firm="Custom", label="Test", account_size=50_000, profit_target=3_000, max_drawdown=2_000,
        drawdown_mode="static", max_minis=10, max_micros=100,
    )  # fmt: skip
    return PropProfile(**(base | changes))


def trade(day, *points, contracts=1, jumped=False):
    """A long trade whose open profit visits each number of points, then closes at the last one."""
    start = DAYS[day].tz_localize("America/New_York").tz_convert("UTC") + pd.Timedelta(hours=10)
    ticks = [0, *(int(p * 4) for p in points)]
    path = [(start + pd.Timedelta(minutes=i), t, jumped or i == 0) for i, t in enumerate(ticks)]
    return Trade(
        DAYS[day], "long", contracts, path[0][0], 20_000, 19_000, None, path[-1][0], 20_000 + ticks[-1], "flat",
        path, min(ticks), max(ticks),
    )  # fmt: skip


def evaluate(trades, days=10, start=0, costs=FREE, **changes):
    fast = simulate(trades, DAYS[:days], start, rules(**changes), ES, costs)
    full = simulate(trades, DAYS[:days], start, rules(**changes), ES, costs, detail=True)
    assert (fast.status, fast.end, fast.balance, fast.breach) == (full.status, full.end, full.balance, full.breach)
    return full


def floors(result):
    return [d.floor // K for d in result.day_results]


def test_static_floor_never_moves():
    r = evaluate([trade(0, 20), trade(1, -39), trade(2, -20)], days=3)  # +1,000, -1,950, -1,000
    assert floors(r) == [48_000] * 3
    # 49,050 less 1,000 crosses 48,000 on the third day, 21 points down.
    r = evaluate([trade(0, 20), trade(1, -39), trade(2, -25)])
    assert (r.status, r.breach.rule, r.breach.trade, r.balance) == ("failed", "drawdown", 2, 48_000 * K)


def test_end_of_day_floor_is_checked_during_the_day():
    # Closes green on the day, but open loss reached the floor first.
    r = evaluate([trade(0, 10), trade(1, -40, 5)], drawdown_mode="eod_trailing")
    assert (r.status, r.breach.limit, r.balance) == ("failed", 48_500 * K, 48_500 * K)


def test_end_of_day_floor_follows_closing_balance_not_open_profit():
    # +2,500 open but closes +500, then -1,000
    r = evaluate([trade(0, 50, 10), trade(1, -20)], days=3, drawdown_mode="eod_trailing")
    assert floors(r) == [48_000, 48_500, 48_500]


def test_intraday_floor_can_fail_a_trade_that_closes_green():
    # 2 contracts: up 30 points is 53,000, so the floor is 51,000. The pullback to +9 is 50,900.
    t = trade(0, 30, 9, 12, contracts=2)
    r = evaluate([t], drawdown_mode="intraday_trailing")
    assert t.profit_ticks > 0
    assert (r.status, r.breach.rule, r.breach.limit, r.breach.equity) == ("failed", "drawdown", 51_000 * K, 51_000 * K)
    assert r.breach.time == t.path[2][0]
    assert evaluate([t], drawdown_mode="eod_trailing").status == "unfinished"


def test_same_breach_starting_from_price_bars():
    moves = {"10:05": (5000, 5030, 5000, 5030), "10:06": (5030, 5030, 5009, 5012)}
    result = run_backtest(
        make_bars(moves), signal(stop=4980, target=float("nan")), ES,
        rules(drawdown_mode="intraday_trailing", profit_target=5_000), TradeRules(contracts=2), FREE,
    )  # fmt: skip
    assert result.worst.trades.trades[0].profit_ticks == 48
    assert result.worst.failures == {"drawdown": 1}


@pytest.mark.parametrize("mode", ["eod_trailing", "intraday_trailing"])
def test_floor_stops_at_the_lock(mode):
    r = evaluate([trade(0, 55), trade(1, 1)], days=3, drawdown_mode=mode, drawdown_lock_balance=50_000)
    assert floors(r)[-1] == 50_000  # 52,750 less 2,000 would be 50,750


def test_daily_loss_stops_the_day_or_fails_the_account():
    trades = [trade(0, -25, 10), trade(0, 30), trade(1, 10)]
    r = evaluate(trades, days=2, daily_loss_limit=1_000)
    assert r.status == "unfinished"
    assert [t.trade for t in r.trades] == [0, 2]  # the second trade that day never happened
    assert r.trades[0].closed_by == "daily_loss"
    assert r.balance == (50_000 - 1_000 + 500) * K
    r = evaluate(trades, daily_loss_limit=1_000, daily_loss_action="fail")
    assert (r.status, r.breach.rule, r.breach.limit) == ("failed", "daily_loss", 49_000 * K)


def test_daily_loss_is_measured_from_that_days_start():
    r = evaluate([trade(0, 30), trade(1, -19), trade(1, -2)], days=3, daily_loss_limit=1_000)
    assert r.trades[-1].closed_by == "daily_loss"  # 51,500 down to 50,500, not from 50,000
    assert r.balance == 50_500 * K


def test_closing_a_breach_costs_more_than_the_limit():
    costs = Costs(commission_cents=250, slippage_ticks=1)
    r = evaluate([trade(0, -45)], costs=costs)
    # After the $2.50 entry fee, 159 ticks down is $48,010 and 160 ticks is $47,997.50, the first past the floor.
    assert r.breach.equity == 5_000_000 - 250 - 160 * 1250
    assert r.balance == r.breach.equity - 1250 - 250
    assert r.balance < r.breach.limit


def test_a_gap_past_the_floor_loses_the_whole_gap():
    r = evaluate([trade(0, -60, jumped=True)])
    assert r.breach.equity == r.balance == 47_000 * K


def test_a_daily_stop_that_lands_under_the_floor_fails():
    costs = Costs(commission_cents=0, slippage_ticks=4)
    r = evaluate([trade(0, -45)], costs=costs, daily_loss_limit=1_975)
    assert (r.status, r.breach.rule) == ("failed", "drawdown")


def test_consistency_raises_the_target():
    first = [trade(0, 40), trade(1, 20)]  # 2,000 then 1,000: at target, but the best day is 67%
    assert evaluate(first).status == "passed"
    assert evaluate(first, consistency_pct=55).status == "unfinished"
    # 2,000 / 0.55 is 3,636.36, so 3,600 is not enough and 3,650 is.
    assert evaluate([*first, trade(2, 12)], consistency_pct=55).status == "unfinished"
    r = evaluate([*first, trade(2, 13)], consistency_pct=55)
    assert (r.status, r.days) == ("passed", 3)


def test_minimum_trading_days_delays_a_pass():
    trades = [trade(0, 60), trade(3, 1)]
    assert evaluate(trades).days == 1
    r = evaluate(trades, min_trading_days=2)
    assert (r.status, r.days) == ("passed", 4)


def test_time_limit_and_unfinished_are_different():
    r = evaluate([trade(0, 1)], days=40, max_calendar_days=30)
    assert (r.status, r.breach.rule) == ("failed", "time_limit")
    assert r.breach.time - r.start >= pd.Timedelta(days=30)
    assert evaluate([trade(0, 1)], days=10, max_calendar_days=30).status == "unfinished"


def test_pass_rate_starts_on_every_day_and_keeps_unfinished_runs():
    days = ["2024-01-03", "2024-01-04", "2024-01-05"]
    up, down = {"10:05": (5000, 5061, 5000, 5000)}, {"10:05": (5000, 5000, 4959, 5000)}
    bars = pd.concat([make_bars(m, d) for m, d in zip([up, down, {}], days, strict=True)], ignore_index=True)
    signals = pd.concat([signal(stop=4960, target=5060, day=d) for d in days[:2]])
    result = run_backtest(bars, signals, ES, rules(), TradeRules(contracts=1), FREE)
    assert result.worst.counts == {"passed": 1, "failed": 1, "unfinished": 1}
    assert result.worst.percent_passed == pytest.approx(100 / 3)
    assert result.worst.median_days_to_pass == 1
    assert any("Only 2 trades" in w for w in result.warnings)
    assert any("One trade made more than half" in w for w in result.warnings)


def test_reports_when_the_verdict_depends_on_order_inside_a_minute():
    bars = make_bars({"10:05": (5000, 5061, 4959, 5000)})
    result = run_backtest(bars, signal(stop=4960, target=5060), ES, rules(), TradeRules(contracts=1), FREE)
    assert (result.worst.counts["failed"], result.best.counts["passed"]) == (1, 1)
    assert result.order_dependent == 1
    assert any("price order inside one minute" in w for w in result.warnings)


@pytest.mark.parametrize("mode", ["static", "eod_trailing", "intraday_trailing"])
def test_shortcut_matches_the_full_walk_on_random_trades(mode):
    rng = random.Random(7)
    for _ in range(150):
        trades = [
            trade(d, *(rng.randint(-45, 45) for _ in range(6)), jumped=rng.random() < 0.2)
            for d in range(12) for _ in range(rng.randint(0, 2))
        ]  # fmt: skip
        evaluate(
            trades, days=12, costs=Costs(commission_cents=250), drawdown_mode=mode, consistency_pct=55,
            daily_loss_limit=rng.choice([None, 1_000]), drawdown_lock_balance=rng.choice([None, 50_000]),
        )  # fmt: skip


def test_presets_load_and_stay_hidden_until_verified():
    assert set(all_presets()) == {"topstep-50k", "apex-50k-eod", "apex-50k-intraday"}
    for path in PRESETS.glob("*.json"):
        data = json.loads(path.read_text())
        assert path.name == f"{data['id']}.v{data['version']}.json"
        assert data["source_url"].startswith("https://")
    assert all(p.verified_on for p in public_presets().values())


def test_an_unknown_contract_limit_stops_the_run():
    with pytest.raises(ValueError, match="no micro contract limit yet"):
        all_presets()["apex-50k-intraday"].model_copy(update={"max_micros": None}).contract_limit(get_contract("MES"))


@pytest.mark.parametrize("bad", [{"max_drawdown": 50_000}, {"drawdown_lock_balance": 47_000}, {"typo": 1}])
def test_impossible_rules_are_refused(bad):
    with pytest.raises(ValueError):
        rules(**bad)
