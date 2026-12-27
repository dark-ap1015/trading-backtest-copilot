"""Stand-ins for Claude and E2B, so tests need no keys, cost nothing and give the same answer every time."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from backend.pipeline import llm
from backend.pipeline.sandbox import HARNESS, CodeError, read_signals


class LocalBox:
    """Runs the real sandbox harness on this computer. Only for code written in these tests."""

    def __init__(self, code, params):
        self.files = {"harness.py": HARNESS, "strategy.py": code, "params.json": json.dumps(params)}
        self.parts = 0

    def __enter__(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        for name, text in self.files.items():
            (self.folder / name).write_text(text)
        return self

    def __exit__(self, *exc):
        self.temp.cleanup()

    def add_bars(self, bars):
        bars.to_parquet(self.folder / f"bars_{self.parts:03}.parquet", index=False)
        self.parts += 1

    def run(self):
        (self.folder / "signals.csv").unlink(missing_ok=True)
        env = {"PATH": os.environ["PATH"]}
        done = subprocess.run([sys.executable, "harness.py"], cwd=self.folder, env=env, capture_output=True, text=True)
        if done.returncode:
            raise CodeError(done.stderr)
        return read_signals((self.folder / "signals.csv").read_bytes())


class FakeClaude:
    """Gives scripted replies in order and remembers what it was asked."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        stop, text = reply if isinstance(reply, tuple) else ("end_turn", reply)
        if not isinstance(text, str):
            text = json.dumps(text)
        usage = SimpleNamespace(
            input_tokens=100, output_tokens=50, cache_read_input_tokens=None, cache_creation_input_tokens=0
        )
        content = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)]
        return SimpleNamespace(stop_reason=stop, content=content, usage=usage)

    def install(self, monkeypatch):
        monkeypatch.setattr(llm, "_client", lambda: self)
        return self


SPEC = {
    "name": "Opening range breakout", "symbol": "ES", "bar_minutes": 5, "direction": "both",
    "window_start_et": "09:45", "window_end_et": "15:30", "entry_rules": ["First 5-minute close outside the first 15 minutes"],
    "stop": "Other side of the range", "target": "2 times the risk", "breakeven_after_points": None, "breakeven_after_r": None,
    "trail_points": None, "trail_after_points": None, "contracts": 2, "risk_dollars": None, "max_trades_per_day": 1,
    "flat_by_et": "15:55", "assumptions": [{"field": "flat_by_et", "text": "Close by 15:55."}],
}  # fmt: skip

READY = {"status": "ready", "message": "Check these rules.", "spec": SPEC, "questions": [], "unsupported": []}

REVIEW = {
    "verdict": "The prices are random sample data, so this result means nothing about real trading.",
    "cause": "Most accounts reached the drawdown floor.",
    "next_test": "Try half the size.",
}

GOOD_CODE = '''
import numpy as np
import pandas as pd

def generate_signals(bars, params):
    b = bars[bars["rth"]].copy()
    clock = b["time"].dt.hour * 60 + b["time"].dt.minute
    first = b[clock < 585].groupby("trading_day").agg(top=("high", "max"), bottom=("low", "min"))
    b = b.join(first, on="trading_day")
    up, down = b["close"] > b["top"], b["close"] < b["bottom"]
    s = b[(clock >= 585) & (up | down)].groupby("trading_day").head(1)
    long = s["close"] > s["top"]
    stop = s["bottom"].where(long, s["top"])
    return pd.DataFrame({
        "bar": s.index, "direction": np.where(long, "long", "short"),
        "stop": stop, "target": s["close"] + 2 * (s["close"] - stop),
    })
'''


def fenced(code):
    return f"```python\n{code}\n```"
