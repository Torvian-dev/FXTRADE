from datetime import UTC, datetime, timedelta

import httpx

from fxbot.broker.coinbase import CoinbasePublic

DAY = 86400


def fake_server(first: datetime, days: int):
    calls = []

    def handler(request):
        calls.append(request)
        p = request.url.params
        assert p["granularity"] == "ONE_DAY"
        assert request.url.path == "/api/v3/brokerage/market/products/BTC-USD/candles"
        s, e = int(p["start"]), int(p["end"])
        t0 = int(first.timestamp())
        candles = [
            {
                "start": str(t),
                "low": "1",
                "high": "3",
                "open": "2",
                "close": str(2 + (t - t0) / DAY),
                "volume": "10",
            }
            for t in range(t0, t0 + days * DAY, DAY)
            if s <= t < e
        ][::-1]  # newest first, like the real API
        return httpx.Response(200, json={"candles": candles})  # fmt: skip

    return handler, calls


def test_pages_sorts_and_drops_todays_bar():
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    first = today - timedelta(days=700)
    handler, calls = fake_server(first, 701)  # includes today's still-forming bar
    cb = CoinbasePublic(transport=httpx.MockTransport(handler), sleep=lambda _: None)
    df = cb.daily_candles("BTC-USD", first, today + timedelta(days=1))
    assert len(calls) == 3  # 300-day windows
    assert len(df) == 700 and df.index.is_monotonic_increasing and df.index.is_unique
    assert df.index[-1] < today
    assert df["close"].iloc[0] == 2.0 and str(df.index.tz) == "UTC"


def test_retries_rate_limits():
    n = []

    def handler(request):
        n.append(1)
        if len(n) == 1:
            return httpx.Response(429, text="slow down")
        return httpx.Response(200, json={"candles": []})

    cb = CoinbasePublic(transport=httpx.MockTransport(handler), sleep=lambda _: None)
    t = datetime(2020, 1, 1, tzinfo=UTC)
    assert cb.daily_candles("BTC-USD", t, t + timedelta(days=5)).empty
    assert len(n) == 2
