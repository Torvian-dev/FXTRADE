import math

import pytest

from fxbot.risk import position_units

BASE = dict(equity=100.0, risk_fraction=0.005, entry_price=1.1000, stop_price=1.0970,
            quote_to_account=0.79)  # fmt: skip


def test_sizes_to_risk_and_rounds_down():
    units = position_units(**BASE)
    loss_at_stop = units * 0.0030 * 0.79
    assert units == math.floor(0.5 / (0.0030 * 0.79)) == 210
    assert loss_at_stop <= 0.5
    assert (units + 1) * 0.0030 * 0.79 > 0.5


@pytest.mark.parametrize(
    "override",
    [
        {"equity": 0}, {"equity": -50}, {"risk_fraction": 0}, {"risk_fraction": -0.01},
        {"stop_price": 1.1000}, {"entry_price": 0}, {"quote_to_account": 0},
        {"equity": float("nan")}, {"stop_price": float("inf")}, {"quote_to_account": float("nan")},
    ],
)  # fmt: skip
def test_invalid_inputs_never_produce_a_position(override):
    assert position_units(**{**BASE, **override}) == 0


def test_risk_above_hard_ceiling_is_refused():
    with pytest.raises(ValueError, match="hard ceiling"):
        position_units(**{**BASE, "risk_fraction": 0.06})


def test_max_units_cap_is_applied_after_risk_sizing():
    assert position_units(**BASE, max_units=1) == 1
    assert position_units(**BASE, max_units=10_000) == 210


def test_one_unit_over_budget_returns_zero():
    # Stop so wide that a single unit would lose more than the 0.50 budget.
    assert position_units(**{**BASE, "stop_price": 0.4}) == 0


def test_short_side_sized_identically():
    long_units = position_units(**BASE)
    short_units = position_units(**{**BASE, "stop_price": 1.1030})
    assert long_units == short_units


def test_fractional_units_round_down_to_step():
    # SPX500-like: price 6000, stop 120 points away, USD->GBP 0.8, equity £10,000, 0.25% risk.
    units = position_units(equity=10_000, risk_fraction=0.0025, entry_price=6000,
                           stop_price=5880, quote_to_account=0.8, units_step=0.01,
                           min_units=0.01)  # fmt: skip
    assert units == 0.26  # 25 / (120 * 0.8) = 0.2604 -> 0.26
    assert units * 120 * 0.8 <= 25


def test_below_broker_minimum_is_skipped():
    # Same market on a £100 account: budget £0.25 buys 0.0026 units, below the 0.01 minimum.
    assert position_units(equity=100, risk_fraction=0.0025, entry_price=6000, stop_price=5880,
                          quote_to_account=0.8, units_step=0.01, min_units=0.01) == 0  # fmt: skip


def test_never_exceeds_budget_across_many_random_inputs():
    import random

    rng = random.Random(7)
    for _ in range(5000):
        step = rng.choice([1.0, 0.1, 0.01])
        equity = rng.uniform(10, 100_000)
        risk = rng.uniform(0.001, 0.01)
        entry = rng.uniform(0.5, 10_000)
        stop = entry * (1 - rng.uniform(0.001, 0.2))
        fx = rng.uniform(0.005, 2.0)
        units = position_units(equity=equity, risk_fraction=risk, entry_price=entry,
                               stop_price=stop, quote_to_account=fx, units_step=step,
                               min_units=step)  # fmt: skip
        assert units >= 0
        assert units * (entry - stop) * fx <= equity * risk + 1e-9
        assert abs(units / step - round(units / step)) < 1e-6  # whole number of steps


def test_invalid_step_rejected():
    with pytest.raises(ValueError):
        position_units(**BASE, units_step=0)
