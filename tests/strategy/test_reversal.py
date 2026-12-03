import pandas as pd

from fxbot.strategy import (
    STRATEGIES,
    Direction,
    FadeBreakout,
    FadeParams,
    TrendBreakout,
    TrendParams,
    build_strategy,
)
from tests.strategy.test_trend import synthetic

SIGNAL = TrendParams(ema_period=20, entry_period=20, atr_period=20,
                     signal_bar_hours=24, trend_bar_hours=24)  # fmt: skip
DAILY = synthetic(600, "24h", 0.0004)


def test_fade_is_the_exact_opposite_of_the_breakout_signal():
    fade, breakout = FadeBreakout(FadeParams(SIGNAL)), TrendBreakout(SIGNAL)
    prepared = fade.prepare(DAILY, DAILY)
    n_signals = 0
    for _, row in prepared.iterrows():
        b, f = breakout.entry_signal(row), fade.entry_signal(row)
        assert (b is None) == (f is None)
        if b is not None:
            n_signals += 1
            assert f == Direction(-b)
    assert n_signals > 0


def test_fixed_stop_and_time_exit():
    fade = FadeBreakout(FadeParams(SIGNAL, hold_bars=10, atr_mult=2.0))
    row = pd.Series({"atr": 0.01, "exit_low": 0.5, "exit_high": 2.0})
    assert fade.initial_stop(Direction.SHORT, 1.10, row) == 1.10 + 0.02
    assert fade.update_stop(Direction.SHORT, 1.12, row) == 1.12  # never trails
    assert not fade.should_exit(Direction.SHORT, 9, row)
    assert fade.should_exit(Direction.SHORT, 10, row)


def test_preregistered_v3_variants_are_unchanged():
    for name, entry in (("v3-fade-d20", 20), ("v3-fade-d55", 55)):
        sig_tf, trend_tf, _ = STRATEGIES[name]
        s = build_strategy(name)
        assert (sig_tf, trend_tf) == ("D", "D")
        assert s.params.hold_bars == 10 and s.params.atr_mult == 2.0
        assert s.params.signal.entry_period == entry
        assert s.params.signal.atr_period == 20 and s.params.signal.ema_period == 200


def test_registry_keeps_earlier_variants():
    assert {"v1", "v2-h4", "v2-d55", "v2-d20"} <= set(STRATEGIES)
    assert build_strategy("v2-d55").params.entry_period == 55
