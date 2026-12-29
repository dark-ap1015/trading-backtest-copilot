"""Makes the saved examples on the public demo page.

    python -m backend.demo

Everything comes from random prices made in memory and two fixed strategies written here. It reads no price
files, no database and no .env values, and calls no AI or sandbox service.
"""

import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from backend.engine.contracts import get_contract
from backend.engine.profiles import all_presets
from backend.engine.sessions import EASTERN
from backend.engine.trades import Costs
from backend.market_data.bars_view import window
from backend.market_data.synthetic import synthetic_bars
from backend.market_data.validate import clean_bars
from backend.pipeline.run import Job, Progress, execute
from backend.pipeline.sandbox import HARNESS, CodeError, read_signals
from backend.pipeline.spec import StrategySpec

FOLDER = Path(__file__).resolve().parent.parent / "frontend" / "src" / "demo"
FIRST_DAY, LAST_DAY = "2024-01-02", "2024-12-31"

OPENING_RANGE = """\
import pandas as pd


def generate_signals(bars, params):
    signals = []
    for _, day in bars[bars["rth"]].groupby("trading_day"):
        opening, later = day.iloc[:3], day.iloc[3:]
        high, low = opening["high"].max(), opening["low"].min()
        broke = later[(later["close"] > high) | (later["close"] < low)]
        if len(broke):
            bar = broke.iloc[0]
            long = bar["close"] > high
            stop = low if long else high
            signals.append((bar.name, "long" if long else "short", stop, bar["close"] + 2 * (bar["close"] - stop)))
    return pd.DataFrame(signals, columns=["bar", "direction", "stop", "target"])
"""

PRIOR_DAY = """\
import pandas as pd


def generate_signals(bars, params):
    signals = []
    for _, day in bars[bars["rth"]].groupby("trading_day"):
        later = day[day["time"].dt.strftime("%H:%M") >= "09:45"]
        above = later["close"] > later["prior_high"]
        below = later["close"] < later["prior_low"]
        broke = later[above | below]
        if len(broke):
            bar = broke.iloc[0]
            side = 1 if bar["close"] > bar["prior_high"] else -1
            stop, target = bar["close"] - side * 20, bar["close"] + side * 40
            signals.append((bar.name, "long" if side == 1 else "short", stop, target))
    return pd.DataFrame(signals, columns=["bar", "direction", "stop", "target"])
"""


def _spec(**fields) -> StrategySpec:
    unused = dict.fromkeys(
        ("breakeven_after_points", "breakeven_after_r", "trail_points", "trail_after_points", "risk_dollars")
    )
    return StrategySpec(bar_minutes=5, direction="both", max_trades_per_day=1, assumptions=[], **unused | fields)


EXAMPLES = [
    {
        "slug": "opening-range",
        "title": "Opening range breakout",
        "description": "ES 15 minute opening range breakout on 5 minute bars, stop at the other side, target 2R.",
        "preset": "topstep-50k",
        "commission_cents": 250,
        "code": OPENING_RANGE,
        "spec": _spec(
            name="ES opening range breakout", symbol="ES", window_start_et="09:45", window_end_et="15:00",
            entry_rules=["The first 5-minute close outside the 09:30 to 09:45 range"],
            stop="The other side of the range", target="Twice the distance to the stop", contracts=1, flat_by_et="15:55",
        ),
    },
    {
        "slug": "prior-day",
        "title": "Prior day breakout",
        "description": "MNQ: after 9:45, trade the first 5 minute close beyond yesterday's range. 20 point stop, 40 target.",
        "preset": "apex-50k-eod",
        "commission_cents": 50,
        "code": PRIOR_DAY,
        "spec": _spec(
            name="MNQ prior day breakout", symbol="MNQ", window_start_et="09:45", window_end_et="15:00",
            entry_rules=["The first 5-minute close above yesterday's high or below yesterday's low"],
            stop="20 points from the signal's close", target="40 points from the signal's close", contracts=10,
            flat_by_et="15:55",
        ),
    },
]  # fmt: skip


class _OwnCodeBox:
    """Runs the sandbox's harness on this computer, only for the fixed code above. AI code goes to the sandbox."""

    def __init__(self, code: str, params: dict):
        if code not in (OPENING_RANGE, PRIOR_DAY):
            raise ValueError("Only the demo's own code may run outside the sandbox")
        self.code, self.params, self.parts = code, params, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def add_bars(self, bars: pd.DataFrame) -> None:
        self.parts.append(bars)

    def run(self) -> pd.DataFrame:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for file, text in (("harness.py", HARNESS), ("strategy.py", self.code), ("params.json", json.dumps(self.params))):
                (folder / file).write_text(text)
            for i, part in enumerate(self.parts):
                part.to_parquet(folder / f"bars_{i:03}.parquet", index=False)
            done = subprocess.run(
                [sys.executable, "harness.py"], cwd=folder, env={"PATH": os.environ["PATH"]}, capture_output=True, text=True
            )
            if done.returncode:
                raise CodeError(done.stderr)
            return read_signals((folder / "signals.csv").read_bytes())


def build(example: dict) -> dict:
    """One saved example: the run as the app would show it, and the price bars around each trade."""
    spec, contract = example["spec"], get_contract(example["spec"].symbol)
    raw = synthetic_bars(contract, FIRST_DAY, LAST_DAY)
    bars, _ = clean_bars(raw, contract, "synthetic", FIRST_DAY, LAST_DAY)
    profile = all_presets()[example["preset"]]
    costs = Costs(commission_cents=example["commission_cents"])
    job = Job(spec, profile, costs, "synthetic", code=example["code"])
    done = execute(job, Progress(), _OwnCodeBox, synthetic=bars, reviewer=lambda facts, usage: None)

    charts = {}
    for row in done.result["trades"]:
        entry, leave = (pd.Timestamp(row[k]).tz_localize(EASTERN) for k in ("entry_time", "exit_time"))
        day = bars.loc[bars["ts"] == entry.tz_convert("UTC"), "trading_day"].iloc[0]
        shown = window(bars[bars["trading_day"] == day], spec.bar_minutes, entry, leave)
        # Each bar as [time, open, high, low, close], which keeps the file small.
        shown["bars"] = [[b["time"], b["open"], b["high"], b["low"], b["close"]] for b in shown["bars"]]
        charts[str(row["number"])] = shown

    made = datetime(2026, 12, 1, tzinfo=UTC).isoformat()  # fixed, so rebuilding changes nothing
    run = {
        "id": 0, "kind": "test", "parent_id": None, "status": "done", "stage": None, "error": None,
        "name": spec.name, "symbol": spec.symbol, "account": profile.label, "verdict": done.result["verdict"],
        "synthetic_prices": True, "created_at": made, "finished_at": made, "description": example["description"],
        "spec": spec.model_dump(mode="json"), "profile": profile.model_dump(mode="json"), "costs": costs.model_dump(),
        "period": done.period, "code": done.code, "result": done.result, "review": None,
        "engine_version": done.engine_version, "data_version": done.data_version,
    }  # fmt: skip
    return {"title": example["title"], "run": run, "charts": charts}


def as_text(saved: dict) -> str:
    return json.dumps(saved, separators=(",", ":"), default=str) + "\n"


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for example in EXAMPLES:
        saved = build(example)
        path = FOLDER / f"{example['slug']}.json"
        path.write_text(as_text(saved))
        verdict = saved["run"]["verdict"]
        print(
            f"{path.name}: {path.stat().st_size // 1024} KB, {verdict['trades']} trades, "
            f"passed {verdict['historical_pass_rate_percent']}% of {verdict['start_dates']} start dates"
        )


if __name__ == "__main__":
    main()
