from decimal import Decimal

import pytest

from backend.engine.contracts import CONTRACTS, get_contract


@pytest.mark.parametrize("contract", CONTRACTS.values(), ids=lambda c: c.symbol)
def test_tick_value_matches_point_value(contract):
    assert contract.tick * contract.point_value * 100 == contract.tick_value_cents


@pytest.mark.parametrize(("micro", "mini"), [("MES", "ES"), ("MNQ", "NQ")])
def test_ten_micros_equal_one_mini(micro, mini):
    assert CONTRACTS[micro].tick_value_cents * 10 == CONTRACTS[mini].tick_value_cents


def test_ten_points_on_two_nq_is_400_dollars():
    nq = get_contract("nq")
    entry, exit_ = nq.to_ticks([18_000.25, 18_010.25])
    assert nq.ticks_to_cents(exit_ - entry, contracts=2) == 400_00
    assert nq.to_price(entry) == Decimal("18000.25")


@pytest.mark.parametrize("price", [5_000.10, float("nan")])
def test_prices_off_the_tick_are_rejected(price):
    with pytest.raises(ValueError, match="multiples of 0.25"):
        get_contract("ES").to_ticks([price])


def test_unknown_symbol_lists_the_choices():
    with pytest.raises(ValueError, match="ES, MES, NQ, MNQ"):
        get_contract("CL")
