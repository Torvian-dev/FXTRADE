"""Every strategy variant that can be backtested, by name.

Entries are pre-registered (see docs/results/*-preregistration.md). Do not edit an existing
entry: add a new one.
"""

from __future__ import annotations

from collections.abc import Callable

from fxbot.strategy.base import Strategy
from fxbot.strategy.chandelier import ChandelierBreakout, ChandelierParams
from fxbot.strategy.reversal import FadeBreakout, FadeParams
from fxbot.strategy.trend import VARIANTS, TrendBreakout, TrendParams


def _daily_signal(entry_period: int) -> TrendParams:
    """The v2 daily breakout signal definition (trend filter + Donchian breakout)."""
    return TrendParams(
        entry_period=entry_period,
        exit_period=10,  # unused by the fade strategy
        atr_period=20,
        signal_bar_hours=24,
        trend_bar_hours=24,
    )


#: name -> (signal timeframe, trend timeframe, factory)
STRATEGIES: dict[str, tuple[str, str, Callable[[], Strategy]]] = {
    **{
        name: (sig, trend, lambda p=params, n=name: TrendBreakout(p, name=f"trend_breakout_{n}"))
        for name, (sig, trend, params) in VARIANTS.items()
    },
    # v3: docs/results/2026-11-23-v3-preregistration.md
    "v3-fade-d20": (
        "D", "D",
        lambda: FadeBreakout(FadeParams(_daily_signal(20), hold_bars=10, atr_mult=2.0),
                             name="fade_breakout_v3-d20"),
    ),
    "v3-fade-d55": (
        "D", "D",
        lambda: FadeBreakout(FadeParams(_daily_signal(55), hold_bars=10, atr_mult=2.0),
                             name="fade_breakout_v3-d55"),
    ),
    # Diversified trend-following: docs/results/2026-11-23-tf-preregistration.md
    "tf-turtle55": (
        "D", "D",
        lambda: TrendBreakout(
            TrendParams(entry_period=55, exit_period=20, atr_period=20,
                        signal_bar_hours=24, trend_bar_hours=24),
            name="tf_turtle55",
        ),
    ),
    "tf-chandelier50": (
        "D", "D",
        lambda: ChandelierBreakout(
            ChandelierParams(fast_ema=50, slow_ema=100, entry_period=50, atr_period=100,
                             atr_mult=3.0),
            name="tf_chandelier50",
        ),
    ),
}  # fmt: skip


def build_strategy(name: str) -> Strategy:
    return STRATEGIES[name][2]()
