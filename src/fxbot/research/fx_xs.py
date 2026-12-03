"""Cross-sectional FX test: docs/results/2026-11-23-fx-xs-preregistration.md."""

from __future__ import annotations

import json
from pathlib import Path

from fxbot.backtest import BacktestConfig, Backtester, BacktestResult
from fxbot.data import CandleStore
from fxbot.instruments import load_specs
from fxbot.rates import FXFinancing, daily_rates, load_policy_rates
from fxbot.strategy.xsection import CrossSectionalFX, XSParams, build_targets
from fxbot.universe import FX_USD_PAIRS_V1

#: Pre-registered variants. Do not edit; add new ones.
VARIANTS: dict[str, XSParams] = {
    "fx-carry": XSParams(signal="carry"),
    "fx-mom": XSParams(signal="momentum"),
    "fx-combo": XSParams(signal="combo"),
}

PERIODS = {"P1": ("2006-01-01", "2016-01-01"), "P2": ("2016-01-01", "2026-11-20")}


def currency_of(pair: str) -> str:
    return pair.replace("USD", "").strip("_")


def run(variant: str, equity: float, data_dir: Path) -> BacktestResult:
    params = VARIANTS[variant]
    store = CandleStore(data_dir)
    bars = {p: store.load(p, "D") for p in FX_USD_PAIRS_V1}
    missing = [p for p, df in bars.items() if df.empty]
    if missing:
        raise ValueError(f"No cached daily candles for {missing}")
    monthly = load_policy_rates(data_dir / "rates" / "bis_cbpol_monthly.csv")
    rates = daily_rates(monthly, "2004-01-01", "2026-12-31")
    markups = json.loads((data_dir / "rates" / "oanda_markups.json").read_text())
    targets = build_targets(bars, params, rates)
    strategy = CrossSectionalFX(targets, params, name=variant)
    config = BacktestConfig(
        account_ccy="GBP", initial_equity=equity, risk_fraction=0.005, slippage_pips=0.5
    )
    result = Backtester(
        strategy,
        config,
        specs=load_specs(data_dir / "instruments.json"),
        financing_model=FXFinancing(rates, markups),
    ).run(bars, bars)
    result.instrument_classes = {p: currency_of(p) for p in FX_USD_PAIRS_V1}
    return result
