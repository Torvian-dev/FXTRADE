"""Moving-average-filtered breakout with an ATR chandelier trailing stop.

A standard managed-futures-style trend system (in the style of the core system in
Andreas Clenow's "Following the Trend"), used here without any tuning:

- Trend: EMA(fast) above EMA(slow) → long only; below → short only.
- Entry: close above the highest close of the prior ``entry_period`` bars (long), or below
  the lowest (short). Entered at the next open.
- Stop: ``atr_mult`` x ATR(atr_period) from the fill.
- Trail: the stop ratchets to close − ``atr_mult`` x ATR (long) / close + ... (short), and
  never loosens.

Only the signal bars are used; the second (trend) frame passed to ``prepare`` is ignored.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from fxbot.strategy.base import Direction
from fxbot.strategy.trend import mid, wilder_atr


@dataclass(frozen=True)
class ChandelierParams:
    fast_ema: int = 50
    slow_ema: int = 100
    entry_period: int = 50
    atr_period: int = 100
    atr_mult: float = 3.0


class ChandelierBreakout:
    def __init__(self, params: ChandelierParams | None = None, name: str = "chandelier") -> None:
        self.params = params or ChandelierParams()
        self.name = name

    def prepare(self, h1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = h1.copy()
        high, low, close = mid(h1, "h"), mid(h1, "l"), mid(h1, "c")
        out["mid_c"] = close
        fast = close.ewm(span=p.fast_ema, adjust=False, min_periods=p.fast_ema).mean()
        slow = close.ewm(span=p.slow_ema, adjust=False, min_periods=p.slow_ema).mean()
        out["trend"] = np.sign(fast - slow)
        out.loc[slow.isna(), "trend"] = np.nan
        out["entry_high"] = close.shift(1).rolling(p.entry_period).max()
        out["entry_low"] = close.shift(1).rolling(p.entry_period).min()
        out["atr"] = wilder_atr(high, low, close, p.atr_period)
        return out

    def entry_signal(self, row: pd.Series) -> Direction | None:
        if row[["trend", "entry_high", "entry_low", "atr"]].isna().any():
            return None
        if row["trend"] > 0 and row["mid_c"] > row["entry_high"]:
            return Direction.LONG
        if row["trend"] < 0 and row["mid_c"] < row["entry_low"]:
            return Direction.SHORT
        return None

    def initial_stop(self, direction: Direction, fill_price: float, row: pd.Series) -> float:
        return fill_price - direction * self.params.atr_mult * float(row["atr"])

    def update_stop(self, direction: Direction, stop: float, row: pd.Series) -> float:
        if pd.isna(row["atr"]):
            return stop
        level = float(row["mid_c"]) - direction * self.params.atr_mult * float(row["atr"])
        return max(stop, level) if direction is Direction.LONG else min(stop, level)
