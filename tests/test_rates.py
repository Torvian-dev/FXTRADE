import pandas as pd
import pytest

from fxbot.rates import FXFinancing, daily_rates, implied_markups, load_policy_rates
from tests.conftest import load_fixture

CSV = """FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE
M,US,2006-01,4.50
M,US,2006-02,4.50
M,US,2006-03,4.75
M,JP,2006-03,0.00
M,XM,2006-01,2.25
M,XM,2006-02,2.50
M,XM,2006-03,2.50
"""


@pytest.fixture
def monthly(tmp_path):
    p = tmp_path / "bis.csv"
    p.write_text(CSV)
    return load_policy_rates(p)


def test_percent_to_decimal_and_fills(monthly):
    assert monthly.loc[pd.Period("2006-03", "M"), "USD"] == pytest.approx(0.0475)
    assert monthly.loc[pd.Period("2006-01", "M"), "JPY"] == 0.0  # missing JPY -> 0
    assert (monthly["SGD"] == monthly["USD"]).all()  # SGD proxied by USD


def test_month_end_rate_only_applies_from_next_month(monthly):
    d = daily_rates(monthly, "2006-01-01", "2006-04-30")
    assert pd.isna(d.loc[pd.Timestamp("2006-01-15", tz="UTC"), "USD"])  # Jan rate not yet known
    assert d.loc[pd.Timestamp("2006-03-31", tz="UTC"), "USD"] == pytest.approx(0.045)
    assert d.loc[pd.Timestamp("2006-04-01", tz="UTC"), "USD"] == pytest.approx(0.0475)


def test_implied_markup_from_real_oanda_financing_fields():
    raw = load_fixture("oanda_instruments.json")["instruments"]
    m = implied_markups(raw)
    assert set(m) == {"EUR_USD"}  # only CURRENCY instruments
    eur = next(r for r in raw if r["name"] == "EUR_USD")["financing"]
    assert m["EUR_USD"] == pytest.approx(-(float(eur["longRate"]) + float(eur["shortRate"])) / 2)


def test_financing_accrual_long_short_and_markup():
    days = pd.date_range("2020-01-01", "2020-12-31", freq="D", tz="UTC")
    rates = pd.DataFrame({"AUD": 0.05, "USD": 0.01}, index=days)
    fin = FXFinancing(rates, {"AUD_USD": 0.01})
    t0, t1 = pd.Timestamp("2020-02-01", tz="UTC"), pd.Timestamp("2020-03-02", tz="UTC")
    n = 30
    assert fin.accrual("AUD_USD", +1, t0, t1) == pytest.approx((0.04 - 0.01) * n / 365)
    assert fin.accrual("AUD_USD", -1, t0, t1) == pytest.approx((-0.04 - 0.01) * n / 365)
