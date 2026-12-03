from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from fxbot.broker import OandaAPIError
from tests.conftest import FakeCandleServer, load_fixture, make_client


def test_sends_auth_and_datetime_headers():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=load_fixture("oanda_account_summary.json"))

    make_client(handler).get_account_summary()
    assert seen[0].headers["Authorization"] == "Bearer test-token"
    assert seen[0].headers["Accept-Datetime-Format"] == "RFC3339"
    assert seen[0].url.path == "/v3/accounts/101-004-1234567-001/summary"


def test_account_summary_parsed_as_decimals():
    client = make_client(
        lambda r: httpx.Response(200, json=load_fixture("oanda_account_summary.json"))
    )
    a = client.get_account_summary()
    assert a.currency == "GBP"
    assert a.balance == Decimal("100000.0000")
    assert a.nav == Decimal("100012.3400")
    assert a.open_trade_count == 1


def test_prices_parsed_with_spread_and_tradeable_flag():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=load_fixture("oanda_pricing.json"))

    prices = make_client(handler).get_prices(["EUR_USD", "USD_JPY"])
    assert seen[0].url.params["instruments"] == "EUR_USD,USD_JPY"
    eur, jpy = prices
    assert eur.spread == Decimal("0.00012")
    assert eur.tradeable and not jpy.tradeable
    assert eur.time == datetime(2026, 11, 23, 10, 15, 2, 987654, tzinfo=UTC)


def test_candles_request_bid_ask_and_parse_fixture():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=load_fixture("oanda_candles_eurusd_h1.json"))

    candles = make_client(handler).get_candles(
        "EUR_USD", "H1", start=datetime(2026, 11, 20, 8, tzinfo=UTC), count=3
    )
    params = seen[0].url.params
    assert params["price"] == "BA"
    assert params["granularity"] == "H1"
    assert params["from"] == "2026-11-20T08:00:00.000000Z"
    assert len(candles) == 3
    assert candles[0].bid.c == Decimal("1.08470")
    assert candles[0].ask.c == Decimal("1.08482")
    assert candles[-1].complete is False


def test_naive_datetimes_rejected():
    client = make_client(lambda r: httpx.Response(200, json={"candles": []}))
    with pytest.raises(ValueError, match="timezone-aware"):
        client.get_candles("EUR_USD", "H1", start=datetime(2026, 1, 1))


def test_count_limit_enforced():
    client = make_client(lambda r: httpx.Response(200, json={"candles": []}))
    with pytest.raises(ValueError):
        client.get_candles("EUR_USD", "H1", start=datetime(2026, 1, 1, tzinfo=UTC), count=5001)


def test_iter_candles_paginates_without_duplicates_and_skips_incomplete():
    start = datetime(2026, 1, 5, tzinfo=UTC)  # a Monday
    server = FakeCandleServer(start, hours=250)
    candles = list(make_client(server).iter_candles("EUR_USD", "H1", start=start, page_size=100))

    assert server.requests[1].url.params["includeFirst"] == "false"
    times = [c.time for c in candles]
    assert len(times) == len(set(times)) == 249  # final, still-forming bar excluded
    assert times == sorted(times)
    assert all(c.complete for c in candles)


def test_iter_candles_stops_at_end():
    start = datetime(2026, 1, 5, tzinfo=UTC)
    server = FakeCandleServer(start, hours=500)
    end = start + timedelta(hours=10)
    candles = list(make_client(server).iter_candles("EUR_USD", "H1", start=start, end=end))
    assert len(candles) == 10
    assert all(c.time < end for c in candles)


def test_retries_on_rate_limit_then_succeeds():
    calls, sleeps = [], []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            return httpx.Response(429, json={"errorMessage": "slow down"})
        return httpx.Response(200, json=load_fixture("oanda_account_summary.json"))

    client = make_client(handler)
    client._sleep = sleeps.append
    client.get_account_summary()
    assert len(calls) == 3
    assert sleeps == [1.0, 2.0]  # exponential backoff


def test_retries_on_transport_error():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, json=load_fixture("oanda_account_summary.json"))

    make_client(handler).get_account_summary()
    assert len(calls) == 2


def test_gives_up_after_max_retries():
    client = make_client(lambda r: httpx.Response(503, text="down"), max_retries=2)
    with pytest.raises(OandaAPIError) as exc:
        client.get_account_summary()
    assert exc.value.status_code == 503


def test_client_errors_are_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401, json={"errorMessage": "Insufficient authorization"})

    with pytest.raises(OandaAPIError, match="Insufficient authorization"):
        make_client(handler).get_account_summary()
    assert len(calls) == 1


def test_orders_refused_unless_explicitly_allowed():
    """Order methods exist, but a client must be created with allow_orders=True to use them."""
    from fxbot.broker import OrdersDisabled

    calls = []
    client = make_client(lambda r: calls.append(r) or httpx.Response(201, json={}))
    with pytest.raises(OrdersDisabled):
        client.place_market_order("EUR_USD", "1", "1.0", "1.2", tag="fxbot", comment="t")
    with pytest.raises(OrdersDisabled):
        client.close_trade("123")
    assert calls == []  # nothing reached the network


def test_short_pages_from_include_first_false_do_not_stop_paging():
    """Regression: OANDA returns count - 1 candles when includeFirst=false.

    Paging used to stop at the first short page, truncating history (seen live:
    2 years of H1 stopped at 9,999 candles).
    """
    start = datetime(2026, 1, 5, tzinfo=UTC)
    server = FakeCandleServer(start, hours=1000)
    candles = list(make_client(server).iter_candles("EUR_USD", "H1", start=start, page_size=100))
    assert len(candles) == 999
    assert len(server.requests) > 3


def test_get_instruments():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=load_fixture("oanda_instruments.json"))

    raw = make_client(handler).get_instruments()
    assert seen[0].url.path == "/v3/accounts/101-004-1234567-001/instruments"
    assert {r["name"] for r in raw} == {"EUR_USD", "XAU_USD", "SPX500_USD"}


FILL = {
    "orderCreateTransaction": {"id": "10", "type": "MARKET_ORDER"},
    "orderFillTransaction": {
        "id": "11", "price": "1.08524",
        "tradeOpened": {"tradeID": "11", "units": "25", "price": "1.08524"},
    },
}  # fmt: skip


def test_market_order_payload_has_stop_bound_and_tag():
    import json

    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json=FILL)

    client = make_client(handler, allow_orders=True)
    result = client.place_market_order(
        "EUR_USD", "-25", "1.09100", "1.08300", tag="fxbot", comment="carry 2026-11"
    )
    body = json.loads(seen[0].content)["order"]
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/v3/accounts/101-004-1234567-001/orders"
    assert body["type"] == "MARKET" and body["timeInForce"] == "FOK"
    assert body["units"] == "-25" and body["priceBound"] == "1.08300"
    assert body["stopLossOnFill"] == {"price": "1.09100", "timeInForce": "GTC"}
    assert body["tradeClientExtensions"] == {"tag": "fxbot", "comment": "carry 2026-11"}
    assert result.filled and result.trade_id == "11" and str(result.units) == "25"


def test_cancelled_order_reports_reason():
    cancel = {"orderCreateTransaction": {"id": "10"},
              "orderCancelTransaction": {"id": "11", "reason": "BOUNDS_VIOLATION"}}  # fmt: skip
    client = make_client(lambda r: httpx.Response(201, json=cancel), allow_orders=True)
    result = client.place_market_order("EUR_USD", "1", "1.0", "1.2", tag="fxbot", comment="c")
    assert not result.filled and result.reason == "BOUNDS_VIOLATION"


def test_orders_are_never_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503, json={"errorMessage": "down"})

    client = make_client(handler, allow_orders=True)
    with pytest.raises(OandaAPIError):
        client.place_market_order("EUR_USD", "1", "1.0", "1.2", tag="fxbot", comment="c")
    assert len(calls) == 1


def test_open_trades_parsed_with_stop_and_tag():
    data = {"trades": [{
        "id": "77", "instrument": "USD_JPY", "currentUnits": "-12", "price": "151.200",
        "openTime": "2026-11-02T22:00:01.000000000Z",
        "stopLossOrder": {"id": "78", "price": "153.500"},
        "clientExtensions": {"tag": "fxbot", "comment": "carry 2026-11"},
    }, {
        "id": "80", "instrument": "EUR_USD", "currentUnits": "100", "price": "1.08",
        "openTime": "2026-11-02T22:00:01.000000000Z",
    }]}  # fmt: skip
    trades = make_client(lambda r: httpx.Response(200, json=data)).get_open_trades()
    jpy, manual = trades
    assert jpy.units < 0 and str(jpy.stop_loss_price) == "153.500" and jpy.tag == "fxbot"
    assert manual.tag is None and manual.stop_loss_price is None
