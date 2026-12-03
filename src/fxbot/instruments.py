"""Instrument metadata and currency conversion to the account currency."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

# OANDA names FX pairs against USD with these currencies first (EUR_USD), others second (USD_JPY).
_USD_QUOTED = {"EUR", "GBP", "AUD", "NZD"}


@dataclass(frozen=True)
class InstrumentSpec:
    """Broker metadata needed to size and cost trades (from OANDA's instruments endpoint)."""

    name: str
    type: str  # CURRENCY, CFD or METAL
    display_name: str
    pip_location: int  # pip size = 10 ** pip_location
    units_precision: int  # decimal places allowed in trade units
    min_units: float
    margin_rate: float
    display_precision: int = 5  # decimal places OANDA accepts in prices

    @property
    def pip(self) -> float:
        return 10.0**self.pip_location

    @property
    def units_step(self) -> float:
        return 10.0**-self.units_precision

    @classmethod
    def from_oanda(cls, raw: dict) -> InstrumentSpec:
        return cls(
            name=raw["name"],
            type=raw["type"],
            display_name=raw["displayName"],
            pip_location=int(raw["pipLocation"]),
            units_precision=int(raw["tradeUnitsPrecision"]),
            min_units=float(raw["minimumTradeSize"]),
            margin_rate=float(raw["marginRate"]),
            display_precision=int(raw.get("displayPrecision", 5)),
        )


def save_specs(specs: Mapping[str, InstrumentSpec], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({k: asdict(v) for k, v in sorted(specs.items())}, indent=2))


def load_specs(path: Path) -> dict[str, InstrumentSpec]:
    if not path.exists():
        return {}
    return {k: InstrumentSpec(**v) for k, v in json.loads(path.read_text()).items()}


@dataclass(frozen=True)
class Instrument:
    name: str  # OANDA name, e.g. "EUR_USD" or "SPX500_USD"

    @property
    def base(self) -> str:
        return self.name.split("_")[0]

    @property
    def quote(self) -> str:
        return self.name.split("_")[-1]

    @property
    def pip(self) -> float:
        """FX pip size: 0.01 for JPY-quoted pairs, 0.0001 otherwise. Use InstrumentSpec for CFDs."""
        return 0.01 if self.quote == "JPY" else 0.0001


def usd_pair(ccy: str) -> str:
    """OANDA's name for the FX pair between ``ccy`` and USD."""
    return f"{ccy}_USD" if ccy in _USD_QUOTED else f"USD_{ccy}"


def conversion_rate(ccy: str, account_ccy: str, mids: Mapping[str, float]) -> float:
    """Units of ``account_ccy`` per one unit of ``ccy``, from mid prices keyed by instrument.

    Tries a direct pair either way round, then crosses via USD.
    Raises KeyError if the prices needed aren't available.
    """
    if ccy == account_ccy:
        return 1.0
    direct, inverse = f"{ccy}_{account_ccy}", f"{account_ccy}_{ccy}"
    if direct in mids:
        return mids[direct]
    if inverse in mids:
        return 1.0 / mids[inverse]
    if "USD" not in (ccy, account_ccy):
        return conversion_rate(ccy, "USD", mids) * conversion_rate("USD", account_ccy, mids)
    raise KeyError(f"No price available to convert {ccy} to {account_ccy}")


def instruments_needed_for_conversion(instruments: list[str], account_ccy: str) -> set[str]:
    """Extra FX pairs whose prices are needed to value P/L in the account currency."""
    needed: set[str] = set()
    for name in instruments:
        quote = Instrument(name).quote
        if quote == account_ccy:
            continue
        if f"{quote}_{account_ccy}" in instruments or f"{account_ccy}_{quote}" in instruments:
            continue
        if quote != "USD":
            needed.add(usd_pair(quote))
        if account_ccy != "USD":
            needed.add(usd_pair(account_ccy))
    return needed - set(instruments)
