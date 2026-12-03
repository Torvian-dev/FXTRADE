"""Cross-sectional FX: rank every currency against USD each month, trade the extremes.

``build_targets`` turns prices (and rates) into a monthly table of target positions per USD
pair (+1 long pair, -1 short pair, 0 flat). ``CrossSectionalFX`` then trades those targets:

- Entry: at the next open after a month-end rebalance (or the bar after, if the old position
  had to be closed first), when the pair's target is non-zero.
- Exit: at the next open after a rebalance whose target differs from the open position, or at
  the stop. Unchanged targets keep the position open (no needless trading).
- Stop: ``atr_mult`` x ATR(atr_period) from the fill, fixed. Every order carries a stop.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from fxbot.instruments import usd_pair
from fxbot.strategy.base import Direction
from fxbot.strategy.trend import mid, wilder_atr


@dataclass(frozen=True)
class XSParams:
    signal: str  # "carry", "momentum" or "combo"
    n_long: int = 4
    n_short: int = 4
    momentum_bars: int = 63
    atr_period: int = 20
    atr_mult: float = 3.0


def trading_date(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """OANDA daily bars open ~21:00-22:00 UTC the evening before the day they cover."""
    return (index + pd.Timedelta(hours=12)).normalize()


def rebalance_dates(timeline: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The last bar of each calendar month (by trading date)."""
    td = trading_date(timeline)
    s = pd.Series(timeline, index=timeline)
    month = td.tz_localize(None).to_period("M")
    return pd.DatetimeIndex(s.groupby(month).max().to_numpy())


def usd_value(pair_mid: pd.Series, ccy: str) -> pd.Series:
    """Value of 1 unit of ``ccy`` in USD from its USD pair's mid price."""
    return pair_mid if usd_pair(ccy).startswith(f"{ccy}_") else 1.0 / pair_mid


def build_targets(
    bars: dict[str, pd.DataFrame],
    params: XSParams,
    rates_daily: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Target positions per USD pair at each month-end. Uses only data known at that close."""
    ccys = sorted(p.replace("USD", "").strip("_") for p in bars)
    timeline = pd.DatetimeIndex(sorted(set().union(*(df.index for df in bars.values()))))
    rebal = rebalance_dates(timeline)

    value = pd.DataFrame({c: usd_value(mid(bars[usd_pair(c)], "c"), c) for c in ccys}).reindex(
        timeline
    )
    # A currency is eligible only if its pair actually traded within the last 5 bars.
    fresh = value.notna().rolling(5, min_periods=1).max().astype(bool)
    value = value.ffill()
    momentum = np.log(value / value.shift(params.momentum_bars))

    scores = {}
    if params.signal in ("carry", "combo"):
        if rates_daily is None:
            raise ValueError("carry signals need rates")
        # Rate known at the rebalance close (rates_daily already lags a month).
        r = rates_daily.reindex(trading_date(timeline), method="ffill")
        r.index = timeline
        scores["carry"] = r[ccys].sub(r["USD"], axis=0)
    if params.signal in ("momentum", "combo"):
        scores["momentum"] = momentum

    targets = pd.DataFrame(0, index=rebal, columns=[usd_pair(c) for c in ccys], dtype=int)
    for t in rebal:
        ok = fresh.loc[t] & momentum.loc[t].notna()
        if "carry" in scores:
            ok &= scores["carry"].loc[t].notna()
        elig = [c for c in ccys if ok[c]]
        if len(elig) < params.n_long + params.n_short:
            continue
        if params.signal == "combo":
            score = sum(scores[k].loc[t, elig].rank(pct=True) for k in ("carry", "momentum"))
        else:
            score = scores[params.signal].loc[t, elig]
        order = score.sort_values(kind="mergesort")  # deterministic tie-break by name
        shorts, longs = list(order.index[: params.n_short]), list(order.index[-params.n_long :])
        for c in longs:  # long the currency
            targets.loc[t, usd_pair(c)] = 1 if usd_pair(c).startswith(f"{c}_") else -1
        for c in shorts:  # short the currency
            targets.loc[t, usd_pair(c)] = -1 if usd_pair(c).startswith(f"{c}_") else 1
    return targets


class CrossSectionalFX:
    def __init__(self, targets: pd.DataFrame, params: XSParams, name: str) -> None:
        self.targets = targets
        self.params = params
        self.name = name

    def prepare(self, h1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
        inst = h1.attrs.get("instrument")
        if inst is None:
            raise ValueError("CrossSectionalFX needs the instrument name in df.attrs")
        out = h1.copy()
        tgt = self.targets[inst] if inst in self.targets else pd.Series(dtype=int)
        # Target in force from each rebalance close until the next one.
        period = pd.Series(np.searchsorted(tgt.index, out.index, side="right") - 1, out.index)
        out["target"] = [int(tgt.iloc[p]) if p >= 0 else 0 for p in period]
        # Bars 0 and 1 of each period form the "rebalance window" for exits and entries.
        out["window"] = period.groupby(period).cumcount() < 2
        out.loc[period < 0, "window"] = False
        out["atr"] = wilder_atr(mid(h1, "h"), mid(h1, "l"), mid(h1, "c"), self.params.atr_period)
        return out

    def entry_signal(self, row: pd.Series) -> Direction | None:
        if row["window"] and row["target"] != 0 and not pd.isna(row["atr"]):
            return Direction(int(row["target"]))
        return None

    def initial_stop(self, direction: Direction, fill_price: float, row: pd.Series) -> float:
        return fill_price - direction * self.params.atr_mult * float(row["atr"])

    def update_stop(self, direction: Direction, stop: float, row: pd.Series) -> float:
        return stop

    def should_exit(self, direction: Direction, bars_held: int, row: pd.Series) -> bool:
        return bool(row["window"]) and int(row["target"]) != int(direction)
