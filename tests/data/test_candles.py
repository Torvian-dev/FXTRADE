from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from fxbot.data import CandleStore, candles_to_frame, find_gaps
from tests.conftest import FakeCandleServer, make_client

START = datetime(2026, 1, 5, tzinfo=UTC)  # a Monday


def test_frame_has_bid_ask_columns_utc_index_and_drops_incomplete():
    server = FakeCandleServer(START, hours=5)
    candles = make_client(server).get_candles("EUR_USD", "H1", start=START, count=5)
    df = candles_to_frame(candles)
    assert len(df) == 4
    assert list(df.columns[:8]) == [
        "bid_o",
        "bid_h",
        "bid_l",
        "bid_c",
        "ask_o",
        "ask_h",
        "ask_l",
        "ask_c",
    ]
    assert str(df.index.tz) == "UTC"
    assert (df["ask_c"] > df["bid_c"]).all()


def test_empty_input_gives_empty_typed_frame():
    df = candles_to_frame([])
    assert df.empty and str(df.index.tz) == "UTC"


def test_store_round_trip_and_incremental_update(tmp_path):
    store = CandleStore(tmp_path)
    server = FakeCandleServer(START, hours=300)
    client = make_client(server)

    # First fetch only covers part of the history.
    end = START + timedelta(days=3)
    first = store.update(client, "EUR_USD", "H1", start=START, end=end)
    assert len(first) == 72
    assert store.path("EUR_USD", "H1").exists()

    # Second fetch resumes after the cached bar instead of re-downloading.
    server.requests.clear()
    full = store.update(client, "EUR_USD", "H1", start=START)
    first_req_from = server.requests[0].url.params["from"]
    assert first_req_from.startswith((first.index[-1] + timedelta(hours=1)).strftime("%Y-%m-%dT%H"))
    assert len(full) == 299
    assert full.index.is_unique and full.index.is_monotonic_increasing
    pd.testing.assert_frame_equal(store.load("EUR_USD", "H1"), full)


def test_store_backfills_earlier_history(tmp_path):
    store = CandleStore(tmp_path)
    server = FakeCandleServer(START, hours=200)
    client = make_client(server)

    store.update(client, "EUR_USD", "H1", start=START + timedelta(days=2))
    df = store.update(client, "EUR_USD", "H1", start=START)
    assert df.index[0] == pd.Timestamp(START)
    assert len(df) == 199 and df.index.is_unique


def test_weekends_are_not_gaps_but_missing_data_is():
    server = FakeCandleServer(START, hours=24 * 10)  # spans a weekend
    df = candles_to_frame(make_client(server).iter_candles("EUR_USD", "H1", start=START))
    assert find_gaps(df, "H1").empty

    holed = df.drop(df.index[30:150])  # 5 days of trading hours missing
    gaps = find_gaps(holed, "H1")
    assert len(gaps) == 1
    assert gaps.loc[0, "start"] == df.index[29]


def test_unknown_granularity_rejected():
    with pytest.raises(ValueError):
        find_gaps(candles_to_frame([]), "W7")
