"""Strategy v3: fade trend-filtered daily breakouts, with a fixed stop and a time exit.

Hypothesis (from docs/results/2026-11-23-v2-results.md): on the four majors over 2016-2026,
price on average moved AGAINST trend-filtered daily Donchian breakouts over the following
5-20 days. That was observed in the same data, so v3 is only judged on held-out data:
see docs/results/2026-11-23-v3-preregistration.md.

- Signal: exactly the v2 breakout signal (trend filter + Donchian breakout), but entered in
  the OPPOSITE direction at the next bar's open.
- Stop: ``atr_mult`` x ATR from the fill, fixed (no trailing).
- Exit: at the next open after ``hold_bars`` closes, unless stopped out first.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from fxbot.strategy.base import Direction
from fxbot.strategy.trend import TrendBreakout, TrendParams


@dataclass(frozen=True)
class FadeParams:
    signal: TrendParams
    hold_bars: int = 10
    atr_mult: float = 2.0


class FadeBreakout:
    def __init__(self, params: FadeParams, name: str = "fade_breakout") -> None:
        self.params = params
        self.name = name
        self._breakout = TrendBreakout(params.signal)

    def prepare(self, h1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
        return self._breakout.prepare(h1, h4)

    def entry_signal(self, row: pd.Series) -> Direction | None:
        breakout = self._breakout.entry_signal(row)
        return None if breakout is None else Direction(-breakout)

    def initial_stop(self, direction: Direction, fill_price: float, row: pd.Series) -> float:
        return fill_price - direction * self.params.atr_mult * float(row["atr"])

    def update_stop(self, direction: Direction, stop: float, row: pd.Series) -> float:
        return stop  # fixed stop

    def should_exit(self, direction: Direction, bars_held: int, row: pd.Series) -> bool:
        return bars_held >= self.params.hold_bars
