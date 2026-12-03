import pandas as pd

from fxbot.strategy import (
    STRATEGIES,
    ChandelierBreakout,
    ChandelierParams,
    Direction,
    build_strategy,
)
from tests.strategy.test_trend import synthetic

PARAMS = ChandelierParams(fast_ema=10, slow_ema=20, entry_period=15, atr_period=20)
DAILY = synthetic(800, "24h", 0.0006)


def test_no_lookahead():
    s = ChandelierBreakout(PARAMS)
    full = s.prepare(DAILY, DAILY)
    cut = DAILY.index[500]
    part = s.prepare(DAILY.loc[:cut], DAILY.loc[:cut])
    cols = ["trend", "entry_high", "entry_low", "atr"]
    pd.testing.assert_frame_equal(part[cols], full.loc[:cut, cols])


def test_signals_follow_trend_and_breakout():
    s = ChandelierBreakout(PARAMS)
    prepared = s.prepare(DAILY, DAILY)
    n = 0
    for _, row in prepared.iterrows():
        sig = s.entry_signal(row)
        if sig is Direction.LONG:
            n += 1
            assert row["trend"] > 0 and row["mid_c"] > row["entry_high"]
        elif sig is Direction.SHORT:
            n += 1
            assert row["trend"] < 0 and row["mid_c"] < row["entry_low"]
    assert n > 0


def test_chandelier_trail_ratchets_and_never_loosens():
    s = ChandelierBreakout(ChandelierParams(atr_mult=3.0))
    up = pd.Series({"mid_c": 110.0, "atr": 2.0})
    down = pd.Series({"mid_c": 100.0, "atr": 2.0})
    assert s.initial_stop(Direction.LONG, 100.0, up) == 94.0
    assert s.update_stop(Direction.LONG, 94.0, up) == 104.0  # 110 - 6
    assert s.update_stop(Direction.LONG, 104.0, down) == 104.0  # price fell: keep
    assert s.update_stop(Direction.SHORT, 106.0, down) == 106.0  # 100 + 6
    assert s.update_stop(Direction.SHORT, 106.0, up) == 106.0


def test_preregistered_tf_variants_are_unchanged():
    assert STRATEGIES["tf-chandelier50"][:2] == ("D", "D")
    c = build_strategy("tf-chandelier50").params
    assert (c.fast_ema, c.slow_ema, c.entry_period, c.atr_period, c.atr_mult) == (
        50,
        100,
        50,
        100,
        3.0,
    )
    t = build_strategy("tf-turtle55").params
    assert (t.ema_period, t.entry_period, t.exit_period, t.atr_period, t.atr_mult) == (
        200,
        55,
        20,
        20,
        2.0,
    )
