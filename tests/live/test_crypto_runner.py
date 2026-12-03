"""The crypto runner end to end against a fake Coinbase."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd

from fxbot.live.crypto_runner import STOP_LIMIT_GAP, run_crypto
from fxbot.live.crypto_state import (
    CryptoPosition,
    CryptoState,
    load_crypto_state,
    save_crypto_state,
)

NOW = datetime(2026, 12, 1, 0, 30, tzinfo=UTC)
COINS = ("BTC", "ETH")


def trending(n=300, breakout=True, start=100.0):
    idx = pd.date_range(
        end=NOW.replace(hour=0, minute=0) - timedelta(days=1), periods=n, freq="D", tz="UTC"
    )
    close = start * np.exp(np.linspace(0, 0.6, n)) * (1 + 0.01 * np.sin(np.arange(n) / 3))
    if breakout:
        close[-1] = close[:-1].max() * 1.05  # last close breaks the 55-day high
    else:
        close[-1] = close[-60:-1].min() * 0.97  # last close falls well below the 20-day low
    return pd.DataFrame(
        {
            "open": close * 0.995,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": 1.0,
        },
        index=idx,
    )


class FakePublic:
    def __init__(self, frames):
        self.frames = frames

    def daily_candles(self, product, start, end):
        return self.frames[product]


class FakeTrade:
    def __init__(self, gbp="100", coins=None, prices=None, stop_status="OPEN"):
        self.bal = {"GBP": Decimal(gbp), **(coins or {})}
        self.prices = prices or {"BTC-GBP": Decimal("182.5"), "ETH-GBP": Decimal("182.5")}
        self.orders, self.cancelled, self.stop_status = [], [], stop_status

    def best_bid_ask(self, ids):
        ts = (NOW - timedelta(seconds=5)).isoformat()
        return {
            p: (self.prices[p] * Decimal("0.9995"), self.prices[p] * Decimal("1.0005"), ts)
            for p in ids
            if p in self.prices
        }

    def balances(self):
        return dict(self.bal)

    def product(self, pid):
        return {
            "base_increment": "0.00000001",
            "quote_increment": "0.01",
            "quote_min_size": "1",
            "trading_disabled": False,
        }

    def order(self, oid):
        kind, *rest = oid.split(":")
        if kind == "buy":
            pid, quote = rest
            ask = self.prices[pid] * Decimal("1.0005")
            return {
                "status": "FILLED",
                "filled_size": str(Decimal(quote) / ask),
                "average_filled_price": str(ask),
            }
        if kind == "sell":
            return {"status": "FILLED", "average_filled_price": str(self.prices[rest[0]])}
        return {"status": self.stop_status, "average_filled_price": "150"}

    def market_buy(self, pid, quote, cid):
        self.orders.append(("buy", pid, quote, cid))
        coin = pid.split("-")[0]
        self.bal[coin] = self.bal.get(coin, Decimal(0)) + Decimal(quote) / (
            self.prices[pid] * Decimal("1.0005")
        )
        self.bal["GBP"] -= Decimal(quote) * Decimal("1.006")
        return f"buy:{pid}:{quote}"

    def market_sell(self, pid, size, cid):
        self.orders.append(("sell", pid, size, cid))
        return f"sell:{pid}"

    def stop_limit_sell(self, pid, size, stop, limit, cid):
        self.orders.append(("stop", pid, size, stop, limit))
        return f"stop:{pid}:{len(self.orders)}"

    def cancel(self, ids):
        self.cancelled += ids
        return {i: True for i in ids}


def frames(btc=True, eth=False):
    return FakePublic({"BTC-GBP": trending(breakout=btc), "ETH-GBP": trending(breakout=eth)})


def run(trade, public, tmp_path, dry_run=False, now=NOW):
    return run_crypto(
        trade,
        public,
        state_path=tmp_path / "s.json",
        log_path=tmp_path / "l.jsonl",
        now=now,
        dry_run=dry_run,
        coins=COINS,
        wait=lambda t, oid: t.order(oid),
    )


def test_dry_run_plans_buy_sends_nothing(tmp_path):
    t = FakeTrade()
    r = run(t, frames(), tmp_path, dry_run=True)
    assert [a["coin"] for a in r.actions if a["action"] == "buy"] == ["BTC"]
    assert t.orders == [] and not (tmp_path / "s.json").exists()


def test_buys_breakout_within_cash_and_places_stop_at_once(tmp_path):
    t = FakeTrade()
    run(t, frames(), tmp_path)
    kinds = [o[0] for o in t.orders]
    assert kinds == ["buy", "stop"]
    _, pid, quote, _ = t.orders[0]
    assert pid == "BTC-GBP" and Decimal(quote) <= Decimal("100") * Decimal("0.995")
    _, _, size, stop, limit = t.orders[1]
    ask = Decimal("182.5") * Decimal("1.0005")
    assert Decimal(stop) < ask and Decimal(limit) < Decimal(stop)
    assert Decimal(limit) >= Decimal(stop) * (1 - STOP_LIMIT_GAP) - Decimal("0.01")
    # Risk to the stop is about 2% of £100 (never more), unless cash capped it.
    risk = Decimal(size) * (ask - Decimal(stop))
    assert risk <= Decimal("2.0") + Decimal("0.01")
    pos = load_crypto_state(tmp_path / "s.json").positions["BTC"]
    assert pos.stop_order_id and Decimal(pos.size) == Decimal(size)


def test_rerun_does_not_buy_twice(tmp_path):
    t = FakeTrade()
    run(t, frames(), tmp_path)
    n = len(t.orders)
    run(t, frames(), tmp_path, now=NOW + timedelta(hours=4))
    assert [o[0] for o in t.orders[n:]].count("buy") == 0


def test_stop_filled_closes_position(tmp_path):
    t = FakeTrade()
    run(t, frames(), tmp_path)
    t.stop_status = "FILLED"
    t.bal["BTC"] = Decimal(0)
    r = run(t, frames(btc=False), tmp_path, now=NOW + timedelta(days=1))
    assert any(a["action"] == "stopped_out" for a in r.actions)
    assert "BTC" not in load_crypto_state(tmp_path / "s.json").positions


def test_trailing_stop_raised_replaces_order(tmp_path):
    save_crypto_state(
        CryptoState(
            positions={
                "BTC": CryptoPosition("BTC", "0.05", "150", "100", "stop:old", NOW.isoformat())
            }
        ),
        tmp_path / "s.json",
    )
    t = FakeTrade(coins={"BTC": Decimal("0.05")})
    run(t, frames(), tmp_path)
    assert "stop:old" in t.cancelled
    stops = [o for o in t.orders if o[0] == "stop"]
    assert stops and Decimal(stops[0][3]) > 100


def test_close_below_trailing_stop_sells_at_market(tmp_path):
    save_crypto_state(
        CryptoState(
            positions={
                "BTC": CryptoPosition("BTC", "0.05", "150", "100", "stop:old", NOW.isoformat())
            }
        ),
        tmp_path / "s.json",
    )
    # The 20-day low has risen to ~£158; the live price has already dropped to £150.
    t = FakeTrade(
        coins={"BTC": Decimal("0.05")},
        prices={"BTC-GBP": Decimal("150"), "ETH-GBP": Decimal("182.5")},
    )
    run(t, frames(btc=False), tmp_path)
    assert t.orders[0][:3] == ("sell", "BTC-GBP", "0.05") and "stop:old" in t.cancelled


def test_fifty_percent_drawdown_sells_all_and_halts(tmp_path):
    save_crypto_state(
        CryptoState(
            peak_nav=300.0,
            day="2026-12-01",
            day_start_nav=150.0,
            positions={"BTC": CryptoPosition("BTC", "0.05", "150", "100", "stop:old", "x")},
        ),
        tmp_path / "s.json",
    )
    t = FakeTrade(gbp="140", coins={"BTC": Decimal("0.05")})  # NAV ~£149 vs £300 peak
    r = run(t, frames(), tmp_path)
    assert r.status == "halt_close_all"
    assert [o[0] for o in t.orders] == ["sell"]
    assert load_crypto_state(tmp_path / "s.json").kill_switch
    t2 = FakeTrade(gbp="400")
    run(t2, frames(), tmp_path, now=NOW + timedelta(days=1))
    assert t2.orders == []  # stays halted until resumed


def test_daily_loss_blocks_entries(tmp_path):
    save_crypto_state(
        CryptoState(peak_nav=120.0, day="2026-12-01", day_start_nav=120.0), tmp_path / "s.json"
    )
    t = FakeTrade(gbp="100")  # down 16.7% today
    r = run(t, frames(), tmp_path)
    assert r.status == "no_new_entries" and t.orders == []


def test_coins_held_outside_the_bot_are_left_alone(tmp_path):
    t = FakeTrade(coins={"BTC": Decimal("0.5")})  # the owner's own BTC
    r = run(t, frames(), tmp_path)
    assert t.orders == []
    assert any(a["action"] == "skip" and a["coin"] == "BTC" for a in r.actions)


def test_failed_stop_is_reported_and_retried(tmp_path):
    class StopFails(FakeTrade):
        def stop_limit_sell(self, *a):
            raise RuntimeError("Coinbase said no")

    t = StopFails()
    r = run(t, frames(), tmp_path)
    assert r.errors == 1
    pos = load_crypto_state(tmp_path / "s.json").positions["BTC"]
    assert pos.stop_order_id is None  # holding recorded even though the stop failed
    t2 = FakeTrade(coins={"BTC": Decimal(pos.size)})
    run(t2, frames(), tmp_path, now=NOW + timedelta(hours=4))
    assert [o[0] for o in t2.orders] == ["stop"]  # backup run protects it
