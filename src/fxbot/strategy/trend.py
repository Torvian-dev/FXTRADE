"""Trend-filtered Donchian breakout with ATR stop and channel trail.

v1 = H1 signal bars with an H4 trend filter (the defaults). v2 variants use slower bars
(see docs/results/2026-11-23-v2-preregistration.md).

- Trend: trend-bar mid close vs its EMA(ema_period). Only long above, only short below.
- Entry: signal-bar mid close breaks the prior ``entry_period``-bar high (long) / low (short).
- Stop: ``atr_mult`` x ATR(atr_period) from the fill price.
- Trail: stop ratchets to the ``exit_period``-bar low (long) / high (short); never loosens.

Parameters are fixed up front and are NOT optimised on the backtest data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from fxbot.strategy.base import Direction


@dataclass(frozen=True)
class TrendParams:
    ema_period: int = 200
    entry_period: int = 20
    exit_period: int = 10
    atr_period: int = 14
    atr_mult: float = 2.0
    #: Duration of the signal bars and trend bars, used to align them by close time.
    signal_bar_hours: int = 1
    trend_bar_hours: int = 4


def mid(df: pd.DataFrame, field: str) -> pd.Series:
    return (df[f"bid_{field}"] + df[f"ask_{field}"]) / 2


def wilder_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(
        axis=1
    )
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


class TrendBreakout:
    def __init__(self, params: TrendParams | None = None, name: str = "trend_breakout_v1") -> None:
        self.params = params or TrendParams()
        self.name = name

    def prepare(self, h1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = h1.copy()
        high, low, close = mid(h1, "h"), mid(h1, "l"), mid(h1, "c")
        out["mid_c"] = close

        # Channels over the PRIOR n bars (shift 1), so the current bar can break them.
        out["entry_high"] = high.shift(1).rolling(p.entry_period).max()
        out["entry_low"] = low.shift(1).rolling(p.entry_period).min()
        # Trailing exit channels include the current bar: they're applied at its close.
        out["exit_low"] = low.rolling(p.exit_period).min()
        out["exit_high"] = high.rolling(p.exit_period).max()
        out["atr"] = wilder_atr(high, low, close, p.atr_period)

        # Trend aligned by CLOSE time so a signal bar only sees trend bars already closed.
        h4_close = mid(h4, "c")
        trend = pd.DataFrame(
            {
                "h4_close": h4_close.values,
                "h4_ema": h4_close.ewm(span=p.ema_period, adjust=False, min_periods=p.ema_period)
                .mean()
                .values,
            },
            index=h4.index + pd.Timedelta(hours=p.trend_bar_hours),
        )
        h1_close_times = pd.DataFrame(index=h1.index + pd.Timedelta(hours=p.signal_bar_hours))
        aligned = pd.merge_asof(
            h1_close_times, trend, left_index=True, right_index=True, direction="backward"
        )
        out["h4_close"] = aligned["h4_close"].values
        out["h4_ema"] = aligned["h4_ema"].values
        out["trend"] = np.sign(out["h4_close"] - out["h4_ema"])
        return out

    def entry_signal(self, row: pd.Series) -> Direction | None:
        if row[["entry_high", "entry_low", "atr", "h4_ema"]].isna().any():
            return None
        if row["trend"] > 0 and row["mid_c"] > row["entry_high"]:
            return Direction.LONG
        if row["trend"] < 0 and row["mid_c"] < row["entry_low"]:
            return Direction.SHORT
        return None

    def initial_stop(self, direction: Direction, fill_price: float, row: pd.Series) -> float:
        return fill_price - direction * self.params.atr_mult * float(row["atr"])

    def update_stop(self, direction: Direction, stop: float, row: pd.Series) -> float:
        if direction is Direction.LONG:
            level = row["exit_low"]
            return stop if pd.isna(level) else max(stop, float(level))
        level = row["exit_high"]
        return stop if pd.isna(level) else min(stop, float(level))


#: Pre-registered variants (docs/results/2026-11-23-v2-preregistration.md). Do not edit.
VARIANTS: dict[str, tuple[str, str, TrendParams]] = {
    "v1": ("H1", "H4", TrendParams()),
    "v2-h4": (
        "H4", "D",
        TrendParams(entry_period=20, exit_period=10, atr_period=14,
                    signal_bar_hours=4, trend_bar_hours=24),
    ),
    "v2-d55": (
        "D", "D",
        TrendParams(entry_period=55, exit_period=20, atr_period=20,
                    signal_bar_hours=24, trend_bar_hours=24),
    ),
    "v2-d20": (
        "D", "D",
        TrendParams(entry_period=20, exit_period=10, atr_period=20,
                    signal_bar_hours=24, trend_bar_hours=24),
    ),
}  # fmt: skip
