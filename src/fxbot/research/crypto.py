"""Crypto trend-following test on Coinbase: docs/results/2026-11-24-crypto-preregistration.md.

Long-only, spot (no leverage), GBP account. Each coin's USD daily candles are converted to GBP
with GBP/USD, so the backtest sees the same GBP prices the live bot would trade. Costs per side:
half the coin's current GBP bid/ask spread + 0.05% slippage (both built into bid/ask) + the
Coinbase taker fee.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from fxbot.backtest import BacktestConfig, Backtester, BacktestResult
from fxbot.data import CandleStore
from fxbot.instruments import InstrumentSpec
from fxbot.strategy import build_strategy
from fxbot.strategy.filters import LongOnly

#: Pre-registered universe: Coinbase GBP markets with >= £20k daily volume on 2026-11-24,
#: excluding stablecoins. Do not edit; add a new universe.
COINS: tuple[str, ...] = (
    "BTC", "ETH", "SOL", "DOT", "LTC", "ATOM", "ETC", "UNI", "DOGE", "SHIB", "ADA", "LINK",
    "ALGO", "BCH",
)  # fmt: skip

SLIPPAGE = 0.0005  # per side, on top of the spread
FEE = 0.006  # Coinbase Advanced taker fee at the lowest volume tier
RISK = 0.01
EQUITY = 10_000.0
HISTORY_START = "2015-01-01"

VARIANTS = {
    "cr-turtle55": lambda: LongOnly(build_strategy("tf-turtle55"), name="cr_turtle55"),
    "cr-chandelier50": lambda: LongOnly(build_strategy("tf-chandelier50"), name="cr_chandelier50"),
}
PERIODS = {"P1": ("2016-07-01", "2021-07-01"), "P2": ("2021-07-01", "2026-11-20")}


def crypto_dir(data_dir: Path) -> Path:
    return data_dir / "crypto"


def candle_path(data_dir: Path, product: str) -> Path:
    return crypto_dir(data_dir) / "candles" / f"{product}.parquet"


def load_snapshot(data_dir: Path) -> dict:
    return json.loads((crypto_dir(data_dir) / "coinbase_snapshot.json").read_text())["coins"]


def to_gbp_frame(usd: pd.DataFrame, gbpusd_close: pd.Series, spread: float) -> pd.DataFrame:
    """USD OHLC -> GBP bid/ask frame, using the latest GBP/USD close known at each bar's open."""
    rate = pd.merge_asof(
        pd.DataFrame(index=usd.index),
        gbpusd_close.rename("rate").to_frame(),
        left_index=True,
        right_index=True,
        direction="backward",
    )["rate"]
    half = (spread + 2 * SLIPPAGE) / 2
    out = pd.DataFrame(index=usd.index)
    for f, col in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close")):
        mid = usd[col] / rate
        out[f"bid_{f}"] = mid * (1 - half)
        out[f"ask_{f}"] = mid * (1 + half)
    out["volume"] = usd["volume"]
    return out.dropna()


def gbpusd_close(data_dir: Path) -> pd.Series:
    fx = CandleStore(data_dir).load("GBP_USD", "D")
    if fx.empty:
        raise ValueError("No cached GBP_USD daily candles. Run: fxbot fetch --instruments GBP_USD")
    # OANDA daily bars open ~21:00-22:00 UTC; their close is known 24h later.
    close = (fx["bid_c"] + fx["ask_c"]) / 2
    close.index = close.index + pd.Timedelta(hours=24)
    return close


def specs(snapshot: dict) -> dict[str, InstrumentSpec]:
    out = {}
    for coin, info in snapshot.items():
        step = Decimal(info["base_increment"])
        places = max(0, -step.as_tuple().exponent)
        out[f"{coin}_GBP"] = InstrumentSpec(
            name=f"{coin}_GBP", type="CRYPTO", display_name=coin, pip_location=-8,
            units_precision=places, min_units=float(step), margin_rate=1.0,
            display_precision=8,
        )  # fmt: skip
    return out


def load_frames(data_dir: Path, coins=COINS) -> dict[str, pd.DataFrame]:
    snapshot, rate = load_snapshot(data_dir), gbpusd_close(data_dir)
    frames = {}
    for coin in coins:
        path = candle_path(data_dir, f"{coin}-USD")
        if not path.exists():
            raise ValueError(f"No cached candles for {coin}-USD. Run: fxbot crypto-fetch")
        frames[f"{coin}_GBP"] = to_gbp_frame(
            pd.read_parquet(path), rate, snapshot[coin]["gbp_spread"]
        )
    return frames


def run(variant: str, equity: float, data_dir: Path, fee: float = FEE) -> BacktestResult:
    frames = load_frames(data_dir)
    config = BacktestConfig(
        account_ccy="GBP", initial_equity=equity, risk_fraction=RISK, slippage_pips=0.0,
        financing_annual=0.0, fee_rate=fee, max_gross_exposure=1.0,
    )  # fmt: skip
    result = Backtester(VARIANTS[variant](), config, specs=specs(load_snapshot(data_dir))).run(
        frames, frames
    )
    result.instrument_classes = {f"{c}_GBP": c for c in COINS}
    return result


def buy_and_hold(frame: pd.DataFrame, start: str, end: str) -> dict[str, float]:
    """Buy at the first ask in the window, value at the bid: the passive benchmark."""
    w = frame.loc[pd.Timestamp(start, tz="UTC") : pd.Timestamp(end, tz="UTC")]
    value = w["bid_c"] / w["ask_o"].iloc[0] * (1 - FEE) ** 2
    daily = value.pct_change().dropna()
    sharpe = float(daily.mean() / daily.std() * np.sqrt(365)) if daily.std() > 0 else 0.0
    return {
        "return": float(value.iloc[-1] - 1),
        "max_drawdown": float((value / value.cummax() - 1).min()),
        "sharpe": sharpe,
    }
