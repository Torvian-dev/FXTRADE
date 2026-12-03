"""Broker-agnostic data models used by the rest of the system."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class Quote(BaseModel):
    """OHLC for one side of the book (bid or ask)."""

    model_config = ConfigDict(frozen=True)

    o: Decimal
    h: Decimal
    l: Decimal  # noqa: E741 (matches OANDA's field name)
    c: Decimal


class Candle(BaseModel):
    model_config = ConfigDict(frozen=True)

    time: datetime  # candle open time, UTC
    volume: int
    complete: bool
    bid: Quote
    ask: Quote


class Price(BaseModel):
    """Current top-of-book price for an instrument."""

    model_config = ConfigDict(frozen=True)

    instrument: str
    time: datetime
    bid: Decimal
    ask: Decimal
    tradeable: bool

    @property
    def spread(self) -> Decimal:
        return self.ask - self.bid


class OpenTrade(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    instrument: str
    units: Decimal  # signed: negative = short
    price: Decimal
    open_time: datetime
    stop_loss_price: Decimal | None = None
    tag: str | None = None
    comment: str | None = None


class OrderResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    filled: bool
    trade_id: str | None = None
    units: Decimal | None = None
    price: Decimal | None = None
    reason: str | None = None  # e.g. why OANDA cancelled the order


class AccountSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    currency: str
    balance: Decimal
    nav: Decimal
    unrealized_pl: Decimal
    margin_used: Decimal
    margin_available: Decimal
    open_trade_count: int
    open_position_count: int
