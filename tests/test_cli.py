"""CLI backtest loads the candle timeframes the chosen variant needs."""

import pytest

from fxbot.cli import main
from fxbot.data import CandleStore
from tests.strategy.test_trend import synthetic


@pytest.fixture
def daily_only_store(tmp_path, monkeypatch, no_env):
    store = CandleStore(tmp_path / "data")
    for i, inst in enumerate(["EUR_USD", "GBP_USD"]):
        df = synthetic(400, "24h", 0.0005, seed=i)
        df.index.name = "time"
        store.save(inst, "D", df)
    monkeypatch.setenv("FXBOT_DATA_DIR", str(tmp_path / "data"))
    return store


def test_daily_variant_uses_daily_bars(daily_only_store, capsys):
    # Regression: the backtest command used to load H1 bars whatever the variant.
    rc = main(["backtest", "--variant", "v2-d55", "--instruments", "EUR_USD", "GBP_USD"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "D signals, D trend" in out
    assert "400 D bars" in out


def test_missing_timeframe_gives_clear_error(daily_only_store, capsys):
    rc = main(["backtest", "--variant", "v2-h4", "--instruments", "EUR_USD", "GBP_USD"])
    assert rc == 2
    assert "No cached H4 candles" in capsys.readouterr().err
