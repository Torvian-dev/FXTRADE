"""Fixed instrument universes. Pre-registered: do not edit an existing universe, add a new one."""

from __future__ import annotations

#: docs/results/2026-11-23-tf-preregistration.md. 27 markets across six asset classes,
#: chosen from the account's tradeable list before any of their price history was downloaded.
DIVERSIFIED_V1: dict[str, str] = {
    # Equity indices
    "SPX500_USD": "equities", "NAS100_USD": "equities", "UK100_GBP": "equities",
    "DE30_EUR": "equities", "JP225_USD": "equities", "AU200_AUD": "equities",
    # Government bonds
    "USB10Y_USD": "bonds", "USB30Y_USD": "bonds", "DE10YB_EUR": "bonds", "UK10YB_GBP": "bonds",
    # Energy
    "BCO_USD": "energy", "WTICO_USD": "energy", "NATGAS_USD": "energy",
    # Metals
    "XAU_USD": "metals", "XAG_USD": "metals", "XCU_USD": "metals", "XPT_USD": "metals",
    # Agriculture
    "CORN_USD": "agriculture", "WHEAT_USD": "agriculture", "SOYBN_USD": "agriculture",
    "SUGAR_USD": "agriculture",
    # Currencies
    "EUR_USD": "fx", "GBP_USD": "fx", "USD_JPY": "fx", "AUD_USD": "fx", "USD_CAD": "fx",
    "USD_CHF": "fx",
}  # fmt: skip

#: docs/results/2026-11-23-fx-xs-preregistration.md: every currency the account offers,
#: each traded through its USD pair (20 pairs).
FX_USD_PAIRS_V1: tuple[str, ...] = (
    "AUD_USD", "EUR_USD", "GBP_USD", "NZD_USD", "USD_CAD", "USD_CHF", "USD_CNH", "USD_CZK",
    "USD_DKK", "USD_HKD", "USD_HUF", "USD_JPY", "USD_MXN", "USD_NOK", "USD_PLN", "USD_SEK",
    "USD_SGD", "USD_THB", "USD_TRY", "USD_ZAR",
)  # fmt: skip

UNIVERSES: dict[str, dict[str, str]] = {
    "diversified-v1": DIVERSIFIED_V1,
    "fx-usd-v1": {p: "fx" for p in FX_USD_PAIRS_V1},
}
