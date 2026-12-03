"""Daily live run for crypto: long-only Turtle 55 on Coinbase GBP markets (spot, no leverage).

Owner decision (2026-11-24): run CR-TURTLE55 live although it failed its pre-registered test on
drawdown (docs/results/2026-11-24-crypto-results.md), with 2% risk per trade and a 50% drawdown
halt. Run once a day shortly after the 00:00 UTC daily close (a backup run is harmless).

Each run:
1. Reads balances, prices and product rules; values the account (GBP + the bot's coins) in GBP.
2. Reconciles the positions it manages: stop orders that filled -> position closed; coins no
   longer held -> dropped; cancelled stops -> replaced below.
3. Risk status: 50% drawdown or kill switch -> cancel stops, sell everything, stop.
   10% daily loss -> no new entries today.
4. Held coins: raise the stop to the 20-day low when it rises (replacing the stop order at
   Coinbase); sell at market if the last close is already at or below it.
5. New entries: coins whose last daily close broke above the prior 55-day high while above
   their 200-day EMA. Sized to risk 2% to a 2xATR(20) stop, capped by available cash (spot),
   bought at market, then protected at once with a stop-limit sell at Coinbase.

State is saved after every order, so a crash mid-run can't make the next run buy twice. Coins
the bot didn't buy are never touched, and the bot won't buy a coin you already hold.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Any

from fxbot.live.crypto_state import (
    CryptoPosition,
    CryptoState,
    load_crypto_state,
    save_crypto_state,
)
from fxbot.research.crypto import COINS, FEE
from fxbot.risk import (
    AccountState,
    EntryIntent,
    RiskLimits,
    TradingStatus,
    check_entry,
    trading_status,
)
from fxbot.strategy import Direction, build_strategy

#: Owner's crypto risk settings (2026-11-24). Position value <= 1x NAV (spot).
CRYPTO_LIMITS = RiskLimits(
    risk_per_trade=0.02,
    max_open_positions=len(COINS),
    max_total_open_risk=0.20,
    max_daily_loss=0.10,
    max_drawdown=0.50,
    max_units_per_trade=1e12,  # coins like SHIB trade in millions of units
    max_notional_multiple=1.0,
    max_spread_fraction_of_stop=0.10,
    max_price_age_seconds=300,
)
STOP_LIMIT_GAP = Decimal("0.03")  # stop-limit sells down to 3% below the stop, to help it fill
CASH_BUFFER = Decimal("0.995")  # keep 0.5% of cash back for rounding and fees
DUST = Decimal("0.5")  # a position is gone if less than half of it is still held


@dataclass
class CryptoReport:
    dry_run: bool
    time: str
    nav: float = 0.0
    status: str = ""
    status_reason: str = ""
    actions: list[dict[str, Any]] = field(default_factory=list)
    errors: int = 0  # anything that needs attention (e.g. a stop order failed to place)

    def lines(self) -> list[str]:
        head = "DRY RUN (no orders sent)" if self.dry_run else "LIVE RUN"
        out = [f"{head} at {self.time}",
               f"Portfolio value £{self.nav:,.2f}. Status: {self.status}"
               + (f" ({self.status_reason})" if self.status_reason else "")]  # fmt: skip
        for a in self.actions:
            detail = ", ".join(f"{k}={v}" for k, v in a.items() if k not in ("action", "coin"))
            out.append(f"  {a['action']:<12} {a.get('coin', ''):<5} {detail}")
        if not self.actions:
            out.append("  (no actions)")
        if self.errors:
            out.append(f"ATTENTION: {self.errors} problem(s) above; the next run retries.")
        return out


def _floor(x: Decimal, step: Decimal) -> Decimal:
    return (x / step).to_integral_value(rounding=ROUND_DOWN) * step


def _wait_fill(trade, order_id: str, tries: int = 10, pause: float = 1.0) -> dict:
    o = trade.order(order_id)
    for _ in range(tries):
        if o.get("status") in ("FILLED", "CANCELLED", "EXPIRED", "FAILED"):
            return o
        time.sleep(pause)
        o = trade.order(order_id)
    return o


def run_crypto(
    trade,
    public,
    *,
    state_path: Path,
    log_path: Path,
    limits: RiskLimits = CRYPTO_LIMITS,
    now: datetime | None = None,
    dry_run: bool = True,
    coins: tuple[str, ...] = COINS,
    wait=_wait_fill,
) -> CryptoReport:
    now = now or datetime.now(UTC)
    today = now.date().isoformat()
    run_id = now.strftime("%Y%m%dT%H%M")
    report = CryptoReport(dry_run=dry_run, time=now.isoformat(timespec="seconds"))
    strat = build_strategy("tf-turtle55")  # long-only below: only LONG signals are acted on

    def save(state: CryptoState) -> None:
        if not dry_run:
            save_crypto_state(state, state_path)

    def act(action: str, coin: str = "", **kw) -> None:
        report.actions.append({"action": action, "coin": coin, **kw})

    products = {c: f"{c}-GBP" for c in coins}
    books = trade.best_bid_ask(list(products.values()))
    balances = trade.balances()
    state = load_crypto_state(state_path)

    def bid(c: str) -> Decimal:
        return books[products[c]][0] if products[c] in books else Decimal(0)

    # -------- reconcile managed positions
    for coin, pos in list(state.positions.items()):
        if pos.stop_order_id:
            o = trade.order(pos.stop_order_id)
            if o.get("status") == "FILLED":
                act("stopped_out", coin, size=pos.size, price=o.get("average_filled_price"))
                del state.positions[coin]
                continue
            if o.get("status") in ("CANCELLED", "EXPIRED", "FAILED"):
                act("stop_missing", coin, was=pos.stop_order_id, status=o.get("status"))
                pos.stop_order_id = None
        held = balances.get(coin, Decimal(0))
        if held < Decimal(pos.size) * DUST:
            act("gone", coin, expected=pos.size, held=str(held))
            del state.positions[coin]
        elif held < Decimal(pos.size):
            pos.size = str(held)

    nav = float(balances.get("GBP", Decimal(0)) + sum(
        balances.get(c, Decimal(0)) * bid(c) for c in coins))  # fmt: skip
    report.nav = nav
    state.peak_nav = max(state.peak_nav or nav, nav)
    if state.day != today or state.day_start_nav is None:
        state.day, state.day_start_nav = today, nav
    open_risk = sum(max(0.0, float(bid(c) - Decimal(p.stop_price))) * float(p.size)
                    for c, p in state.positions.items())  # fmt: skip
    acct = AccountState(nav=nav, day_start_nav=state.day_start_nav, peak_nav=state.peak_nav,
                        open_positions=len(state.positions), open_risk=open_risk,
                        kill_switch=state.kill_switch)  # fmt: skip
    status, why = trading_status(acct, limits)
    report.status, report.status_reason = status.value, why

    def sell_all(coin: str, pos: CryptoPosition, reason: str) -> None:
        a = {"size": pos.size, "reason": reason}
        if not dry_run:
            if pos.stop_order_id:
                trade.cancel([pos.stop_order_id])
            oid = trade.market_sell(products[coin], pos.size, f"fxbot-{coin}-exit-{run_id}")
            o = wait(trade, oid)
            a["result"] = f"{o.get('status')} @ {o.get('average_filled_price')}"
        act("sell", coin, **a)
        del state.positions[coin]
        save(state)

    if status is TradingStatus.HALT_CLOSE_ALL:
        for coin, pos in list(state.positions.items()):
            sell_all(coin, pos, why)
        state.kill_switch, state.kill_reason = True, why
        save(state)
        return _log(report, log_path)

    # -------- signals from completed daily GBP candles
    rows = {}
    for coin in coins:
        frame = public.daily_candles(products[coin], now - timedelta(days=400), now)
        if len(frame) < 220:
            continue
        mid = frame.rename(columns={"open": "o", "high": "h", "low": "l", "close": "c"})
        bars = mid.assign(**{f"{s}_{f}": mid[f] for s in ("bid", "ask") for f in "ohlc"})
        prepared = strat.prepare(bars, bars)
        rows[coin] = prepared.iloc[-1]

    specs = {}

    def spec(coin: str) -> dict:
        if coin not in specs:
            specs[coin] = trade.product(products[coin])
        return specs[coin]

    def place_stop(coin: str, size: Decimal, stop: Decimal) -> str | None:
        p = spec(coin)
        q = Decimal(p["quote_increment"])
        stop_px = _floor(stop, q)
        limit_px = _floor(stop * (1 - STOP_LIMIT_GAP), q)
        if dry_run:
            return None
        try:
            return trade.stop_limit_sell(products[coin], str(size), str(stop_px), str(limit_px),
                                         f"fxbot-{coin}-stop-{run_id}-{stop_px}")  # fmt: skip
        except Exception as exc:  # noqa: BLE001 - report, keep going, retry next run
            report.errors += 1
            act("stop_error", coin, error=str(exc)[:200])
            return None

    # -------- manage held positions: trail stops, exit if already through
    for coin, pos in list(state.positions.items()):
        row = rows.get(coin)
        stop = Decimal(pos.stop_price)
        if row is not None:
            new_stop = Decimal(str(strat.update_stop(Direction.LONG, float(stop), row)))
            if float(row["mid_c"]) <= float(new_stop) or bid(coin) <= new_stop:
                sell_all(coin, pos, f"closed at/below trailing stop {new_stop:.8g}")
                continue
        else:
            new_stop = stop
        if pos.stop_order_id is None or new_stop > stop * Decimal("1.001"):
            if pos.stop_order_id and not dry_run:
                trade.cancel([pos.stop_order_id])
            oid = place_stop(coin, Decimal(pos.size), new_stop)
            act("stop_set", coin, stop=f"{new_stop:.8g}", previous=pos.stop_price)
            pos.stop_price, pos.stop_order_id = str(new_stop), oid
            save(state)

    # -------- new entries
    if status is not TradingStatus.OK:
        act("skip", reason=why)
        save(state)
        return _log(report, log_path)
    cash = balances.get("GBP", Decimal(0))
    for coin in coins:
        row = rows.get(coin)
        if row is None or coin in state.positions or strat.entry_signal(row) is not Direction.LONG:
            continue
        if balances.get(coin, Decimal(0)) * bid(coin) > 1:  # ignore dust worth under £1
            act("skip", coin, reason="you already hold this coin outside the bot")
            continue
        if products[coin] not in books:
            act("reject", coin, reasons="no price")
            continue
        b, a, ts = books[products[coin]]
        p = spec(coin)
        step = Decimal(p["base_increment"])
        stop = Decimal(str(strat.initial_stop(Direction.LONG, float(a), row)))
        try:
            age = (now - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds()
        except ValueError:
            age = 0.0
        intent = EntryIntent(instrument=coin, direction=1, entry_price=float(a),
                             stop_price=float(stop), spread=float(a - b), quote_to_account=1.0,
                             price_age_seconds=max(age, 0.0),
                             tradeable=not p.get("trading_disabled", False),
                             units_step=float(step), min_units=float(step))  # fmt: skip
        decision = check_entry(intent, acct, limits)
        if not decision.approved:
            act("reject", coin, reasons="; ".join(decision.reasons))
            continue
        max_by_cash = _floor(cash * CASH_BUFFER / (a * (1 + Decimal(str(FEE)))), step)
        units = min(_floor(Decimal(str(decision.units)), step), max_by_cash)
        quote = _floor(units * a, Decimal(p["quote_increment"]))
        if quote < Decimal(p.get("quote_min_size") or "1") or units <= 0:
            act("reject", coin, reasons=f"order £{quote} below minimum / not enough cash")
            continue
        info = {"spend": f"£{quote}", "units": str(units), "ask": str(a), "stop": f"{stop:.8g}",
                "risk": f"£{float(units * (a - stop)):.2f}"}  # fmt: skip
        if dry_run:
            act("buy", coin, **info)
            continue
        oid = trade.market_buy(products[coin], str(quote), f"fxbot-{coin}-buy-{run_id}")
        o = wait(trade, oid)
        filled = _floor(Decimal(o.get("filled_size") or "0"), step)
        if filled <= 0:
            act("buy_failed", coin, status=o.get("status"), **info)
            continue
        price = Decimal(o.get("average_filled_price") or a)
        pos = CryptoPosition(coin=coin, size=str(filled), entry_price=str(price),
                             stop_price=str(stop), stop_order_id=None,
                             entry_time=now.isoformat(timespec="seconds"))  # fmt: skip
        state.positions[coin] = pos
        save(state)  # record the holding before anything else can fail
        pos.stop_order_id = place_stop(coin, filled, stop)
        save(state)
        cash -= quote * (1 + Decimal(str(FEE)))
        acct = replace(acct, open_positions=acct.open_positions + 1,
                       open_risk=acct.open_risk + float(filled * (price - stop)))  # fmt: skip
        act("buy", coin, **info, result=f"filled {filled} @ {price}", stop_order=pos.stop_order_id)
    save(state)
    return _log(report, log_path)


def _log(report: CryptoReport, log_path: Path) -> CryptoReport:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as f:
        f.write(json.dumps({"time": report.time, "dry_run": report.dry_run, "nav": report.nav,
                            "status": report.status, "reason": report.status_reason,
                            "actions": report.actions}, default=str) + "\n")  # fmt: skip
    return report
