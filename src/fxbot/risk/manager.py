"""The risk manager: every live order must be approved here first.

Pure and deterministic. It knows nothing about strategies or the broker; it only sees the
account state, the proposed order and the limits, and says yes (with a size) or no (with reasons).

Limits are set by the owner (see docs/ARCHITECTURE.md §5). On 2026-11-23 the owner chose 2% risk
per position (the maximum allowed here) and lifted the 1-unit rollout cap. Code and agents never
change limits on their own.
"""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from fxbot.risk.sizing import position_units

#: Limits trigger AT the threshold; this absorbs float error (1 - 108/120 = 0.0999999...).
_EPS = 1e-9


class TradingStatus(StrEnum):
    OK = "ok"
    NO_NEW_ENTRIES = "no_new_entries"  # daily loss limit hit: keep positions, open nothing
    HALT_CLOSE_ALL = "halt_close_all"  # drawdown limit or kill switch: close everything, stop


@dataclass(frozen=True)
class RiskLimits:
    # Owner, 2026-12-03 (evening): cut to 1% x 6 before the first live run, to raise later
    # as results come in. Earlier the same day: 2% x 16, 32% total open risk, 2% daily loss.
    risk_per_trade: float = 0.01
    max_open_positions: int = 6
    max_total_open_risk: float = 0.06  # 6 positions x 1%
    max_daily_loss: float = 0.04
    max_drawdown: float = 0.15  # owner, 2026-12-03 (was 10%)
    #: Sanity caps against sizing bugs: they shrink a position, never grow it.
    max_units_per_trade: float = 10_000.0
    max_notional_multiple: float = 5.0  # one position's value <= 5x NAV
    max_spread_fraction_of_stop: float = 0.10
    max_price_age_seconds: float = 300.0

    def __post_init__(self) -> None:
        if not 0 < self.risk_per_trade <= 0.02:
            raise ValueError("risk_per_trade must be in (0, 2%]")
        if not 0 < self.max_drawdown <= 0.5 or not 0 < self.max_daily_loss <= self.max_drawdown:
            raise ValueError("loss limits must satisfy 0 < daily <= drawdown <= 50%")
        if self.max_units_per_trade <= 0 or self.max_open_positions < 1:
            raise ValueError("max_units_per_trade and max_open_positions must be positive")
        if not 0 < self.max_notional_multiple <= 10:
            raise ValueError("max_notional_multiple must be in (0, 10]")
        if not 0 < self.max_total_open_risk <= 0.35:
            raise ValueError("max_total_open_risk must be in (0, 35%]")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> RiskLimits:
        """Only MAX_UNITS_PER_TRADE is configurable at runtime (the owner's size dial)."""
        env = os.environ if env is None else env
        raw = env.get("MAX_UNITS_PER_TRADE")
        return cls(max_units_per_trade=float(raw)) if raw else cls()


@dataclass(frozen=True)
class AccountState:
    nav: float
    day_start_nav: float
    peak_nav: float
    open_positions: int
    open_risk: float  # account currency at risk to the stops of open positions
    kill_switch: bool = False


@dataclass(frozen=True)
class EntryIntent:
    instrument: str
    direction: int  # +1 long, -1 short
    entry_price: float  # current ask for longs, bid for shorts
    stop_price: float
    spread: float
    quote_to_account: float
    price_age_seconds: float
    tradeable: bool
    units_step: float = 1.0
    min_units: float = 1.0


@dataclass(frozen=True)
class Decision:
    approved: bool
    units: float
    reasons: tuple[str, ...]
    risk_amount: float = 0.0


def trading_status(state: AccountState, limits: RiskLimits) -> tuple[TradingStatus, str]:
    if state.kill_switch:
        return TradingStatus.HALT_CLOSE_ALL, "kill switch is on"
    if not (math.isfinite(state.nav) and state.nav > 0 and state.peak_nav > 0):
        return TradingStatus.HALT_CLOSE_ALL, f"invalid account state (NAV {state.nav})"
    drawdown = 1 - state.nav / state.peak_nav
    if drawdown >= limits.max_drawdown - _EPS:
        return TradingStatus.HALT_CLOSE_ALL, f"drawdown {drawdown:.1%} ≥ {limits.max_drawdown:.0%}"
    daily = 1 - state.nav / state.day_start_nav if state.day_start_nav > 0 else 0.0
    if daily >= limits.max_daily_loss - _EPS:
        return TradingStatus.NO_NEW_ENTRIES, f"daily loss {daily:.1%} ≥ {limits.max_daily_loss:.0%}"
    return TradingStatus.OK, ""


def size_position(intent: EntryIntent, nav: float, limits: RiskLimits) -> float:
    """Risk-based size, shrunk if needed to the units cap and the position-value cap."""
    value_per_unit = intent.entry_price * intent.quote_to_account
    cap = limits.max_units_per_trade
    if value_per_unit > 0 and math.isfinite(value_per_unit):
        cap = min(cap, limits.max_notional_multiple * nav / value_per_unit)
    return position_units(
        equity=nav,
        risk_fraction=limits.risk_per_trade,
        entry_price=intent.entry_price,
        stop_price=intent.stop_price,
        quote_to_account=intent.quote_to_account,
        max_units=cap,
        units_step=intent.units_step,
        min_units=intent.min_units,
    )


def check_entry(intent: EntryIntent, state: AccountState, limits: RiskLimits) -> Decision:
    """Approve (with a size) or reject a new position. Every failed check is reported."""
    reasons: list[str] = []
    status, why = trading_status(state, limits)
    if status is not TradingStatus.OK:
        reasons.append(f"trading not allowed: {why}")
    if state.open_positions >= limits.max_open_positions:
        reasons.append(
            f"already {state.open_positions} open positions (max {limits.max_open_positions})"
        )
    if not intent.tradeable:
        reasons.append("instrument not tradeable now")
    if intent.price_age_seconds > limits.max_price_age_seconds:
        reasons.append(f"price is stale ({intent.price_age_seconds:.0f}s old)")
    if intent.direction not in (1, -1):
        reasons.append("direction must be +1 or -1")
    values = (intent.entry_price, intent.stop_price, intent.spread, intent.quote_to_account)
    if not all(math.isfinite(v) for v in values) or intent.entry_price <= 0:
        reasons.append("invalid prices")
        return Decision(False, 0, tuple(reasons))
    stop_distance = intent.direction * (intent.entry_price - intent.stop_price)
    if stop_distance <= 0:
        reasons.append("stop-loss is missing or on the wrong side of the entry price")
    elif intent.spread > limits.max_spread_fraction_of_stop * stop_distance:
        reasons.append(
            f"spread {intent.spread:g} is more than {limits.max_spread_fraction_of_stop:.0%} "
            f"of the stop distance {stop_distance:g}"
        )
    units = 0.0
    if stop_distance > 0:
        units = size_position(intent, state.nav, limits)
        if units <= 0:
            reasons.append("risk budget is below the broker's minimum trade size")
    risk_amount = units * max(stop_distance, 0) * intent.quote_to_account
    if state.open_risk + risk_amount > limits.max_total_open_risk * state.nav:
        reasons.append(
            f"total open risk would be {(state.open_risk + risk_amount) / state.nav:.1%} "
            f"(max {limits.max_total_open_risk:.0%})"
        )
    if reasons:
        return Decision(False, 0, tuple(reasons))
    return Decision(True, units, (), risk_amount)
