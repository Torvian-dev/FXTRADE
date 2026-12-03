"""Engine mechanics on hand-built bars with a scripted strategy."""

import pandas as pd
import pytest

from fxbot.backtest import BacktestConfig, Backtester, build_report, compute_metrics
from fxbot.strategy import Direction

T0 = pd.Timestamp("2026-03-02 00:00", tz="UTC")  # a Monday


def bars(rows: list[tuple[float, float, float, float]], spread: float = 0.0002) -> pd.DataFrame:
    """rows of mid (o, h, l, c) → bid/ask frame with a constant spread."""
    idx = pd.date_range(T0, periods=len(rows), freq="1h", tz="UTC", name="time")
    df = pd.DataFrame(index=idx)
    for k, f in enumerate("ohlc"):
        m = pd.Series([r[k] for r in rows], index=idx)
        df[f"bid_{f}"] = m - spread / 2
        df[f"ask_{f}"] = m + spread / 2
    df["volume"] = 1
    return df


class Scripted:
    """Enters on chosen bar closes with a fixed stop distance; no trailing."""

    name = "scripted"

    def __init__(self, entries: dict[int, Direction], stop_distance: float) -> None:
        self.entries, self.stop_distance = entries, stop_distance

    def prepare(self, h1, h4):
        out = h1.copy()
        out["i"] = range(len(out))
        return out

    def entry_signal(self, row):
        return self.entries.get(int(row["i"]))

    def initial_stop(self, direction, fill_price, row):
        return fill_price - direction * self.stop_distance

    def update_stop(self, direction, stop, row):
        return stop


GBP_USD = 1.25
FLAT = (1.1000, 1.1005, 1.0995, 1.1000)


def run(rows, entries, stop=0.0050, **cfg):
    cfg.setdefault("financing_annual", 0.0)
    h1 = {"EUR_USD": bars(rows)}
    conv = {"GBP_USD": bars([(GBP_USD,) * 4] * len(rows), spread=0)}
    config = BacktestConfig(initial_equity=1000, risk_fraction=0.01, **cfg)
    return Backtester(Scripted(entries, stop), config).run(h1, {"EUR_USD": h1["EUR_USD"]}, conv)


def test_fills_next_open_at_ask_plus_slippage_and_stops_at_bid():
    rows = [FLAT, (1.1010, 1.1015, 1.1005, 1.1010), FLAT, (1.0990, 1.0990, 1.0900, 1.0950)]
    r = run(rows, {0: Direction.LONG}, slippage_pips=0.5)
    t = r.trades.iloc[0]
    assert t["entry_time"] == T0 + pd.Timedelta(hours=1)
    assert t["entry_price"] == pytest.approx(1.1010 + 0.0001 + 0.00005)  # ask open + slip
    assert t["exit_reason"] == "stop"
    assert t["exit_price"] == pytest.approx(t["initial_stop"] - 0.00005)  # stop - slip
    # Risk 1% of 1000 = £10; loss ≈ 1R plus slippage
    assert t["risk_amount"] == pytest.approx(10, rel=0.01)
    assert t["r_multiple"] == pytest.approx(-1.0, abs=0.02)


def test_gap_through_stop_fills_at_worse_open():
    rows = [FLAT, FLAT, (1.0900, 1.0910, 1.0890, 1.0900)]  # gaps 100 pips below
    r = run(rows, {0: Direction.LONG}, slippage_pips=0)
    t = r.trades.iloc[0]
    assert t["exit_price"] == pytest.approx(1.0900 - 0.0001)  # bid open, not the stop
    assert t["r_multiple"] < -1.5


def test_short_pnl_converted_to_gbp():
    rows = [FLAT, FLAT, (1.0900, 1.0905, 1.0895, 1.0900)]
    r = run(rows, {0: Direction.SHORT}, stop=0.0200, slippage_pips=0)
    t = r.trades.iloc[0]
    assert t["exit_reason"] == "end_of_data"
    usd_pnl = (t["entry_price"] - t["exit_price"]) * t["units"]
    assert t["pnl"] == pytest.approx(usd_pnl / GBP_USD)
    assert r.equity.iloc[-1] == pytest.approx(1000 + t["pnl"])


def test_no_trade_without_signal_and_equity_flat():
    r = run([FLAT] * 5, {})
    assert r.trades.empty
    assert (r.equity == 1000).all()


def test_max_units_cap_respected():
    r = run([FLAT] * 4, {0: Direction.LONG}, max_units=7)
    assert r.trades.iloc[0]["units"] == 7


def test_report_and_metrics_render():
    rows = [FLAT] * 30 + [(1.0990, 1.0990, 1.0900, 1.0950)] * 2
    r = run(rows, {0: Direction.LONG, 20: Direction.SHORT})
    m = compute_metrics(r.equity, r.trades)
    assert m.trades == len(r.trades)
    text = build_report(r, in_sample_fraction=0.5)
    assert "Out-of-sample" in text and "EUR_USD" in text


def test_financing_charged_pro_rata_on_notional():
    rows = [FLAT] * 25  # enter at bar 1, held to end of data (23 hours)
    r = run(rows, {0: Direction.LONG}, stop=0.0200, slippage_pips=0, financing_annual=0.05)
    t = r.trades.iloc[0]
    days = (t["exit_time"] - t["entry_time"]).total_seconds() / 86400
    expected = t["units"] * t["entry_price"] / GBP_USD * 0.05 * days / 365
    assert t["financing"] == pytest.approx(expected)
    price_pnl = (t["exit_price"] - t["entry_price"]) * t["units"] / GBP_USD
    assert t["pnl"] == pytest.approx(price_pnl - expected)


class TimedExit(Scripted):
    """Scripted entries with a time exit after `hold` closes."""

    def __init__(self, entries, stop_distance, hold):
        super().__init__(entries, stop_distance)
        self.hold = hold

    def should_exit(self, direction, bars_held, row):
        return bars_held >= self.hold


def test_time_exit_fills_at_next_open_after_hold_bars():
    rows = [FLAT] * 3 + [(1.1020, 1.1025, 1.1015, 1.1020)] * 5
    h1 = {"EUR_USD": bars(rows)}
    conv = {"GBP_USD": bars([(GBP_USD,) * 4] * len(rows), spread=0)}
    config = BacktestConfig(initial_equity=1000, risk_fraction=0.01, slippage_pips=0.5,
                            financing_annual=0.0)  # fmt: skip
    r = Backtester(TimedExit({0: Direction.LONG}, 0.0200, hold=3), config).run(
        h1, {"EUR_USD": h1["EUR_USD"]}, conv
    )
    t = r.trades.iloc[0]
    # Entry at bar 1's open; closes at bars 1, 2, 3 -> exit at bar 4's open.
    assert t["entry_time"] == T0 + pd.Timedelta(hours=1)
    assert t["exit_time"] == T0 + pd.Timedelta(hours=4)
    assert t["exit_reason"] == "exit"
    assert t["exit_price"] == pytest.approx(1.1020 - 0.0001 - 0.00005)  # bid open - slip
    assert len(r.trades) == 1


def test_stop_still_applies_before_time_exit():
    rows = [FLAT, FLAT, (1.0990, 1.0990, 1.0700, 1.0750)] + [FLAT] * 5
    h1 = {"EUR_USD": bars(rows)}
    conv = {"GBP_USD": bars([(GBP_USD,) * 4] * len(rows), spread=0)}
    config = BacktestConfig(initial_equity=1000, risk_fraction=0.01, financing_annual=0.0)
    r = Backtester(TimedExit({0: Direction.LONG}, 0.0200, hold=5), config).run(
        h1, {"EUR_USD": h1["EUR_USD"]}, conv
    )
    assert r.trades.iloc[0]["exit_reason"] == "stop"


def test_specs_drive_fractional_sizing_slippage_and_margin():
    from fxbot.instruments import InstrumentSpec

    spec = InstrumentSpec("SPX500_USD", "CFD", "US SPX 500", pip_location=0, units_precision=2,
                          min_units=0.01, margin_rate=0.05)  # fmt: skip
    rows = [(6000, 6005, 5995, 6000)] * 6
    h1 = {"SPX500_USD": bars(rows, spread=0.5)}
    conv = {"GBP_USD": bars([(GBP_USD,) * 4] * len(rows), spread=0)}
    config = BacktestConfig(initial_equity=10_000, risk_fraction=0.0025, slippage_pips=0.5,
                            financing_annual=0.0)  # fmt: skip
    r = Backtester(Scripted({0: Direction.LONG}, 120.0), config, specs={spec.name: spec}).run(
        h1, {"SPX500_USD": h1["SPX500_USD"]}, conv
    )
    t = r.trades.iloc[0]
    assert t["entry_price"] == pytest.approx(6000 + 0.25 + 0.5)  # ask + 0.5 point slippage
    assert t["units"] == pytest.approx(0.26)  # 25 / (120 * 0.8) rounded down to 0.01
    # Margin while open: 0.26 units x 6000 x 0.8 GBP/USD x 5%
    ex = r.exposure.iloc[2]
    assert ex.open_positions == 1
    assert ex.margin_used == pytest.approx(0.26 * 5999.75 * 0.8 * 0.05 / r.equity.iloc[2], rel=1e-3)
    assert 0 < ex.open_risk <= 0.0025 + 1e-9


def test_signal_below_minimum_size_is_skipped_and_counted():
    from fxbot.instruments import InstrumentSpec

    spec = InstrumentSpec("SPX500_USD", "CFD", "US SPX 500", 0, 2, 0.01, 0.05)
    rows = [(6000, 6005, 5995, 6000)] * 4
    h1 = {"SPX500_USD": bars(rows, spread=0.5)}
    conv = {"GBP_USD": bars([(GBP_USD,) * 4] * len(rows), spread=0)}
    config = BacktestConfig(initial_equity=100, risk_fraction=0.0025, financing_annual=0.0)
    r = Backtester(Scripted({0: Direction.LONG}, 120.0), config, specs={spec.name: spec}).run(
        h1, {"SPX500_USD": h1["SPX500_USD"]}, conv
    )
    assert r.trades.empty and r.skipped_signals == 1


def test_fees_charged_on_entry_and_exit():
    rows = [FLAT] * 4
    r = run(rows, {0: Direction.LONG}, stop=0.0200, slippage_pips=0, fee_rate=0.006)
    t = r.trades.iloc[0]
    entry_value = t["units"] * t["entry_price"] / GBP_USD
    exit_value = t["units"] * t["exit_price"] / GBP_USD
    assert t["fees"] == pytest.approx(0.006 * (entry_value + exit_value))
    price_pnl = (t["exit_price"] - t["entry_price"]) * t["units"] / GBP_USD
    assert t["pnl"] == pytest.approx(price_pnl - t["fees"])


def test_gross_exposure_cap_shrinks_later_entries():
    # Both instruments signal at once; the first fills the cap, so the second gets no room.
    rows = [FLAT] * 6
    h1 = {"EUR_USD": bars(rows), "GBP_USD": bars([(GBP_USD,) * 4] * len(rows), spread=0)}
    config = BacktestConfig(initial_equity=1000, risk_fraction=0.01, slippage_pips=0,
                            financing_annual=0.0, max_gross_exposure=1.0)  # fmt: skip
    # Stop only 1 pip away: risk sizing alone would want ~10,000 x equity in value.
    r = Backtester(Scripted({0: Direction.LONG}, 0.0001), config).run(h1, h1)
    t = r.trades[r.trades.instrument == "EUR_USD"].iloc[0]
    assert t["units"] * t["entry_price"] / GBP_USD <= 1000 + 1e-6


def test_long_only_filter_drops_shorts():
    from fxbot.strategy.filters import LongOnly

    s = LongOnly(Scripted({0: Direction.SHORT, 2: Direction.LONG}, 0.0050), name="lo")
    r = Backtester(s, BacktestConfig(initial_equity=1000, risk_fraction=0.01,
                                     financing_annual=0.0)).run(
        {"EUR_USD": bars([FLAT] * 6)}, {"EUR_USD": bars([FLAT] * 6)},
        {"GBP_USD": bars([(GBP_USD,) * 4] * 6, spread=0)},
    )  # fmt: skip
    assert list(r.trades.direction) == ["LONG"]


def test_exposure_cap_does_not_spend_unrealised_gains():
    """Regression: the spot cap counted unrealised gains as spendable, allowing ~130% exposure."""
    from fxbot.instruments import InstrumentSpec

    rally = [(100.0 + 5 * i, 100.5 + 5 * i, 99.5 + 5 * i, 100.0 + 5 * i) for i in range(8)]
    flat = [(50.0, 50.2, 49.8, 50.0)] * 8
    frames = {"AAA_USD": bars(rally, spread=0.0), "BBB_USD": bars(flat, spread=0.0)}

    class Plan(Scripted):
        """AAA signals at bar 0 (buys with all the cash); BBB signals at bar 4, after the rally."""

        def prepare(self, h1, h4):
            out = super().prepare(h1, h4)
            out["inst"] = h1.attrs["instrument"]
            return out

        def entry_signal(self, row):
            want = {("AAA_USD", 0), ("BBB_USD", 4)}
            return Direction.LONG if (row["inst"], int(row["i"])) in want else None

    spec = {n: InstrumentSpec(n, "CRYPTO", n, -8, 2, 0.01, margin_rate=1.0) for n in frames}
    config = BacktestConfig(account_ccy="USD", initial_equity=1000, risk_fraction=0.05,
                            slippage_pips=0, financing_annual=0.0,
                            max_gross_exposure=1.0)  # fmt: skip
    # 1-point stops: risk sizing alone would want far more than the cash, so the cap binds.
    r = Backtester(Plan({}, 1.0), config, specs=spec).run(frames, frames)
    assert r.exposure["margin_used"].max() <= 1.0 + 1e-9  # never more than 100% invested
    aaa = r.trades[r.trades.instrument == "AAA_USD"]
    assert len(aaa) == 1 and aaa.iloc[0].units * aaa.iloc[0].entry_price <= 1000 + 1e-9
    assert r.trades[r.trades.instrument == "BBB_USD"].empty  # no cash left for BBB
