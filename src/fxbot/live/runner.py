"""The daily live run: reconcile, enforce risk limits, and rebalance carry once a month.

Run it once a day after the New York close (~22:15 UTC). Stops live at OANDA, so positions stay
protected between runs. A run:

1. Reads the account, the bot's open trades (tagged ``fxbot``), prices, specs and financing rates.
2. Updates the risk state (peak NAV, day-start NAV) and checks the trading status:
   - kill switch or max drawdown → close every bot trade and stop;
   - daily loss limit → open nothing new today.
3. On the first run of a new month (or when forced), rebalances: closes trades whose target
   changed, closes trades whose size is now less than half or more than double the size the
   current risk settings call for (so they're reopened at the right size), then opens missing
   positions. Each new position needs the risk manager's approval and carries a stop.

``dry_run=True`` computes and reports everything but sends no orders and saves no state.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Any

from fxbot.data import candles_to_frame
from fxbot.instruments import Instrument, InstrumentSpec, conversion_rate
from fxbot.live.carry import combined_targets, financing_rates
from fxbot.live.state import BotState, load_state, roll_forward, save_state
from fxbot.risk import (
    AccountState,
    EntryIntent,
    RiskLimits,
    TradingStatus,
    check_entry,
    size_position,
    trading_status,
)
from fxbot.strategy.trend import mid, wilder_atr
from fxbot.universe import FX_USD_PAIRS_V1

TAG = "fxbot"
ATR_PERIOD = 20
ATR_MULT = 3.0
PRICE_BOUND = 0.002  # worst acceptable fill: 0.2% beyond the current price
#: Rejections that may clear by tomorrow (market closed, stale quote, wide spread). If any
#: happen during a rebalance, the month isn't marked done, so the next run retries the missing
#: positions. Positions already held are kept, so a retry never duplicates them.
TRANSIENT = ("not tradeable", "stale", "spread")
#: Sanity cap: skip a new position if it would take margin used above this share of NAV, so
#: OANDA never rejects orders for margin or comes near a margin closeout.
MAX_MARGIN_FRACTION = 0.90


@dataclass
class RunReport:
    dry_run: bool
    time: str
    nav: float = 0.0
    status: str = ""
    status_reason: str = ""
    rebalance: bool = False
    actions: list[dict[str, Any]] = field(default_factory=list)
    #: Per-position snapshot and "if rebalanced today" targets, for monitoring only.
    positions: list[dict[str, Any]] = field(default_factory=list)
    carry_now: dict[str, list[str]] = field(default_factory=dict)
    snapshot_error: str = ""

    def lines(self) -> list[str]:
        head = "DRY RUN (no orders sent)" if self.dry_run else "LIVE RUN"
        out = [
            f"{head} at {self.time}",
            f"NAV {self.nav:,.2f}. Status: {self.status}"
            + (f" ({self.status_reason})" if self.status_reason else ""),
            f"Rebalance this run: {'yes' if self.rebalance else 'no'}",
        ]
        for a in self.actions:
            detail = ", ".join(
                f"{k}={v}" for k, v in a.items() if k not in ("action", "instrument")
            )
            out.append(f"  {a['action']:<10} {a.get('instrument', ''):<8} {detail}")
        if not self.actions:
            out.append("  (no actions)")
        if self.positions:
            out.append("Positions:")
            out.append(
                f"  {'Pair':<8} {'Side':<5} {'Units':>6} {'Entry':>10} {'Now':>10} "
                f"{'P/L £':>7} {'Stop':>10} {'To stop':>8} {'ATRs':>5} {'Fin £/day':>9}"
            )
            for p in self.positions:
                out.append(
                    f"  {p['instrument']:<8} {p['side']:<5} {p['units']:>6} {p['entry']:>10} "
                    f"{p['now']:>10} {p['pl_gbp']:>+7.2f} {p['stop']:>10} "
                    f"{p['to_stop_pct']:>7.2f}% {p['to_stop_atr']:>5.1f} "
                    f"{p['financing_gbp_day']:>+9.4f}"
                )
        if self.carry_now:
            out.append(f"If rebalanced today: long {self.carry_now.get('long')}, "
                       f"short {self.carry_now.get('short')}")  # fmt: skip
            changes = self.carry_now.get("would_close") or []
            if changes:
                out.append(f"  Would close at next rebalance: {changes}")
        if self.snapshot_error:
            out.append(f"(position snapshot unavailable: {self.snapshot_error})")
        return out


def _fmt(value: float | Decimal, places: int, rounding: str | None = None) -> str:
    q = Decimal(1).scaleb(-places)
    d = Decimal(str(value))
    return str(d.quantize(q, rounding=rounding) if rounding else d.quantize(q))


def _atr(client, pair: str, now: datetime) -> float:
    frame = candles_to_frame(client.iter_candles(pair, "D", start=now - timedelta(days=90)))
    if len(frame) < ATR_PERIOD + 1:
        return math.nan
    return float(wilder_atr(mid(frame, "h"), mid(frame, "l"), mid(frame, "c"), ATR_PERIOD).iloc[-1])


def run_daily(
    client,
    *,
    state_path: Path,
    log_path: Path,
    limits: RiskLimits,
    now: datetime | None = None,
    dry_run: bool = True,
    pairs: tuple[str, ...] = FX_USD_PAIRS_V1,
    n_long: int = 4,
    n_short: int = 4,
    force_rebalance: bool = False,
) -> RunReport:
    now = now or datetime.now(UTC)
    report = RunReport(dry_run=dry_run, time=now.isoformat(timespec="seconds"))

    raw_instruments = client.get_instruments()
    specs = {r["name"]: InstrumentSpec.from_oanda(r) for r in raw_instruments}
    account = client.get_account_summary()
    nav = float(account.nav)
    report.nav = nav
    state = roll_forward(load_state(state_path), nav, now.date().isoformat())

    bot_trades = [t for t in client.get_open_trades() if t.tag == TAG]
    cross_pairs = sorted(
        r["name"] for r in raw_instruments
        if r.get("type") == "CURRENCY" and "USD" not in r["name"].split("_")
    )  # fmt: skip
    all_pairs = list(pairs) + cross_pairs
    prices = {p.instrument: p for p in client.get_prices(all_pairs)}

    def targets_now(eligible: set[str]) -> dict[str, int]:
        return combined_targets(
            financing_rates(raw_instruments), pairs, cross_pairs, n_long=n_long,
            n_short=n_short, max_positions=limits.max_open_positions, eligible=eligible,
        )  # fmt: skip

    mids = {k: float(p.bid + p.ask) / 2 for k, p in prices.items()}

    def fx(pair: str) -> float:
        return conversion_rate(Instrument(pair).quote, account.currency, mids)

    def open_risk(trades) -> float:
        total = 0.0
        for t in trades:
            p, units = prices.get(t.instrument), float(t.units)
            if p is None or t.stop_loss_price is None:
                continue
            direction = 1 if units > 0 else -1
            mark = float(p.bid) if direction > 0 else float(p.ask)
            dist = max(0.0, direction * (mark - float(t.stop_loss_price)))
            total += dist * abs(units) * fx(t.instrument)
        return total

    acct_state = AccountState(
        nav=nav,
        day_start_nav=state.day_start_nav or nav,
        peak_nav=state.peak_nav or nav,
        open_positions=len(bot_trades),
        open_risk=open_risk(bot_trades),
        kill_switch=state.kill_switch,
    )
    status, why = trading_status(acct_state, limits)
    report.status, report.status_reason = status.value, why

    # Monitoring snapshot. Never allowed to break the risk checks or orders below.
    try:
        rates = financing_rates(raw_instruments)
        for t in bot_trades:
            p, units = prices.get(t.instrument), float(t.units)
            if p is None:
                continue
            direction = 1 if units > 0 else -1
            mark = float(p.bid) if direction > 0 else float(p.ask)
            rate_fx = fx(t.instrument)
            stop = float(t.stop_loss_price) if t.stop_loss_price is not None else math.nan
            atr = _atr(client, t.instrument, now)
            long_rate, short_rate = rates.get(t.instrument, (0.0, 0.0))
            annual = long_rate if direction > 0 else short_rate
            report.positions.append({
                "instrument": t.instrument, "side": "LONG" if direction > 0 else "SHORT",
                "units": abs(int(units)), "entry": str(t.price), "now": f"{mark:g}",
                "pl_gbp": direction * (mark - float(t.price)) * abs(units) * rate_fx,
                "stop": str(t.stop_loss_price),
                "to_stop_pct": abs(mark - stop) / mark * 100 if math.isfinite(stop) else math.nan,
                "to_stop_atr": abs(mark - stop) / atr if atr and math.isfinite(atr) else math.nan,
                "financing_gbp_day": annual * abs(units) * mark * rate_fx / 365,
            })  # fmt: skip
        live_targets = targets_now({k for k, p in prices.items() if p.tradeable})
        report.carry_now = {
            "long": [k for k, v in live_targets.items() if v > 0],
            "short": [k for k, v in live_targets.items() if v < 0],
            "would_close": [
                t.instrument for t in bot_trades
                if live_targets.get(t.instrument, 0) != (1 if float(t.units) > 0 else -1)
            ],
        }  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - monitoring only
        report.snapshot_error = str(exc)[:200]

    def close(trade, reason: str) -> None:
        action = {"action": "close", "instrument": trade.instrument, "trade_id": trade.id,
                  "units": str(trade.units), "reason": reason}  # fmt: skip
        if not dry_run:
            result = client.close_trade(trade.id)
            action["result"] = "filled" if result.filled else f"not filled: {result.reason}"
        report.actions.append(action)

    if status is TradingStatus.HALT_CLOSE_ALL:
        for t in bot_trades:
            close(t, why)
        if not state.kill_switch:
            state = replace(state, kill_switch=True, kill_reason=why)
        return _finish(report, state, state_path, log_path, dry_run)

    month = now.strftime("%Y-%m")
    report.rebalance = force_rebalance or state.last_rebalance_month != month
    if not report.rebalance:
        return _finish(report, state, state_path, log_path, dry_run)

    tradeable = {k for k, p in prices.items() if p.tradeable}
    if len(tradeable) < len(all_pairs) / 2:
        # Market closed (weekend/holiday): don't rebalance against a frozen market.
        report.rebalance = False
        reason = f"only {len(tradeable)}/{len(all_pairs)} pairs tradeable"
        report.actions.append({"action": "defer", "instrument": "", "reason": reason})
        return _finish(report, state, state_path, log_path, dry_run)
    targets = targets_now(tradeable)
    report.actions.append({"action": "targets", "instrument": "",
                           "long": [p for p, v in targets.items() if v > 0],
                           "short": [p for p, v in targets.items() if v < 0]})  # fmt: skip

    atr_cache: dict[str, float] = {}

    def plan(pair: str, target: int) -> tuple[EntryIntent, str, float]:
        p, spec = prices[pair], specs[pair]
        entry = float(p.ask) if target > 0 else float(p.bid)
        if pair not in atr_cache:
            atr_cache[pair] = _atr(client, pair, now)
        atr = atr_cache[pair]
        stop = entry - target * ATR_MULT * atr if math.isfinite(atr) else math.nan
        # Round the stop TOWARDS the entry (tighter), so real risk never exceeds the plan.
        tighter = ROUND_CEILING if target > 0 else ROUND_FLOOR
        stop_str = _fmt(stop, spec.display_precision, tighter) if math.isfinite(stop) else "nan"
        intent = EntryIntent(
            instrument=pair, direction=target, entry_price=entry,
            stop_price=float(stop_str), spread=float(p.ask - p.bid), quote_to_account=fx(pair),
            price_age_seconds=(now - p.time).total_seconds(), tradeable=p.tradeable,
            units_step=spec.units_step, min_units=spec.min_units,
        )  # fmt: skip
        return intent, stop_str, entry

    remaining = []
    for t in bot_trades:
        direction = 1 if float(t.units) > 0 else -1
        if targets.get(t.instrument, 0) != direction:
            close(t, f"target is now {targets.get(t.instrument, 0)}")
            continue
        intent, _, _ = plan(t.instrument, direction)
        wanted = size_position(intent, nav, limits) if math.isfinite(intent.stop_price) else 0
        held_units = abs(float(t.units))
        # Only resize when entries are allowed, or the position couldn't be reopened.
        resizable = status is TradingStatus.OK and wanted > 0
        if resizable and not 0.5 * wanted <= held_units <= 2 * wanted:
            close(t, f"resize: holding {held_units:g} units, risk settings call for {wanted:g}")
        else:
            remaining.append(t)
    held = {t.instrument for t in remaining}
    acct_state = replace(acct_state, open_positions=len(remaining), open_risk=open_risk(remaining))

    retry = False
    margin_used = float(account.margin_used)
    if status is TradingStatus.NO_NEW_ENTRIES:
        report.actions.append({"action": "skip", "instrument": "", "reason": why})
        retry = True
    else:
        for pair, target in targets.items():
            if target == 0 or pair in held:
                continue
            spec = specs[pair]
            intent, stop_str, entry = plan(pair, target)
            decision = check_entry(intent, acct_state, limits)
            new_margin = decision.units * entry * intent.quote_to_account * spec.margin_rate
            if decision.approved and margin_used + new_margin > MAX_MARGIN_FRACTION * nav:
                decision = replace(decision, approved=False, units=0, reasons=(
                    f"margin would reach {(margin_used + new_margin) / nav:.0%} of NAV "
                    f"(max {MAX_MARGIN_FRACTION:.0%})",))  # fmt: skip
            action = {"action": "open" if decision.approved else "reject", "instrument": pair,
                      "direction": "LONG" if target > 0 else "SHORT", "entry": entry,
                      "stop": stop_str}  # fmt: skip
            if not decision.approved:
                action["reasons"] = "; ".join(decision.reasons)
                retry |= any(t in r for r in decision.reasons for t in TRANSIENT)
                report.actions.append(action)
                continue
            units = _fmt(target * decision.units, spec.units_precision)
            bound = entry * (1 + target * PRICE_BOUND)
            bound_str = _fmt(
                bound, spec.display_precision, ROUND_CEILING if target > 0 else ROUND_FLOOR
            )
            action.update(units=units, risk=round(decision.risk_amount, 4), price_bound=bound_str)
            if not dry_run:
                result = client.place_market_order(
                    pair, units, stop_str, bound_str, tag=TAG, comment=f"carry {month}"
                )
                action["result"] = (
                    f"filled {result.units} @ {result.price} (trade {result.trade_id})"
                    if result.filled else f"not filled: {result.reason}"
                )  # fmt: skip
                retry |= not result.filled
                if result.filled:
                    margin_used += new_margin
                    acct_state = replace(
                        acct_state,
                        open_positions=acct_state.open_positions + 1,
                        open_risk=acct_state.open_risk + decision.risk_amount,
                    )
            report.actions.append(action)
    if retry:
        # Clear the marker so the next run rebalances again (also after a forced mid-month run).
        state = replace(state, last_rebalance_month=None)
        report.actions.append(
            {"action": "retry", "instrument": "", "reason": "some entries failed; retry next run"}
        )
    else:
        state = replace(state, last_rebalance_month=month)
    return _finish(report, state, state_path, log_path, dry_run)


def _finish(
    report: RunReport, state: BotState, state_path: Path, log_path: Path, dry_run: bool
) -> RunReport:
    if not dry_run:
        save_state(state, state_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as f:
        f.write(json.dumps({"time": report.time, "dry_run": dry_run, "nav": report.nav,
                            "status": report.status, "reason": report.status_reason,
                            "rebalance": report.rebalance, "actions": report.actions,
                            "positions": report.positions, "carry_now": report.carry_now},
                           default=str) + "\n")  # fmt: skip
    return report
