"""OANDA v20 REST client: candles, pricing, account, and (guarded) order placement.

Orders are only possible on a client constructed with ``allow_orders=True``. The live runner
does that only after the risk manager approves, and never in a dry run. Order requests are
never retried automatically, so a network error can't open a duplicate position. The next run
reconciles against the account instead.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import httpx

from fxbot.broker.models import AccountSummary, Candle, OpenTrade, OrderResult, Price, Quote
from fxbot.config import Settings

log = logging.getLogger(__name__)

#: OANDA's maximum candles per request.
MAX_CANDLES_PER_REQUEST = 5000

_RETRY_STATUS = {429, 500, 502, 503, 504}


class OrdersDisabled(RuntimeError):
    """Raised when an order method is called on a client without ``allow_orders=True``."""


class OandaAPIError(RuntimeError):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"OANDA API error {status_code}: {message}")
        self.status_code = status_code


def _to_rfc3339(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("datetimes passed to the OANDA client must be timezone-aware")
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _parse_time(value: str) -> datetime:
    # OANDA returns nanosecond precision ("...00.000000000Z"); Python handles microseconds.
    head, _, frac = value.rstrip("Z").partition(".")
    micros = (frac + "000000")[:6] if frac else "000000"
    return datetime.strptime(f"{head}.{micros}", "%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=UTC)


def _parse_candle(raw: dict[str, Any]) -> Candle:
    return Candle(
        time=_parse_time(raw["time"]),
        volume=int(raw["volume"]),
        complete=bool(raw["complete"]),
        bid=Quote(**raw["bid"]),
        ask=Quote(**raw["ask"]),
    )


class OandaClient:
    def __init__(
        self,
        token: str,
        account_id: str,
        base_url: str,
        *,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 4,
        backoff_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 30.0,
        allow_orders: bool = False,
    ) -> None:
        self.account_id = account_id
        self.allow_orders = allow_orders
        self._max_retries = max_retries
        self._backoff = backoff_seconds
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=base_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept-Datetime-Format": "RFC3339",
                "Content-Type": "application/json",
            },
            timeout=timeout,
            transport=transport,
        )

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs: Any) -> OandaClient:
        token, account_id = settings.require_oanda_credentials()
        return cls(token, account_id, settings.oanda_rest_url, **kwargs)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> OandaClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------------ HTTP

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        attempt = 0
        while True:
            try:
                resp = self._http.get(path, params=params)
            except httpx.TransportError as exc:
                if attempt >= self._max_retries:
                    raise
                log.warning("OANDA transport error (%s), retrying", exc)
            else:
                if resp.status_code < 400:
                    return resp.json()
                if resp.status_code not in _RETRY_STATUS or attempt >= self._max_retries:
                    try:
                        message = resp.json().get("errorMessage", resp.text)
                    except ValueError:
                        message = resp.text
                    raise OandaAPIError(resp.status_code, message)
                log.warning("OANDA returned %s, retrying", resp.status_code)
            self._sleep(self._backoff * (2**attempt))
            attempt += 1

    def _write(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """POST/PUT without retries (a retried order could execute twice)."""
        if not self.allow_orders:
            raise OrdersDisabled("This client was created without allow_orders=True")
        resp = self._http.request(method, path, json=body)
        try:
            data = resp.json()
        except ValueError:
            data = {"errorMessage": resp.text}
        if resp.status_code >= 400:
            raise OandaAPIError(resp.status_code, data.get("errorMessage", resp.text))
        return data

    # --------------------------------------------------------------- Account

    def get_account_summary(self) -> AccountSummary:
        acct = self._get(f"/v3/accounts/{self.account_id}/summary")["account"]
        return AccountSummary(
            id=acct["id"],
            currency=acct["currency"],
            balance=acct["balance"],
            nav=acct["NAV"],
            unrealized_pl=acct["unrealizedPL"],
            margin_used=acct["marginUsed"],
            margin_available=acct["marginAvailable"],
            open_trade_count=acct["openTradeCount"],
            open_position_count=acct["openPositionCount"],
        )

    def get_instruments(self) -> list[dict[str, Any]]:
        """Raw metadata for every instrument this account can trade."""
        return self._get(f"/v3/accounts/{self.account_id}/instruments")["instruments"]

    # ---------------------------------------------------------------- Trades

    def get_open_trades(self) -> list[OpenTrade]:
        data = self._get(f"/v3/accounts/{self.account_id}/openTrades")
        out = []
        for t in data.get("trades", []):
            ext = t.get("clientExtensions") or {}
            sl = t.get("stopLossOrder") or {}
            out.append(
                OpenTrade(
                    id=t["id"],
                    instrument=t["instrument"],
                    units=t["currentUnits"],
                    price=t["price"],
                    open_time=_parse_time(t["openTime"]),
                    stop_loss_price=sl.get("price"),
                    tag=ext.get("tag"),
                    comment=ext.get("comment"),
                )
            )
        return out

    def place_market_order(
        self,
        instrument: str,
        units: str,
        stop_loss_price: str,
        price_bound: str,
        *,
        tag: str,
        comment: str,
    ) -> OrderResult:
        """Market order (fill-or-kill) with a stop-loss attached on fill.

        ``units`` is signed (negative = short) and, like the prices, already formatted to the
        instrument's precision. ``price_bound`` is the worst acceptable fill price.
        """
        body = {
            "order": {
                "type": "MARKET",
                "instrument": instrument,
                "units": units,
                "timeInForce": "FOK",
                "positionFill": "DEFAULT",
                "priceBound": price_bound,
                "stopLossOnFill": {"price": stop_loss_price, "timeInForce": "GTC"},
                "tradeClientExtensions": {"tag": tag, "comment": comment},
            }
        }
        data = self._write("POST", f"/v3/accounts/{self.account_id}/orders", body)
        fill = data.get("orderFillTransaction")
        if fill and fill.get("tradeOpened"):
            opened = fill["tradeOpened"]
            return OrderResult(
                filled=True, trade_id=opened["tradeID"], units=opened["units"],
                price=opened.get("price", fill.get("price")),
            )  # fmt: skip
        cancel = data.get("orderCancelTransaction") or {}
        return OrderResult(filled=False, reason=cancel.get("reason", "UNKNOWN"))

    def close_trade(self, trade_id: str) -> OrderResult:
        data = self._write(
            "PUT", f"/v3/accounts/{self.account_id}/trades/{trade_id}/close", {"units": "ALL"}
        )
        fill = data.get("orderFillTransaction")
        if fill:
            return OrderResult(filled=True, trade_id=trade_id, price=fill.get("price"))
        cancel = data.get("orderCancelTransaction") or {}
        return OrderResult(filled=False, trade_id=trade_id, reason=cancel.get("reason"))

    # --------------------------------------------------------------- Pricing

    def get_prices(self, instruments: list[str]) -> list[Price]:
        data = self._get(
            f"/v3/accounts/{self.account_id}/pricing",
            params={"instruments": ",".join(instruments)},
        )
        return [
            Price(
                instrument=p["instrument"],
                time=_parse_time(p["time"]),
                bid=p["bids"][0]["price"],
                ask=p["asks"][0]["price"],
                tradeable=p.get("tradeable", False),
            )
            for p in data["prices"]
        ]

    # --------------------------------------------------------------- Candles

    def get_candles(
        self,
        instrument: str,
        granularity: str,
        *,
        start: datetime,
        count: int = MAX_CANDLES_PER_REQUEST,
        include_first: bool = True,
    ) -> list[Candle]:
        """One request: up to ``count`` bid/ask candles starting at ``start``."""
        if not 1 <= count <= MAX_CANDLES_PER_REQUEST:
            raise ValueError(f"count must be between 1 and {MAX_CANDLES_PER_REQUEST}")
        data = self._get(
            f"/v3/instruments/{instrument}/candles",
            params={
                "price": "BA",
                "granularity": granularity,
                "from": _to_rfc3339(start),
                "count": count,
                "includeFirst": str(include_first).lower(),
            },
        )
        return [_parse_candle(c) for c in data.get("candles", [])]

    def iter_candles(
        self,
        instrument: str,
        granularity: str,
        *,
        start: datetime,
        end: datetime | None = None,
        page_size: int = MAX_CANDLES_PER_REQUEST,
    ) -> Iterator[Candle]:
        """Page through candles from ``start`` up to (excluding) ``end``.

        Only complete candles are yielded; the still-forming latest bar is skipped.

        Paging stops on an empty page or once the still-forming bar is reached. Page
        length can't be used for this: with ``includeFirst=false`` OANDA returns
        ``count - 1`` candles, so a short page doesn't mean the data has run out.
        """
        cursor, include_first = start, True
        while True:
            page = self.get_candles(
                instrument, granularity, start=cursor, count=page_size, include_first=include_first
            )
            if not page:
                return
            for candle in page:
                if end is not None and candle.time >= end:
                    return
                if candle.complete:
                    yield candle
            if not page[-1].complete or page[-1].time <= cursor and not include_first:
                return
            cursor, include_first = page[-1].time, False
