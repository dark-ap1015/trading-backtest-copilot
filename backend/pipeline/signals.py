"""Steps 2 and 3: write the signal code, run it, and refuse it if it is broken or saw the future."""

import ast
import json
import random
import re
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from backend.engine.bars import prior_day_levels, resample_bars, rth_only
from backend.engine.sessions import EASTERN
from backend.pipeline import PipelineError
from backend.pipeline.llm import Usage, ask_text
from backend.pipeline.prompts import CODE_SYSTEM
from backend.pipeline.sandbox import Box, CodeError
from backend.pipeline.spec import StrategySpec, session_minutes
from backend.settings import settings

FIXES = 2
MAX_WRONG_SIDE = 0.2  # above this share, the code is wrong rather than unlucky
BoxFactory = Callable[[str, dict], Box]
OnStage = Callable[[str], None]


@dataclass
class SignalSet:
    code: str
    signals: pd.DataFrame  # time, direction, stop, target
    dropped: dict[str, int]
    cuts_checked: int


def strategy_bars(bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """The only data signal code ever sees."""
    out = resample_bars(bars, minutes)
    regular = rth_only(bars).groupby("trading_day")["ts"].agg(["min", "max"])
    limits = regular.reindex(out["trading_day"]).reset_index(drop=True)
    inside = (out["ts"] >= limits["min"]) & (out["ts"] <= limits["max"])
    levels = prior_day_levels(bars).reindex(out["trading_day"]).reset_index(drop=True)
    return pd.DataFrame(
        {
            "time": out["ts"].dt.tz_convert(EASTERN), "end": out["end"].dt.tz_convert(EASTERN),
            "open": out["open"], "high": out["high"], "low": out["low"], "close": out["close"],
            "volume": out["volume"], "trading_day": out["trading_day"], "rth": inside,
            "prior_high": levels["prior_high"], "prior_low": levels["prior_low"], "prior_close": levels["prior_close"],
            "contract": out["contract"].astype(str),
        }
    )  # fmt: skip


def clean_table(raw: pd.DataFrame, bar_count: int) -> pd.DataFrame:
    """Turn untrusted text into numbers, or say what is wrong with it."""
    if list(raw.columns) != ["bar", "direction", "stop", "target"]:
        raise CodeError("The signals must have the columns bar, direction, stop, target")
    if len(raw) > bar_count:
        raise CodeError("There are more signals than bars")
    bar = pd.to_numeric(raw["bar"], errors="coerce")
    stop = pd.to_numeric(raw["stop"], errors="coerce")
    empty = raw["target"].str.strip().str.lower().isin(["", "nan", "none", "<na>"])
    target = pd.to_numeric(raw["target"].mask(empty), errors="coerce")
    if not (bar.between(0, bar_count - 1) & (bar % 1 == 0)).all():
        raise CodeError("Every bar must be an index from the bars table")
    if bar.duplicated().any():
        raise CodeError("There are two signals on the same bar")
    if not raw["direction"].isin(["long", "short"]).all():
        raise CodeError('Every direction must be "long" or "short"')
    if not (np.isfinite(stop) & (stop > 0)).all():
        raise CodeError("Every signal needs a stop price")
    if not (empty | (np.isfinite(target) & (target > 0))).all():
        raise CodeError("Every target must be a price or NaN")
    table = pd.DataFrame({"bar": bar.astype("int64"), "direction": raw["direction"], "stop": stop, "target": target})
    return table.sort_values("bar", ignore_index=True)


def to_engine(table: pd.DataFrame, bars: pd.DataFrame, spec: StrategySpec) -> tuple[pd.DataFrame, dict[str, int]]:
    """Apply the confirmed rules that are ours to enforce, whatever the code did."""
    at = bars.iloc[table["bar"]].reset_index(drop=True)
    sign = table["direction"].map({"long": 1, "short": -1}).astype("int64")
    if spec.direction != "both" and (table["direction"] != spec.direction).any():
        raise CodeError(f"The strategy is {spec.direction} only, but the code returned the other direction")

    clock = at["end"].dt.hour * 60 + at["end"].dt.minute
    since_open = (clock - 18 * 60) % (24 * 60)
    start, end = session_minutes(spec.window_start_et), session_minutes(spec.window_end_et)
    in_window = since_open.between(start, end)
    wrong_side = (sign * (at["close"] - table["stop"]) <= 0) | (sign * (table["target"] - at["close"]) <= 0)
    if in_window.any() and wrong_side[in_window].mean() > MAX_WRONG_SIDE:
        raise CodeError("Many stops or targets are on the wrong side of the signal bar's close")
    far = (table["stop"] - at["close"]).abs() > 0.2 * at["close"]
    if far.any():
        raise CodeError("Some stops are more than 20% away from the price")

    keep = in_window & ~wrong_side
    dropped = {
        "outside your entry window": int((~in_window).sum()),
        "stop or target on the wrong side of the price": int((in_window & wrong_side).sum()),
    }
    signals = pd.DataFrame(
        {"time": at["end"], "direction": table["direction"], "stop": table["stop"], "target": table["target"]}
    )[keep].reset_index(drop=True)
    return signals, {k: v for k, v in dropped.items() if v}


def choose_cuts(table: pd.DataFrame, bars: pd.DataFrame) -> list[int]:
    """Where to stop the data for the look-ahead check, as numbers of bars to keep.

    Right after a signal catches code that peeks one bar ahead. Earlier the same day
    catches code that uses the finished day. Spread-out points catch whole-data averages.
    """
    rng = random.Random(len(bars))
    cuts = {len(bars) * i // 4 for i in (1, 2, 3)}
    signal_bars = table["bar"].tolist()
    for i in range(5):
        if not signal_bars:
            break
        bar = signal_bars[(2 * i + 1) * len(signal_bars) // 10]
        cuts.add(bar + 1)
        day = bars["trading_day"].searchsorted(bars["trading_day"].iloc[bar])
        if bar > day:
            cuts.add(rng.randint(int(day) + 1, bar))
    return sorted(c for c in cuts if 0 < c < len(bars))


def check_lookahead(code: str, params: dict, table: pd.DataFrame, bars: pd.DataFrame, make_box: BoxFactory) -> int:
    """Rerun on shortened data. The later bars are not in the sandbox yet, so they can't be used."""
    cuts = choose_cuts(table, bars)
    sent = 0
    with make_box(code, params) as box:
        for cut in cuts:
            box.add_bars(bars.iloc[sent:cut])
            sent = cut
            found = clean_table(box.run(), cut)
            expected = table[table["bar"] < cut]
            same = (
                found["bar"].tolist() == expected["bar"].tolist()
                and found["direction"].tolist() == expected["direction"].tolist()
                and np.allclose(found["stop"], expected["stop"], rtol=0, atol=1e-6)
                and np.allclose(found["target"], expected["target"], rtol=0, atol=1e-6, equal_nan=True)
            )
            if not same:
                raise CodeError(
                    f"LOOK-AHEAD: with data ending at {bars['end'].iloc[cut - 1]}, the signals up to then changed. "
                    "The code uses bars that had not happened yet."
                )
    return len(cuts)


def extract_code(reply: str) -> str:
    if reply.strip().startswith("UNSUPPORTED:"):
        reason = reply.strip().removeprefix("UNSUPPORTED:").strip()[:300]
        raise PipelineError(f"These rules can't be tested as written: {reason}")
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", reply, re.DOTALL)
    code = max(blocks, key=len) if blocks else reply
    try:
        names = [n.name for n in ast.parse(code).body if isinstance(n, ast.FunctionDef)]
    except (SyntaxError, ValueError) as e:
        raise CodeError(f"The code is not valid Python: {e}") from None
    if "generate_signals" not in names:
        raise CodeError("The reply has no function called generate_signals")
    return code.strip() + "\n"


def _attempt(code: str, params: dict, bars: pd.DataFrame, spec: StrategySpec, make_box: BoxFactory, on_stage: OnStage):
    on_stage("testing_signals")
    with make_box(code, params) as box:
        box.add_bars(bars)
        table = clean_table(box.run(), len(bars))
    signals, dropped = to_engine(table, bars, spec)
    on_stage("checking_lookahead")
    cuts = check_lookahead(code, params, table, bars, make_box)
    return SignalSet(code, signals, dropped, cuts)


def make_signals(
    spec: StrategySpec, bars: pd.DataFrame, make_box: BoxFactory, usage: Usage, on_stage: OnStage, code: str | None = None
) -> SignalSet:
    """Signals for `bars` (from strategy_bars). Pass `code` to rerun code that was accepted before."""
    params = spec.model_dump(exclude={"assumptions"})
    if code is not None:
        try:
            return _attempt(code, params, bars, spec, make_box, on_stage)
        except CodeError as e:
            raise PipelineError(_give_up(str(e))) from None

    request = json.dumps({"strategy": params, "assumptions": [a.text for a in spec.assumptions]})
    message, error = request, ""
    for _ in range(FIXES + 1):
        on_stage("writing_signals")
        reply = ask_text(settings.model_code, CODE_SYSTEM, message, usage)
        try:
            return _attempt(extract_code(reply), params, bars, spec, make_box, on_stage)
        except CodeError as e:
            error = str(e)
            message = (
                f"{request}\n\nYour earlier code was rejected.\n\nCode:\n{reply}\n\nProblem:\n{error}\n\n"
                "Fix the cause and reply with the whole corrected function."
            )
    raise PipelineError(_give_up(error))


def _give_up(error: str) -> str:
    if error.startswith("LOOK-AHEAD"):
        return (
            "We stopped this test because the signal code kept using prices from the future, which would make the result "
            "look better than it is. Try describing when each condition is known, such as 'after the bar closes'."
        )
    return "We couldn't turn these rules into working signals. Try making the entry and stop rules more exact."
