"""Contract sizes for the futures we support.

Prices become whole ticks and money becomes whole cents, so results never drift from
decimal rounding. Check these against CME's contract specs before launch.
"""

from dataclasses import dataclass
from decimal import Decimal

import numpy as np


@dataclass(frozen=True)
class Contract:
    symbol: str
    name: str
    tick: Decimal
    tick_value_cents: int
    point_value: int  # dollars
    is_micro: bool

    def to_ticks(self, prices) -> np.ndarray:
        """Turn prices into whole ticks. Raises if any price is not on a valid tick."""
        exact = np.asarray(prices, dtype="float64") / float(self.tick)
        ticks = np.rint(exact)
        if not np.all(np.isfinite(exact)) or np.any(np.abs(exact - ticks) > 1e-6):
            raise ValueError(f"{self.symbol} prices must be multiples of {self.tick}")
        return ticks.astype("int64")

    def to_price(self, ticks: int) -> Decimal:
        return self.tick * int(ticks)

    def ticks_to_cents(self, ticks: int, contracts: int = 1) -> int:
        return int(ticks) * self.tick_value_cents * contracts


_QUARTER = Decimal("0.25")

CONTRACTS = {
    c.symbol: c
    for c in (
        Contract("ES", "E-mini S&P 500", _QUARTER, 1250, 50, is_micro=False),
        Contract("MES", "Micro E-mini S&P 500", _QUARTER, 125, 5, is_micro=True),
        Contract("NQ", "E-mini Nasdaq-100", _QUARTER, 500, 20, is_micro=False),
        Contract("MNQ", "Micro E-mini Nasdaq-100", _QUARTER, 50, 2, is_micro=True),
    )
}


def get_contract(symbol: str) -> Contract:
    try:
        return CONTRACTS[symbol.upper()]
    except KeyError:
        raise ValueError(f"{symbol} is not supported. Choose from: {', '.join(CONTRACTS)}") from None
