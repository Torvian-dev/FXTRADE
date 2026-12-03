import numpy as np
import pandas as pd
import pytest

from fxbot.backtest import BacktestConfig, Backtester
from fxbot.instruments import usd_pair
from fxbot.rates import FXFinancing
from fxbot.strategy.xsection import (
    CrossSectionalFX,
    XSParams,
    build_targets,
    rebalance_dates,
    trading_date,
)

CCYS = ["AUD", "EUR", "JPY", "CHF", "MXN", "TRY", "ZAR", "SEK", "NOK", "CAD"]
IDX = pd.bdate_range("2019-01-01", "2021-12-31", tz="UTC") - pd.Timedelta(hours=2)  # 22:00 opens


def make_bars(seed=0):
    rng = np.random.default_rng(seed)
    bars = {}
    for i, c in enumerate(CCYS):
        drift = (i - 5) * 0.0002  # later currencies trend up vs USD
        value = np.exp(np.cumsum(rng.normal(drift, 0.004, len(IDX))))
        pair = usd_pair(c)
        px = value if pair.startswith(f"{c}_") else 1 / value
        df = pd.DataFrame(index=IDX)
        for side, off in (("bid", -1e-5), ("ask", 1e-5)):
            for f in "ohlc":
                df[f"{side}_{f}"] = px * (1 + off)
            df[f"{side}_h"] *= 1.002
            df[f"{side}_l"] *= 0.998
        df["volume"] = 1
        bars[pair] = df
    return bars


BARS = make_bars()
DAYS = pd.date_range("2018-01-01", "2022-12-31", freq="D", tz="UTC")
# Carry: rate rises with list position, USD at 2% sits in the middle.
RATES = pd.DataFrame({c: 0.005 * i for i, c in enumerate(CCYS)} | {"USD": 0.02}, index=DAYS)


def test_trading_date_and_month_end_rebalance():
    open_ = pd.DatetimeIndex([pd.Timestamp("2021-01-31 22:00", tz="UTC")])
    assert trading_date(open_)[0] == pd.Timestamp("2021-02-01", tz="UTC")
    rebal = rebalance_dates(IDX)
    assert len(rebal) == 36
    # Each rebalance bar is the last bar of its month: the next bar is in a new month.
    td = trading_date(IDX)
    for t in rebal[:-1]:
        k = IDX.get_loc(t)
        assert td[k].month != td[k + 1].month


def test_carry_longs_highest_and_shorts_lowest_with_correct_pair_direction():
    t = build_targets(BARS, XSParams("carry", n_long=3, n_short=3), RATES)
    row = t.iloc[10]
    longs = {"CAD", "NOK", "SEK"}  # highest rates
    shorts = {"AUD", "EUR", "JPY"}  # lowest
    for c in CCYS:
        pair, sign = usd_pair(c), (1 if usd_pair(c).startswith(f"{c}_") else -1)
        expected = sign if c in longs else -sign if c in shorts else 0
        assert row[pair] == expected, c
    assert row["AUD_USD"] == -1  # short AUD = short AUD_USD
    assert row["USD_CAD"] == -1  # long CAD = short USD_CAD


def test_targets_have_no_lookahead():
    params = XSParams("combo", n_long=3, n_short=3)
    full = build_targets(BARS, params, RATES)
    cut = full.index[20]
    part = build_targets({k: v.loc[:cut] for k, v in BARS.items()}, params, RATES)
    pd.testing.assert_frame_equal(part.loc[: full.index[19]], full.loc[: full.index[19]])


def test_strategy_holds_unchanged_targets_and_switches_at_rebalance():
    pair = "AUD_USD"
    df = BARS[pair].iloc[:120]
    rebal = rebalance_dates(df.index)
    targets = pd.DataFrame({pair: [1, 1, -1, 0, 1]}, index=rebal[:5])
    params = XSParams("carry")
    strat = CrossSectionalFX(targets, params, name="t")
    days = pd.date_range("2018-12-01", "2019-12-31", freq="D", tz="UTC")
    fin = FXFinancing(pd.DataFrame({"AUD": 0.0, "USD": 0.0}, index=days), {})
    cfg = BacktestConfig(
        account_ccy="USD", initial_equity=10_000, risk_fraction=0.005, slippage_pips=0
    )
    # Huge ATR multiple so stops never interfere with the rebalance logic.
    strat.params = XSParams("carry", atr_mult=1000.0)
    r = Backtester(strat, cfg, financing_model=fin).run({pair: df}, {pair: df})
    tr = r.trades
    assert list(tr.direction) == ["LONG", "SHORT", "LONG"]
    # The first long spans two months (target unchanged at the 2nd rebalance).
    assert tr.iloc[0].exit_time > rebal[1]
    assert tr.iloc[1].entry_time > rebal[2] and tr.iloc[1].exit_time > rebal[3]


def test_engine_uses_financing_model_credit():
    pair = "AUD_USD"
    df = BARS[pair].iloc[:60]
    rebal = rebalance_dates(df.index)
    targets = pd.DataFrame({pair: [1, 1, 1]}, index=rebal[:3])
    strat = CrossSectionalFX(targets, XSParams("carry", atr_mult=1000.0), name="t")
    days = pd.date_range("2018-12-01", "2019-12-31", freq="D", tz="UTC")
    fin = FXFinancing(pd.DataFrame({"AUD": 0.10, "USD": 0.0}, index=days), {"AUD_USD": 0.0})
    cfg = BacktestConfig(
        account_ccy="USD", initial_equity=10_000, risk_fraction=0.005, slippage_pips=0
    )
    r = Backtester(strat, cfg, financing_model=fin).run({pair: df}, {pair: df})
    assert (r.trades.financing < 0).all()  # long the higher-yielder earns financing


def test_needs_instrument_name():
    strat = CrossSectionalFX(pd.DataFrame(), XSParams("carry"), name="t")
    with pytest.raises(ValueError):
        strat.prepare(BARS["AUD_USD"], BARS["AUD_USD"])
