import numpy as np
import pandas as pd

from fxbot.strategy import Direction, TrendBreakout, TrendParams


def synthetic(n: int, freq: str, drift: float, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-06", periods=n, freq=freq, tz="UTC")
    mid = 1.1 + np.cumsum(rng.normal(drift, 0.0008, n))
    df = pd.DataFrame(index=idx)
    for side, off in (("bid", -0.00005), ("ask", 0.00005)):
        df[f"{side}_o"] = mid + off
        df[f"{side}_c"] = mid + off + rng.normal(0, 0.0002, n)
        df[f"{side}_h"] = df[[f"{side}_o", f"{side}_c"]].max(axis=1) + 0.0003
        df[f"{side}_l"] = df[[f"{side}_o", f"{side}_c"]].min(axis=1) - 0.0003
    df["volume"] = 100
    return df


PARAMS = TrendParams(ema_period=20)
H1 = synthetic(1500, "1h", 0.0001)
H4 = synthetic(400, "4h", 0.0004, seed=1)


def test_no_lookahead_prepared_rows_unchanged_by_future_data():
    strat = TrendBreakout(PARAMS)
    full = strat.prepare(H1, H4)
    cut = H1.index[900]
    partial = strat.prepare(H1.loc[:cut], H4.loc[: cut - pd.Timedelta(hours=1)])
    cols = ["entry_high", "entry_low", "exit_low", "exit_high", "atr", "h4_ema", "trend"]
    pd.testing.assert_frame_equal(partial[cols], full.loc[:cut, cols])


def test_h4_trend_only_uses_closed_h4_bars():
    prepared = TrendBreakout(PARAMS).prepare(H1, H4)
    # An H4 bar opening at T closes at T+4h: the H1 bar opening at T+2h (closing T+3h)
    # must NOT see it; the H1 bar opening at T+3h (closing T+4h) may.
    t = H4.index[100]
    h4_mid_close = (H4.loc[t, "bid_c"] + H4.loc[t, "ask_c"]) / 2
    assert prepared.loc[t + pd.Timedelta(hours=2), "h4_close"] != h4_mid_close
    assert prepared.loc[t + pd.Timedelta(hours=3), "h4_close"] == h4_mid_close


def test_signals_respect_trend_direction():
    strat = TrendBreakout(PARAMS)
    prepared = strat.prepare(H1, H4)
    for _, row in prepared.iterrows():
        sig = strat.entry_signal(row)
        if sig is Direction.LONG:
            assert row["trend"] > 0 and row["mid_c"] > row["entry_high"]
        elif sig is Direction.SHORT:
            assert row["trend"] < 0 and row["mid_c"] < row["entry_low"]


def test_warmup_rows_give_no_signal():
    strat = TrendBreakout(PARAMS)
    prepared = strat.prepare(H1, H4)
    assert strat.entry_signal(prepared.iloc[5]) is None


def test_stop_placement_and_trail_never_loosens():
    strat = TrendBreakout(PARAMS)
    row = pd.Series({"atr": 0.001, "exit_low": 1.095, "exit_high": 1.105})
    assert strat.initial_stop(Direction.LONG, 1.1, row) == 1.1 - 0.002
    assert strat.initial_stop(Direction.SHORT, 1.1, row) == 1.1 + 0.002
    assert strat.update_stop(Direction.LONG, 1.096, row) == 1.096  # channel lower: keep
    assert strat.update_stop(Direction.LONG, 1.090, row) == 1.095  # channel higher: tighten
    assert strat.update_stop(Direction.SHORT, 1.104, row) == 1.104
    assert strat.update_stop(Direction.SHORT, 1.110, row) == 1.105


def test_daily_trend_alignment_uses_bar_durations():
    params = TrendParams(ema_period=20, signal_bar_hours=4, trend_bar_hours=24)
    h4 = synthetic(600, "4h", 0.0)
    daily = synthetic(120, "24h", 0.0, seed=2)
    prepared = TrendBreakout(params).prepare(h4, daily)
    t = daily.index[50]
    d_close = (daily.loc[t, "bid_c"] + daily.loc[t, "ask_c"]) / 2
    # The H4 bar closing exactly when the daily bar closes may see it; the one before may not.
    assert prepared.loc[t + pd.Timedelta(hours=20), "h4_close"] == d_close
    assert prepared.loc[t + pd.Timedelta(hours=16), "h4_close"] != d_close


def test_preregistered_variants_are_unchanged():
    from fxbot.strategy import VARIANTS

    assert VARIANTS["v2-d55"][2].entry_period == 55
    assert VARIANTS["v2-d55"][2].exit_period == 20
    assert VARIANTS["v2-h4"][:2] == ("H4", "D")
    assert all(v[2].atr_mult == 2.0 and v[2].ema_period == 200 for v in VARIANTS.values())
