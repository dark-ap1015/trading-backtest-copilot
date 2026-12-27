"""Made-up 1-minute bars for development and tests.

These prices are random. Never show results from them as real.
"""

import numpy as np
import pandas as pd

from backend.engine.contracts import Contract
from backend.engine.sessions import session_schedule

_START_PRICE = {"ES": 5_000, "MES": 5_000, "NQ": 18_000, "MNQ": 18_000}
_DAYS_PER_CONTRACT = 63


def synthetic_bars(contract: Contract, start, end, seed: int = 1) -> pd.DataFrame:
    """Random bars for every open minute, with a contract roll about every quarter."""
    rng = np.random.default_rng(seed)
    price = int(contract.to_ticks(_START_PRICE[contract.symbol]))
    frames = []
    for i, (_, session) in enumerate(session_schedule(start, end).iterrows()):
        if i and i % _DAYS_PER_CONTRACT == 0:
            price = round(price * 1.01)  # a new contract trades at a different price
        ts = pd.date_range(session["open"], session["close"], freq="min", inclusive="left")
        ts = ts[(ts < session["break_start"]) | (ts >= session["break_end"])]
        rth = np.asarray((ts >= session["rth_open"]) & (ts < session["rth_close"]))
        size = price * np.where(rth, 0.00025, 0.00008)

        close = price + np.cumsum(np.rint(rng.normal(0, size)).astype("int64"))
        open_ = np.concatenate([[price], close[:-1]])
        high = np.maximum(open_, close) + rng.poisson(size / 2)
        low = np.minimum(open_, close) - rng.poisson(size / 2)
        price = int(close[-1])
        tick = float(contract.tick)
        frames.append(
            pd.DataFrame(
                {
                    "ts": ts,
                    "open": open_ * tick,
                    "high": high * tick,
                    "low": low * tick,
                    "close": close * tick,
                    "volume": rng.poisson(np.where(rth, 2_000, 150)) + 1,
                    "contract": f"SYNTHETIC-{contract.symbol}-{i // _DAYS_PER_CONTRACT + 1}",
                }
            )
        )
    return pd.concat(frames, ignore_index=True)
