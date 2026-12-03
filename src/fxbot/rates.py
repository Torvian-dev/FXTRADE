"""Central bank policy rates (BIS WS_CBPOL) and an OANDA-style FX financing model.

Rates are used two ways:
- Carry **signals** (which currencies pay the most interest).
- **Financing** in backtests: holding BASE_QUOTE long earns r_base - r_quote, short earns
  r_quote - r_base, and either side pays OANDA's markup on top.

To avoid lookahead, the end-of-month rate for month m only applies from the first day of
month m+1.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd

#: Currency -> BIS reference area. SGD has no policy rate (MAS targets the exchange rate).
BIS_AREA = {
    "USD": "US", "EUR": "XM", "GBP": "GB", "JPY": "JP", "CHF": "CH", "CAD": "CA", "AUD": "AU",
    "NZD": "NZ", "SEK": "SE", "NOK": "NO", "DKK": "DK", "PLN": "PL", "HUF": "HU", "CZK": "CZ",
    "TRY": "TR", "ZAR": "ZA", "MXN": "MX", "THB": "TH", "HKD": "HK", "CNH": "CN",
}  # fmt: skip

BIS_URL = (
    "https://stats.bis.org/api/v1/data/WS_CBPOL/M."
    + "+".join(sorted(set(BIS_AREA.values())))
    + "/all?startPeriod=2004-01&format=csv"
)


def load_policy_rates(path: Path) -> pd.DataFrame:
    """Monthly end-of-period policy rates as decimals, PeriodIndex x currency columns.

    Pre-registered fills (docs/results/2026-11-23-fx-xs-preregistration.md):
    - JPY: months missing from BIS (2004-01..2006-02 and 2013-05..2016-08, both zero-rate
      periods at the Bank of Japan) are set to 0.0.
    - SGD: no policy rate exists, so the USD rate is used as a proxy (zero carry vs USD).
    - Any other isolated missing month is forward-filled.
    """
    raw = pd.read_csv(path, usecols=["REF_AREA", "TIME_PERIOD", "OBS_VALUE"])
    wide = raw.pivot_table(index="TIME_PERIOD", columns="REF_AREA", values="OBS_VALUE")
    wide.index = pd.PeriodIndex(wide.index, freq="M")
    full = pd.period_range(wide.index.min(), wide.index.max(), freq="M")
    wide = wide.reindex(full)
    rates = pd.DataFrame(index=full)
    for ccy, area in BIS_AREA.items():
        col = wide[area] if area in wide else pd.Series(np.nan, index=full)
        rates[ccy] = col.fillna(0.0) if ccy == "JPY" else col.ffill()
    rates["SGD"] = rates["USD"]
    return rates / 100.0


def daily_rates(monthly: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Calendar-daily rates where month m's end-of-period value applies through month m+1."""
    days = pd.date_range(start, end, freq="D", tz="UTC")
    effective = monthly.copy()
    effective.index = (monthly.index + 1).to_timestamp().tz_localize("UTC")  # 1st of next month
    return effective.reindex(days, method="ffill")


def implied_markups(raw_instruments: list[dict]) -> dict[str, float]:
    """OANDA financing markup per pair from current long/short rates: m = -(long + short) / 2.

    OANDA quotes longRate ~ diff - m and shortRate ~ -diff - m, so the average is -m.
    """
    out = {}
    for r in raw_instruments:
        fin = r.get("financing") or {}
        if r.get("type") == "CURRENCY" and "longRate" in fin:
            out[r["name"]] = -(float(fin["longRate"]) + float(fin["shortRate"])) / 2
    return out


class FXFinancing:
    """Accrued financing for FX positions: interest differential minus OANDA's markup."""

    def __init__(self, rates_daily: pd.DataFrame, markups: Mapping[str, float]) -> None:
        self._days = rates_daily.index
        self._markups = dict(markups)
        self._cum: dict[str, np.ndarray] = {}
        self._rates = rates_daily

    def _cumdiff(self, pair: str) -> np.ndarray:
        if pair not in self._cum:
            base, quote = pair.split("_")
            diff = (self._rates[base] - self._rates[quote]).fillna(0.0).to_numpy()
            self._cum[pair] = np.concatenate([[0.0], np.cumsum(diff / 365.0)])
        return self._cum[pair]

    def accrual(self, pair: str, direction: int, t0: pd.Timestamp, t1: pd.Timestamp) -> float:
        """Fraction of position value earned (+) or paid (-) between t0 and t1."""
        i0 = self._days.searchsorted(t0.normalize())
        i1 = self._days.searchsorted(t1.normalize())
        cum = self._cumdiff(pair)
        i0, i1 = min(i0, len(cum) - 1), min(i1, len(cum) - 1)
        days = (t1 - t0).total_seconds() / 86400
        markup = self._markups.get(pair, 0.0)
        return direction * (cum[i1] - cum[i0]) - markup * days / 365.0
