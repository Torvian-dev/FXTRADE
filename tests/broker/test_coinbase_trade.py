import base64
import json

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fxbot.broker import OrdersDisabled
from fxbot.broker.coinbase_trade import CoinbaseAPIError, CoinbaseTrade

KEY_NAME = "organizations/org-1/apiKeys/key-1"
EC_KEY = ec.generate_private_key(ec.SECP256R1())
EC_PEM = EC_KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.TraditionalOpenSSL,
    serialization.NoEncryption(),
).decode()


def client(handler, **kw):
    return CoinbaseTrade(KEY_NAME, EC_PEM, transport=httpx.MockTransport(handler), **kw)


def test_jwt_is_signed_and_scoped_to_the_request():
    seen = []

    def handler(r):
        seen.append(r)
        return httpx.Response(200, json={"accounts": [], "has_next": False})

    client(handler, clock=lambda: 1_700_000_000).balances()
    token = seen[0].headers["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(
        token,
        EC_KEY.public_key(),
        algorithms=["ES256"],
        options={"verify_exp": False, "verify_nbf": False},
    )
    assert claims["sub"] == KEY_NAME and claims["iss"] == "cdp"
    assert claims["uri"] == "GET api.coinbase.com/api/v3/brokerage/accounts"
    assert claims["exp"] - claims["nbf"] == 120
    assert jwt.get_unverified_header(token)["kid"] == KEY_NAME


def test_pem_with_escaped_newlines_and_ed25519_keys_load():
    escaped = EC_PEM.replace("\n", "\\n")  # how keys often look when pasted into a secret
    CoinbaseTrade(KEY_NAME, escaped)
    ed = Ed25519PrivateKey.generate()
    raw = ed.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    pub = ed.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    c = CoinbaseTrade(KEY_NAME, base64.b64encode(raw + pub).decode())
    token = c._jwt("GET", "/x")
    assert (
        jwt.decode(
            token,
            ed.public_key(),
            algorithms=["EdDSA"],
            options={"verify_exp": False, "verify_nbf": False},
        )["uri"]
        == "GET api.coinbase.com/x"
    )  # noqa: E501


def test_balances_include_holds_and_paginate():
    pages = [
        {
            "accounts": [
                {"currency": "GBP", "available_balance": {"value": "80"}, "hold": {"value": "0"}}
            ],
            "has_next": True,
            "cursor": "c1",
        },
        {
            "accounts": [
                {
                    "currency": "BTC",
                    "available_balance": {"value": "0.001"},
                    "hold": {"value": "0.002"},
                }
            ],
            "has_next": False,
        },
    ]
    calls = []

    def handler(r):
        calls.append(r)
        return httpx.Response(200, json=pages[len(calls) - 1])

    b = client(handler).balances()
    assert str(b["GBP"]) == "80" and str(b["BTC"]) == "0.003"
    assert calls[1].url.params["cursor"] == "c1"


def test_orders_refused_unless_allowed():
    calls = []
    c = client(lambda r: calls.append(r) or httpx.Response(200, json={}))
    with pytest.raises(OrdersDisabled):
        c.market_buy("BTC-GBP", "10.00", "id")
    with pytest.raises(OrdersDisabled):
        c.cancel(["x"])
    assert calls == []


def test_order_payloads():
    bodies = []

    def handler(r):
        bodies.append(json.loads(r.content))
        return httpx.Response(200, json={"success": True, "success_response": {"order_id": "o1"}})

    c = client(handler, allow_orders=True)
    assert c.market_buy("BTC-GBP", "10.00", "b1") == "o1"
    c.stop_limit_sell("BTC-GBP", "0.0002", "40000.00", "38800.00", "s1")
    buy, stop = bodies
    assert buy == {
        "client_order_id": "b1",
        "product_id": "BTC-GBP",
        "side": "BUY",
        "order_configuration": {"market_market_ioc": {"quote_size": "10.00"}},
    }
    cfg = stop["order_configuration"]["stop_limit_stop_limit_gtc"]
    assert stop["side"] == "SELL" and cfg["stop_direction"] == "STOP_DIRECTION_STOP_DOWN"
    assert (cfg["base_size"], cfg["stop_price"], cfg["limit_price"]) == (
        "0.0002",
        "40000.00",
        "38800.00",
    )


def test_rejected_order_raises_and_is_not_retried():
    calls = []

    def handler(r):
        calls.append(r)
        return httpx.Response(
            200,
            json={
                "success": False,
                "error_response": {"error": "INSUFFICIENT_FUND", "message": "Insufficient balance"},
            },
        )

    with pytest.raises(CoinbaseAPIError, match="INSUFFICIENT_FUND"):
        client(handler, allow_orders=True).market_buy("BTC-GBP", "1000", "b1")
    assert len(calls) == 1
