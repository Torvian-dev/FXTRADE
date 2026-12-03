"""Authenticated Coinbase Advanced Trade client (balances, prices, guarded orders).

Auth: a Coinbase Developer Platform (CDP) API key. Each request carries a short-lived JWT
signed with the key's private key (ECDSA -> ES256, or Ed25519 -> EdDSA). Create the key with
**View and Trade permissions only** (never Transfer), ideally scoped to a dedicated portfolio.

Like the OANDA client: order methods refuse to run unless the client was created with
``allow_orders=True``, and order requests are never retried automatically (a retry could
double an order). The live runner reconciles on its next run instead.
"""

from __future__ import annotations

import base64
import secrets
import time
from decimal import Decimal
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fxbot.broker.oanda import OrdersDisabled

HOST = "api.coinbase.com"
API = "/api/v3/brokerage"


class CoinbaseAPIError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"Coinbase API error {status}: {message}")
        self.status = status


def _load_key(private_key: str) -> tuple[Any, str]:
    """Return (key object, JWT algorithm) for an ECDSA PEM or a base64 Ed25519 key."""
    text = private_key.strip().replace("\\n", "\n")
    if "BEGIN" in text:
        return serialization.load_pem_private_key(text.encode(), password=None), "ES256"
    raw = base64.b64decode(text)
    return Ed25519PrivateKey.from_private_bytes(raw[:32]), "EdDSA"


class CoinbaseTrade:
    def __init__(
        self,
        key_name: str,
        private_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        allow_orders: bool = False,
        clock=time.time,
    ) -> None:
        self.key_name = key_name
        self._key, self._alg = _load_key(private_key)
        self.allow_orders = allow_orders
        self._clock = clock
        self._http = httpx.Client(base_url=f"https://{HOST}", timeout=30, transport=transport)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> CoinbaseTrade:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---------------------------------------------------------------- auth + HTTP

    def _jwt(self, method: str, path: str) -> str:
        now = int(self._clock())
        claims = {"sub": self.key_name, "iss": "cdp", "nbf": now, "exp": now + 120,
                  "uri": f"{method} {HOST}{path}"}  # fmt: skip
        headers = {"kid": self.key_name, "nonce": secrets.token_hex(16)}
        return jwt.encode(claims, self._key, algorithm=self._alg, headers=headers)

    def _request(self, method: str, path: str, *, params=None, body=None, retry: bool = True):
        attempts = 3 if retry else 1
        for attempt in range(attempts):
            headers = {"Authorization": f"Bearer {self._jwt(method, path)}"}
            resp = self._http.request(method, path, params=params, json=body, headers=headers)
            if resp.status_code < 400:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                time.sleep(2**attempt)
                continue
            raise CoinbaseAPIError(resp.status_code, resp.text[:300])
        raise AssertionError("unreachable")

    def _write(self, path: str, body: dict) -> dict:
        if not self.allow_orders:
            raise OrdersDisabled("This client was created without allow_orders=True")
        return self._request("POST", path, body=body, retry=False)

    # -------------------------------------------------------------------- reads

    def balances(self) -> dict[str, Decimal]:
        """Currency -> total balance (available + on hold, e.g. coins reserved by stop orders)."""
        out: dict[str, Decimal] = {}
        cursor = None
        while True:
            params = {"limit": 250, **({"cursor": cursor} if cursor else {})}
            data = self._request("GET", f"{API}/accounts", params=params)
            for a in data.get("accounts", []):
                total = Decimal(a["available_balance"]["value"]) + Decimal(
                    (a.get("hold") or {}).get("value", "0")
                )
                out[a["currency"]] = out.get(a["currency"], Decimal(0)) + total
            if not data.get("has_next"):
                return out
            cursor = data.get("cursor")

    def available(self, currency: str) -> Decimal:
        """Spendable balance of one currency (excludes holds)."""
        cursor, total = None, Decimal(0)
        while True:
            params = {"limit": 250, **({"cursor": cursor} if cursor else {})}
            data = self._request("GET", f"{API}/accounts", params=params)
            for a in data.get("accounts", []):
                if a["currency"] == currency:
                    total += Decimal(a["available_balance"]["value"])
            if not data.get("has_next"):
                return total
            cursor = data.get("cursor")

    def best_bid_ask(self, product_ids: list[str]) -> dict[str, tuple[Decimal, Decimal, str]]:
        params = [("product_ids", p) for p in product_ids]
        data = self._request("GET", f"{API}/best_bid_ask", params=params)
        out = {}
        for book in data.get("pricebooks", []):
            if book.get("bids") and book.get("asks"):
                out[book["product_id"]] = (
                    Decimal(book["bids"][0]["price"]),
                    Decimal(book["asks"][0]["price"]),
                    book.get("time", ""),
                )
        return out

    def product(self, product_id: str) -> dict:
        return self._request("GET", f"{API}/products/{product_id}")

    def order(self, order_id: str) -> dict:
        """status (OPEN/FILLED/CANCELLED/EXPIRED/FAILED/PENDING), filled_size, average price."""
        return self._request("GET", f"{API}/orders/historical/{order_id}")["order"]

    # ------------------------------------------------------------------- orders

    def _place(self, product_id: str, side: str, config: dict, client_order_id: str) -> str:
        data = self._write(f"{API}/orders", {
            "client_order_id": client_order_id, "product_id": product_id, "side": side,
            "order_configuration": config,
        })  # fmt: skip
        if not data.get("success"):
            err = data.get("error_response") or {}
            raise CoinbaseAPIError(200, f"{err.get('error')}: {err.get('message')}")
        return data["success_response"]["order_id"]

    def market_buy(self, product_id: str, quote_size: str, client_order_id: str) -> str:
        """Spend ``quote_size`` GBP at market (immediate-or-cancel)."""
        cfg = {"market_market_ioc": {"quote_size": quote_size}}
        return self._place(product_id, "BUY", cfg, client_order_id)

    def market_sell(self, product_id: str, base_size: str, client_order_id: str) -> str:
        cfg = {"market_market_ioc": {"base_size": base_size}}
        return self._place(product_id, "SELL", cfg, client_order_id)

    def stop_limit_sell(
        self, product_id: str, base_size: str, stop_price: str, limit_price: str,
        client_order_id: str,
    ) -> str:  # fmt: skip
        """Resting stop-loss: once price trades at or below ``stop_price``, sell down to
        ``limit_price``. Good until cancelled."""
        cfg = {"stop_limit_stop_limit_gtc": {
            "base_size": base_size, "limit_price": limit_price, "stop_price": stop_price,
            "stop_direction": "STOP_DIRECTION_STOP_DOWN",
        }}  # fmt: skip
        return self._place(product_id, "SELL", cfg, client_order_id)

    def cancel(self, order_ids: list[str]) -> dict[str, bool]:
        data = self._write(f"{API}/orders/batch_cancel", {"order_ids": order_ids})
        return {r["order_id"]: bool(r.get("success")) for r in data.get("results", [])}
