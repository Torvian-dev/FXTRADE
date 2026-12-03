import pytest

from fxbot.instruments import (
    Instrument,
    InstrumentSpec,
    conversion_rate,
    instruments_needed_for_conversion,
    load_specs,
    save_specs,
    usd_pair,
)
from fxbot.universe import DIVERSIFIED_V1
from tests.conftest import load_fixture

MIDS = {"GBP_USD": 1.25, "USD_JPY": 150.0, "EUR_USD": 1.10}


def test_pip_sizes():
    assert Instrument("EUR_USD").pip == 0.0001
    assert Instrument("USD_JPY").pip == 0.01
    assert Instrument("SPX500_USD").quote == "USD"


def test_conversions_to_gbp():
    assert conversion_rate("GBP", "GBP", MIDS) == 1.0
    assert conversion_rate("USD", "GBP", MIDS) == pytest.approx(1 / 1.25)
    assert conversion_rate("JPY", "GBP", MIDS) == pytest.approx(1 / 150 / 1.25)
    assert conversion_rate("EUR", "GBP", MIDS) == pytest.approx(1.10 / 1.25)


def test_missing_price_raises():
    with pytest.raises(KeyError):
        conversion_rate("CHF", "GBP", MIDS)


def test_usd_pair_names_follow_oanda_convention():
    assert usd_pair("EUR") == "EUR_USD"
    assert usd_pair("AUD") == "AUD_USD"
    assert usd_pair("JPY") == "USD_JPY"
    assert usd_pair("CAD") == "USD_CAD"


def test_conversion_instruments():
    basket = ["EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD"]
    assert instruments_needed_for_conversion(basket, "GBP") == set()
    assert instruments_needed_for_conversion(["USD_JPY"], "GBP") == {"GBP_USD"}
    assert instruments_needed_for_conversion(["DE30_EUR"], "GBP") == {"EUR_USD", "GBP_USD"}
    assert instruments_needed_for_conversion(["AU200_AUD"], "GBP") == {"AUD_USD", "GBP_USD"}
    # The diversified universe contains every FX pair it needs for GBP conversion.
    assert instruments_needed_for_conversion(list(DIVERSIFIED_V1), "GBP") == set()


def test_spec_from_real_oanda_response_and_round_trip(tmp_path):
    raw = {r["name"]: r for r in load_fixture("oanda_instruments.json")["instruments"]}
    spx = InstrumentSpec.from_oanda(raw["SPX500_USD"])
    assert spx.type == "CFD" and spx.pip == 1.0
    assert spx.units_step == pytest.approx(0.01) and spx.min_units == pytest.approx(0.01)
    gold = InstrumentSpec.from_oanda(raw["XAU_USD"])
    assert gold.pip == pytest.approx(0.01)
    specs = {s.name: s for s in (spx, gold)}
    save_specs(specs, tmp_path / "i.json")
    assert load_specs(tmp_path / "i.json") == specs
    assert load_specs(tmp_path / "missing.json") == {}


def test_diversified_universe_is_fixed():
    assert len(DIVERSIFIED_V1) == 27
    assert set(DIVERSIFIED_V1.values()) == {
        "equities",
        "bonds",
        "energy",
        "metals",
        "agriculture",
        "fx",
    }
