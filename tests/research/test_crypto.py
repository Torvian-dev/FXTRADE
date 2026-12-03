import pandas as pd
import pytest

from fxbot.research.crypto import COINS, SLIPPAGE, VARIANTS, specs, to_gbp_frame


def test_usd_to_gbp_conversion_and_spread():
    idx = pd.date_range("2024-01-01", periods=3, freq="D", tz="UTC")
    usd = pd.DataFrame({"open": [100.0, 110, 120], "high": [105.0, 115, 125],
                        "low": [95.0, 105, 115], "close": [110.0, 120, 130],
                        "volume": [1.0, 1, 1]}, index=idx)  # fmt: skip
    # GBP/USD closes known the evening before each crypto bar opens.
    rate = pd.Series(
        [1.25, 1.30], index=[idx[0] - pd.Timedelta(hours=2), idx[1] - pd.Timedelta(hours=2)]
    )
    g = to_gbp_frame(usd, rate, spread=0.002)
    half = (0.002 + 2 * SLIPPAGE) / 2
    assert g.loc[idx[0], "ask_c"] == pytest.approx(110 / 1.25 * (1 + half))
    assert g.loc[idx[2], "bid_o"] == pytest.approx(120 / 1.30 * (1 - half))  # ffilled rate
    assert (g["ask_c"] > g["bid_c"]).all()


def test_specs_use_coinbase_increments():
    s = specs({"BTC": {"base_increment": "0.00000001"}, "DOGE": {"base_increment": "0.1"}})
    assert s["BTC_GBP"].units_precision == 8 and s["BTC_GBP"].margin_rate == 1.0
    assert s["DOGE_GBP"].units_precision == 1 and s["DOGE_GBP"].min_units == pytest.approx(0.1)


def test_preregistered_crypto_setup_is_fixed():
    assert len(COINS) == 14 and "BTC" in COINS and "USDC" not in COINS
    assert set(VARIANTS) == {"cr-turtle55", "cr-chandelier50"}
    for make in VARIANTS.values():
        s = make()
        assert s.entry_signal.__self__ is s  # wrapper is LongOnly
