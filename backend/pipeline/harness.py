"""Runs inside the sandbox, never on our server: loads the bars, calls the strategy, saves its signals.

It is uploaded next to strategy.py, params.json and bars_*.parquet.
"""

import json
import sys
import traceback
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


def main() -> int:
    parts = [pd.read_parquet(p) for p in sorted(HERE.glob("bars_*.parquet"))]
    bars = pd.concat(parts, ignore_index=True)
    params = json.loads((HERE / "params.json").read_text())
    try:
        from strategy import generate_signals

        signals = generate_signals(bars, params)
        if not isinstance(signals, pd.DataFrame):
            raise TypeError("generate_signals must return a DataFrame")
        columns = ["bar", "direction", "stop", "target"]
        if len(signals) == 0:
            signals = pd.DataFrame(columns=columns)
        signals[columns].to_csv(HERE / "signals.csv", index=False)
    except Exception:
        traceback.print_exc(limit=-4)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
