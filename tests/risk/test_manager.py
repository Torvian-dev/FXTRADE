"""Adversarial tests: each limit, and attempts to get round it."""

import math

import pytest

from fxbot.risk import (
    AccountState,
    EntryIntent,
    RiskLimits,
    TradingStatus,
    check_entry,
    trading_status,
)

LIMITS = RiskLimits(risk_per_trade=0.005, max_total_open_risk=0.05, max_units_per_trade=1_000_000)
STATE = AccountState(nav=100.0, day_start_nav=100.0, peak_nav=100.0, open_positions=0,
                     open_risk=0.0)  # fmt: skip
INTENT = EntryIntent(instrument="AUD_USD", direction=1, entry_price=0.6600, stop_price=0.6420,
                     spread=0.00012, quote_to_account=0.79, price_age_seconds=2,
                     tradeable=True)  # fmt: skip


def with_(obj, **kw):
    from dataclasses import replace

    return replace(obj, **kw)


def test_happy_path_sizes_to_half_percent_and_rounds_down():
    d = check_entry(INTENT, STATE, LIMITS)
    assert d.approved
    assert d.units == math.floor(0.5 / (0.018 * 0.79)) == 35
    assert d.risk_amount <= 0.5


def test_units_cap_is_hard():
    d = check_entry(INTENT, STATE, RiskLimits(max_units_per_trade=1))
    assert d.approved and d.units == 1


@pytest.mark.parametrize(
    "intent_change, reason",
    [
        ({"stop_price": 0.6600}, "stop-loss is missing"),
        ({"stop_price": 0.6700}, "wrong side"),  # long with stop above entry
        ({"direction": -1}, "wrong side"),  # short with stop below entry
        ({"tradeable": False}, "not tradeable"),
        ({"price_age_seconds": 3600}, "stale"),
        ({"spread": 0.0030}, "spread"),
        ({"entry_price": float("nan")}, "invalid prices"),
        ({"quote_to_account": float("inf")}, "invalid prices"),
        ({"direction": 0}, "direction"),
    ],
)
def test_bad_orders_rejected(intent_change, reason):
    d = check_entry(with_(INTENT, **intent_change), STATE, LIMITS)
    assert not d.approved and d.units == 0
    assert any(reason in r for r in d.reasons), d.reasons


def test_max_open_positions():
    d = check_entry(INTENT, with_(STATE, open_positions=16), LIMITS)
    assert not d.approved and any("open positions" in r for r in d.reasons)


def test_total_open_risk_cap_counts_the_new_trade():
    # 4.8% already at risk; a new 0.5% trade would take it to 5.3% > 5%.
    d = check_entry(INTENT, with_(STATE, open_risk=4.8), LIMITS)
    assert not d.approved and any("total open risk" in r for r in d.reasons)


def test_daily_loss_blocks_entries_but_does_not_close():
    s = with_(STATE, nav=95.9, day_start_nav=100.0, peak_nav=100.0)
    assert trading_status(s, LIMITS)[0] is TradingStatus.NO_NEW_ENTRIES
    assert not check_entry(INTENT, s, LIMITS).approved


def test_drawdown_from_peak_halts_and_closes():
    s = with_(STATE, nav=102.0, day_start_nav=102.0, peak_nav=120.0)  # 15% below the peak
    assert trading_status(s, LIMITS)[0] is TradingStatus.HALT_CLOSE_ALL
    assert not check_entry(INTENT, s, LIMITS).approved


def test_kill_switch_beats_everything():
    s = with_(STATE, kill_switch=True)
    assert trading_status(s, LIMITS) == (TradingStatus.HALT_CLOSE_ALL, "kill switch is on")


@pytest.mark.parametrize("nav", [0.0, -5.0, float("nan")])
def test_broken_account_state_halts(nav):
    assert trading_status(with_(STATE, nav=nav), LIMITS)[0] is TradingStatus.HALT_CLOSE_ALL


def test_tiny_account_below_minimum_size_is_rejected_not_rounded_up():
    s = with_(STATE, nav=1.0, day_start_nav=1.0, peak_nav=1.0)  # £0.005 budget < 1 unit's risk
    d = check_entry(INTENT, s, LIMITS)
    assert not d.approved and any("minimum trade size" in r for r in d.reasons)


@pytest.mark.parametrize(
    "kwargs",
    [{"risk_per_trade": 0.05}, {"risk_per_trade": 0}, {"max_drawdown": 0.9},
     {"max_daily_loss": 0.2, "max_drawdown": 0.1}, {"max_units_per_trade": 0}],
)  # fmt: skip
def test_unsafe_limits_cannot_be_configured(kwargs):
    with pytest.raises(ValueError):
        RiskLimits(**kwargs)


def test_only_the_units_cap_comes_from_the_environment():
    env = {"MAX_UNITS_PER_TRADE": "50", "RISK_PER_TRADE": "0.05", "MAX_DRAWDOWN": "0.9"}
    limits = RiskLimits.from_env(env)
    assert limits.max_units_per_trade == 50
    assert limits.risk_per_trade == 0.01 and limits.max_drawdown == 0.15
    assert RiskLimits.from_env({}).max_units_per_trade == 10_000


def test_owner_chosen_defaults():
    d = RiskLimits()
    assert (d.risk_per_trade, d.max_total_open_risk, d.max_open_positions) == (0.01, 0.06, 6)
    assert (d.max_daily_loss, d.max_drawdown, d.max_notional_multiple) == (0.04, 0.15, 5.0)


def test_one_percent_risk_on_100_pounds():
    d = check_entry(INTENT, STATE, RiskLimits())
    assert d.approved and d.units == math.floor(1.0 / (0.018 * 0.79)) == 70
    assert d.risk_amount <= 1.0


def test_position_value_cap_shrinks_low_volatility_positions():
    # A very tight stop would size a huge position; its value is capped at 5x NAV instead.
    tight = with_(INTENT, stop_price=0.6595, spread=0.00001)
    d = check_entry(tight, STATE, RiskLimits())
    assert d.approved
    assert d.units * 0.66 * 0.79 <= 5 * 100 + 1e-9
    assert d.risk_amount < 1.0  # smaller than the 1% budget because the value cap binds


@pytest.mark.parametrize("kwargs", [{"max_total_open_risk": 0.5}, {"max_notional_multiple": 50}])
def test_exposure_caps_cannot_be_set_dangerously_high(kwargs):
    with pytest.raises(ValueError):
        RiskLimits(**kwargs)


def test_sixth_position_fits_at_1pct_but_a_seventh_does_not():
    d = RiskLimits()
    # 5 positions open with 4.9% at risk: a 6th 1% position takes it to ~6%, the cap.
    s5 = with_(STATE, open_positions=5, open_risk=4.9)
    assert check_entry(INTENT, s5, d).approved
    s6 = with_(STATE, open_positions=6, open_risk=4.9)
    d6 = check_entry(INTENT, s6, d)
    assert not d6.approved and any("open positions" in r for r in d6.reasons)


def test_total_open_risk_cap_binds_at_6pct():
    d = check_entry(INTENT, with_(STATE, open_positions=2, open_risk=5.5), RiskLimits())
    assert not d.approved and any("total open risk" in r for r in d.reasons)


def test_daily_loss_of_4pct_stops_new_entries_but_3pct_does_not():
    d = RiskLimits()
    assert trading_status(with_(STATE, nav=96.0, peak_nav=100.0), d)[0] == (
        TradingStatus.NO_NEW_ENTRIES
    )
    assert trading_status(with_(STATE, nav=97.0, peak_nav=100.0), d)[0] == TradingStatus.OK


def test_one_percent_risk_cannot_be_raised_from_the_environment():
    limits = RiskLimits.from_env({"RISK_PER_TRADE": "0.02", "MAX_OPEN_POSITIONS": "16"})
    assert (limits.risk_per_trade, limits.max_open_positions) == (0.01, 6)


def test_total_open_risk_cannot_be_set_above_35pct():
    with pytest.raises(ValueError):
        RiskLimits(max_total_open_risk=0.36)


def test_drawdown_halt_now_at_15pct_not_10():
    d = RiskLimits()
    assert (
        trading_status(with_(STATE, nav=88.0, day_start_nav=88.0, peak_nav=100.0), d)[0]
        is TradingStatus.OK
    )  # 12% down: no longer halts
    assert (
        trading_status(with_(STATE, nav=85.0, day_start_nav=85.0, peak_nav=100.0), d)[0]
        is TradingStatus.HALT_CLOSE_ALL
    )  # 15% down: halts
