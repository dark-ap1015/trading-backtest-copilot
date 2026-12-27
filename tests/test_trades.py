"""Fills, costs and exits, checked against hand-worked numbers. ES: 1 tick = 0.25 = $12.50."""

from datetime import time

import pandas as pd
import pytest

from backend.engine.contracts import get_contract
from backend.engine.sessions import EASTERN
from backend.engine.trades import Costs, TradeRules, build_trades, net_cents

ES = get_contract("ES")
FREE = Costs(commission_cents=0, slippage_ticks=0)
ONE = TradeRules(contracts=1)
DAY = "2024-01-03"


def et(clock, day=DAY):
    return pd.Timestamp(f"{day} {clock}", tz=EASTERN).tz_convert("UTC")


def make_bars(moves, day=DAY, start="09:30", end="16:59"):
    """Price sits at 5000, then follows `moves`: {"10:01": (open, high, low, close)}."""
    rows, last = [], 5000.0
    for ts in pd.date_range(et(start, day), et(end, day), freq="min"):
        bar = moves.get(ts.tz_convert(EASTERN).strftime("%H:%M"), (last,) * 4)
        last = float(bar[3])
        rows.append((ts, pd.Timestamp(day), *map(float, bar), 10, "ESH4"))
    return pd.DataFrame(rows, columns=["ts", "trading_day", "open", "high", "low", "close", "volume", "contract"])


def signal(clock="10:00", direction="long", stop=4990.0, target=5010.0, day=DAY):
    return pd.DataFrame([(et(clock, day), direction, stop, target)], columns=["time", "direction", "stop", "target"])


def run(moves, signals=None, rules=ONE, costs=FREE, order="worst", flat=None, limit=10):
    return build_trades(make_bars(moves), signal() if signals is None else signals, ES, rules, costs, limit, flat, order)


def only(moves, *args, **kwargs):
    made = run(moves, *args, **kwargs)
    assert len(made.trades) == 1, made.skipped
    return made.trades[0]


def test_fills_at_the_next_open_not_the_signal_close():
    t = only({"09:59": (5000, 5000, 5000, 5000), "10:00": (5002, 5002, 5002, 5002), "10:05": (5002, 5011, 5002, 5011)})
    assert t.entry_time == et("10:00")
    assert t.entry_ticks == 5002 * 4
    assert (t.exit_reason, t.exit_ticks) == ("target", 5010 * 4)


def test_costs_on_a_winner_and_a_loser():
    costs = Costs(commission_cents=250, slippage_ticks=1)
    won = only({"10:05": (5000, 5011, 5000, 5011)}, costs=costs)
    # In at 5000.25, out at exactly 5010 (a limit order pays no slippage): 39 ticks, less $5.
    assert net_cents(won, ES, costs) == 39 * 1250 - 500
    lost = only({"10:05": (5000, 5000, 4989, 4989)}, costs=costs)
    # In at 5000.25, out at 4989.75: 42 ticks, plus $5.
    assert net_cents(lost, ES, costs) == -42 * 1250 - 500


def test_short_mirrors_long():
    costs = Costs(commission_cents=0, slippage_ticks=1)
    t = only({"10:05": (5000, 5012, 5000, 5012)}, signal(direction="short", stop=5010, target=4990), costs=costs)
    assert (t.entry_ticks, t.exit_ticks, t.exit_reason) == (19999, 20041, "stop")
    assert t.profit_ticks == -42


def test_a_touch_does_not_fill_the_target():
    assert only({"10:05": (5000, 5010, 5000, 5000)}).exit_reason == "flat"
    assert only({"10:05": (5000, 5010.25, 5000, 5000)}).exit_reason == "target"


def test_stop_and_target_in_one_bar():
    both = {"10:05": (5000, 5012, 4988, 5000)}
    assert only(both).exit_reason == "stop"
    assert only(both, order="best").exit_reason == "target"


def test_gap_through_a_stop_fills_at_the_worse_price():
    t = only({"10:05": (4980, 4985, 4975, 4985)}, costs=Costs(commission_cents=0, slippage_ticks=1))
    assert (t.exit_reason, t.exit_ticks) == ("stop", 4980 * 4 - 1)


def test_gap_past_the_target_earns_only_the_target():
    t = only({"10:05": (5020, 5020, 5020, 5020)})
    assert (t.exit_reason, t.exit_ticks, t.high) == ("target", 5010 * 4, 40)


def test_off_tick_prices_round_against_the_trader():
    t = only({}, signal(stop=4990.10, target=5010.10))
    assert (t.stop_ticks, t.target_ticks) == (4990 * 4, 5010 * 4 + 1)


@pytest.mark.parametrize(
    ("mine", "firm", "expected"),
    [(None, None, "16:59"), (None, time(16, 10), "16:09"), (time(15, 55), time(16, 10), "15:54")],
)
def test_forced_flat_uses_the_earliest_time(mine, firm, expected):
    t = only({}, rules=TradeRules(contracts=1, flat_by_et=mine), flat=firm)
    assert (t.exit_reason, t.exit_time) == ("flat", et(expected))


def test_early_close_beats_the_firms_flat_time():
    day = "2024-07-03"  # closes at 13:00 ET
    bars = make_bars({}, day, end="12:59")
    t = build_trades(bars, signal(day=day), ES, ONE, FREE, 5, time(16, 10)).trades[0]
    assert (t.exit_reason, t.exit_time) == ("flat", et("12:59", day))


def test_breakeven_stop_starts_on_the_next_bar():
    moves = {"10:05": (5000, 5006, 4999, 5005), "10:06": (5005, 5005, 4998, 4998)}
    t = only(moves, rules=TradeRules(contracts=1, breakeven_after=20))
    assert (t.exit_reason, t.exit_time, t.profit_ticks) == ("stop", et("10:06"), 0)


def test_trailing_stop_follows_the_best_price():
    moves = {"10:05": (5000, 5008, 5000, 5008), "10:06": (5008, 5008, 5001, 5001)}
    t = only(moves, rules=TradeRules(contracts=1, trail_distance=16))
    assert (t.exit_reason, t.exit_ticks) == ("stop", 5004 * 4)


def test_size_from_risk_counts_costs_and_respects_the_limit():
    costs = Costs(commission_cents=250, slippage_ticks=1)
    # One contract risks 42 ticks ($525) plus $5. $1,600 buys 3.
    assert only({}, rules=TradeRules(risk_cents=160_000), costs=costs).contracts == 3
    assert only({}, rules=TradeRules(risk_cents=160_000), costs=costs, limit=2).contracts == 2
    made = run({}, rules=TradeRules(risk_cents=50_000), costs=costs)
    assert made.skipped == {"one contract would risk too much": 1}


def test_too_many_contracts_is_refused():
    with pytest.raises(ValueError, match="over this account's limit of 5"):
        run({}, rules=TradeRules(contracts=6), limit=5)


def test_one_position_at_a_time_and_a_daily_limit():
    signals = pd.concat([signal("10:00"), signal("10:02"), signal("11:00")])
    moves = {"10:05": (5000, 5011, 5000, 5000)}
    made = run(moves, signals)
    assert [t.entry_time for t in made.trades] == [et("10:00"), et("11:00")]
    assert made.skipped == {"already in a trade": 1}
    made = run(moves, signals, rules=TradeRules(contracts=1, max_trades_per_day=1))
    assert len(made.trades) == 1
    assert made.skipped["daily trade limit reached"] == 1


def test_signals_that_cannot_be_traded_are_counted():
    assert run({}, signal(stop=5001)).skipped == {"price was already past the stop": 1}
    assert run({}, signal(target=4999)).skipped == {"price was already past the target": 1}
    assert run({}, signal("17:00")).skipped == {"no price within 5 minutes": 1}
    assert run({}, signal("16:30"), flat=time(16, 10)).skipped == {"too close to the flat time": 1}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"stop": float("nan")}, "needs a stop"),
        ({"target": float("inf")}, "real price"),
        ({"direction": "up"}, "long or short"),
        ({"time": pd.Timestamp("2024-01-03 10:00")}, "time zone"),
    ],
)
def test_bad_signals_are_refused(change, message):
    with pytest.raises(ValueError, match=message):
        run({}, signal().assign(**change))
