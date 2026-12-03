"""The daily runner end to end against a fake broker."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from fxbot.broker.models import AccountSummary, Candle, OpenTrade, OrderResult, Price, Quote
from fxbot.live.runner import run_daily
from fxbot.live.state import BotState, load_state, save_state
from fxbot.risk import RiskLimits

NOW = datetime(2026, 12, 1, 22, 15, tzinfo=UTC)
PAIRS = ("GBP_USD", "AUD_USD", "USD_JPY", "USD_TRY", "USD_CHF")
MID = {"GBP_USD": 1.27, "AUD_USD": 0.66, "USD_JPY": 151.0, "USD_TRY": 34.5, "USD_CHF": 0.88}
RANGE = {"GBP_USD": 0.008, "AUD_USD": 0.006, "USD_JPY": 1.0, "USD_TRY": 0.3, "USD_CHF": 0.006}
PREC = {"GBP_USD": 5, "AUD_USD": 5, "USD_JPY": 3, "USD_TRY": 5, "USD_CHF": 5}
FIN = {"GBP_USD": (-0.009, -0.012), "AUD_USD": (0.0008, -0.0208), "USD_JPY": (0.0182, -0.039),
       "USD_TRY": (-0.3759, 0.2843), "USD_CHF": (0.0302, -0.0531)}  # fmt: skip


class FakeBroker:
    def __init__(self, nav=100.0, trades=(), now=NOW):
        self.nav = nav
        self.now = now
        self.trades = list(trades)
        self.orders, self.closed = [], []

    def get_instruments(self):
        return [{"name": p, "type": "CURRENCY", "displayName": p, "pipLocation": -4 if PREC[p] == 5
                 else -2, "tradeUnitsPrecision": 0, "minimumTradeSize": "1", "marginRate": "0.05",
                 "displayPrecision": PREC[p],
                 "financing": {"longRate": str(FIN[p][0]), "shortRate": str(FIN[p][1])}}
                for p in PAIRS]  # fmt: skip

    def get_account_summary(self):
        n = Decimal(str(self.nav))
        return AccountSummary(id="x", currency="GBP", balance=n, nav=n, unrealized_pl=0,
                              margin_used=0, margin_available=n, open_trade_count=len(self.trades),
                              open_position_count=len(self.trades))  # fmt: skip

    def get_open_trades(self):
        return list(self.trades)

    def get_prices(self, instruments):
        out = []
        for p in instruments:
            half = MID[p] * 0.00005
            out.append(Price(instrument=p, time=self.now - timedelta(seconds=3),
                             bid=Decimal(str(round(MID[p] - half, PREC[p]))),
                             ask=Decimal(str(round(MID[p] + half, PREC[p]))),
                             tradeable=True))  # fmt: skip
        return out

    def iter_candles(self, pair, granularity, *, start, end=None):
        t, m, r = start, MID[pair], RANGE[pair]
        while t < self.now - timedelta(days=1):
            q = Quote(o=Decimal(str(m)), h=Decimal(str(m + r / 2)), l=Decimal(str(m - r / 2)),
                      c=Decimal(str(m)))  # fmt: skip
            yield Candle(time=t, volume=1, complete=True, bid=q, ask=q)
            t += timedelta(days=1)

    def place_market_order(self, instrument, units, stop, bound, *, tag, comment):
        self.orders.append(dict(instrument=instrument, units=units, stop=stop, bound=bound,
                                tag=tag, comment=comment))  # fmt: skip
        return OrderResult(filled=True, trade_id=str(len(self.orders)), units=Decimal(units),
                           price=Decimal(str(MID[instrument])))  # fmt: skip

    def close_trade(self, trade_id):
        self.closed.append(trade_id)
        return OrderResult(filled=True, trade_id=trade_id)


def trade(pair, units, tid="T1"):
    stop = MID[pair] - (1 if units > 0 else -1) * 3 * RANGE[pair]
    return OpenTrade(id=tid, instrument=pair, units=Decimal(units), price=Decimal(str(MID[pair])),
                     open_time=NOW - timedelta(days=20), stop_loss_price=Decimal(str(stop)),
                     tag="fxbot", comment="carry 2026-11")  # fmt: skip


def run(broker, tmp_path, dry_run=False, limits=None, now=NOW):
    return run_daily(broker, state_path=tmp_path / "state.json", log_path=tmp_path / "log.jsonl",
                     limits=limits or RiskLimits(max_units_per_trade=1_000_000), now=now,
                     dry_run=dry_run, pairs=PAIRS, n_long=1, n_short=2)  # fmt: skip


def test_dry_run_plans_orders_but_sends_nothing_and_saves_no_state(tmp_path):
    b = FakeBroker()
    r = run(b, tmp_path, dry_run=True)
    opens = [a for a in r.actions if a["action"] == "open"]
    assert {a["instrument"] for a in opens} == {"USD_TRY", "USD_JPY", "USD_CHF"}
    assert b.orders == [] and b.closed == []
    assert not (tmp_path / "state.json").exists()
    assert json.loads((tmp_path / "log.jsonl").read_text())["dry_run"] is True


def test_live_rebalance_places_orders_with_stops_on_the_right_side(tmp_path):
    b = FakeBroker()
    run(b, tmp_path)
    by = {o["instrument"]: o for o in b.orders}
    assert int(by["USD_TRY"]["units"]) < 0  # long TRY = short USD_TRY
    assert float(by["USD_TRY"]["stop"]) > MID["USD_TRY"]  # short: stop above
    assert int(by["USD_JPY"]["units"]) > 0 and float(by["USD_JPY"]["stop"]) < MID["USD_JPY"]
    assert len(by["USD_JPY"]["stop"].split(".")[1]) == 3  # instrument precision
    assert all(o["tag"] == "fxbot" for o in b.orders)
    assert load_state(tmp_path / "state.json").last_rebalance_month == "2026-12"


def test_rebalances_only_once_a_month(tmp_path):
    b = FakeBroker()
    run(b, tmp_path)
    n = len(b.orders)
    run(FakeBroker(), tmp_path, now=NOW + timedelta(days=1))  # same month
    assert len(b.orders) == n
    jan = datetime(2027, 1, 4, 22, 15, tzinfo=UTC)
    b2 = FakeBroker(now=jan)
    run(b2, tmp_path, now=jan)  # new month
    assert b2.orders


def planned_units(tmp_path, pair):
    r = run(FakeBroker(), tmp_path / "plan", dry_run=True)
    return next(int(a["units"]) for a in r.actions if a.get("instrument") == pair and "units" in a)


def test_keeps_unchanged_positions_and_closes_changed_ones(tmp_path):
    try_units = planned_units(tmp_path, "USD_TRY")
    b = FakeBroker(trades=[trade("USD_TRY", try_units, "A"), trade("AUD_USD", 5, "B")])
    run(b, tmp_path)
    assert b.closed == ["B"]  # AUD no longer a target
    assert "USD_TRY" not in {o["instrument"] for o in b.orders}  # right size already: kept


def test_undersized_position_is_resized_at_rebalance(tmp_path):
    try_units = planned_units(tmp_path, "USD_TRY")
    b = FakeBroker(trades=[trade("USD_TRY", -1, "A")])  # 1 unit vs a much larger plan
    r = run(b, tmp_path)
    assert b.closed == ["A"]
    assert any("resize" in a.get("reason", "") for a in r.actions)
    assert [int(o["units"]) for o in b.orders if o["instrument"] == "USD_TRY"] == [try_units]


def test_forced_rebalance_runs_mid_month(tmp_path):
    save_state(BotState(last_rebalance_month="2026-12"), tmp_path / "state.json")
    b = FakeBroker()
    assert not run(b, tmp_path).rebalance and b.orders == []
    r = run_daily(b, state_path=tmp_path / "state.json", log_path=tmp_path / "log.jsonl",
                  limits=RiskLimits(), now=NOW, dry_run=False, pairs=PAIRS, n_long=1,
                  n_short=2, force_rebalance=True)  # fmt: skip
    assert r.rebalance and b.orders


def test_drawdown_closes_everything_and_sets_kill_switch(tmp_path):
    save_state(
        BotState(peak_nav=120.0, day="2026-12-01", day_start_nav=108.0), tmp_path / "state.json"
    )
    b = FakeBroker(nav=101.0, trades=[trade("USD_TRY", -10, "A"), trade("USD_JPY", 3, "B")])
    r = run(b, tmp_path)
    assert sorted(b.closed) == ["A", "B"] and b.orders == []
    assert r.status == "halt_close_all"
    assert load_state(tmp_path / "state.json").kill_switch
    # It stays halted on later runs even if the account recovers.
    jan = datetime(2027, 1, 4, 22, 15, tzinfo=UTC)
    b2 = FakeBroker(nav=130.0, now=jan)
    run(b2, tmp_path, now=jan)
    assert b2.orders == []


def test_daily_loss_opens_nothing_but_keeps_positions(tmp_path):
    save_state(
        BotState(peak_nav=100.0, day="2026-12-01", day_start_nav=100.0), tmp_path / "state.json"
    )
    b = FakeBroker(nav=95.5, trades=[trade("USD_TRY", -10, "A")])
    r = run(b, tmp_path)
    assert r.status == "no_new_entries"
    assert b.orders == [] and b.closed == []


def test_manual_kill_switch(tmp_path):
    save_state(BotState(kill_switch=True, kill_reason="manual halt"), tmp_path / "state.json")
    b = FakeBroker(trades=[trade("USD_TRY", -10, "A")])
    run(b, tmp_path)
    assert b.closed == ["A"] and b.orders == []


def test_ignores_trades_not_opened_by_the_bot(tmp_path):
    manual = trade("AUD_USD", 5, "M").model_copy(update={"tag": None})
    b = FakeBroker(trades=[manual])
    run(b, tmp_path)
    assert "M" not in b.closed


def test_units_cap_binds_when_set(tmp_path):
    b = FakeBroker()
    run(b, tmp_path, limits=RiskLimits(max_units_per_trade=1))
    assert b.orders and all(abs(int(o["units"])) == 1 for o in b.orders)


def test_order_methods_unused_in_dry_run_even_if_client_allows(tmp_path):
    class Exploding(FakeBroker):
        def place_market_order(self, *a, **k):
            raise AssertionError("dry run must not place orders")

        def close_trade(self, *a, **k):
            raise AssertionError("dry run must not close trades")

    save_state(BotState(kill_switch=True), tmp_path / "state.json")
    run(Exploding(trades=[trade("USD_TRY", -10, "A")]), tmp_path, dry_run=True)
    run(Exploding(), tmp_path / "x", dry_run=True)


def test_closed_market_defers_rebalance(tmp_path):
    class Closed(FakeBroker):
        def get_prices(self, instruments):
            return [
                p.model_copy(update={"tradeable": False}) for p in super().get_prices(instruments)
            ]

    b = Closed()
    r = run(b, tmp_path)
    assert b.orders == [] and any(a["action"] == "defer" for a in r.actions)
    assert load_state(tmp_path / "state.json").last_rebalance_month is None
    b2 = FakeBroker(now=NOW + timedelta(days=1))
    run(b2, tmp_path, now=NOW + timedelta(days=1))
    assert b2.orders  # rebalances once the market is open


def test_transient_rejection_retries_next_run_without_duplicating(tmp_path):
    class StaleJPY(FakeBroker):
        def get_prices(self, instruments):
            return [p.model_copy(update={"time": p.time - timedelta(hours=2)})
                    if p.instrument == "USD_JPY" else p
                    for p in super().get_prices(instruments)]  # fmt: skip

    b = StaleJPY()
    r = run(b, tmp_path)
    assert "USD_JPY" not in {o["instrument"] for o in b.orders}
    assert any(a["action"] == "reject" and "stale" in a["reasons"] for a in r.actions)
    assert any(a["action"] == "retry" for a in r.actions)
    assert load_state(tmp_path / "state.json").last_rebalance_month is None
    # Next day: the earlier fills are now open trades; only the missing USD_JPY is opened.
    held = [trade(o["instrument"], int(o["units"]), f"T{i}") for i, o in enumerate(b.orders)]
    b2 = FakeBroker(trades=held, now=NOW + timedelta(days=1))
    run(b2, tmp_path, now=NOW + timedelta(days=1))
    assert [o["instrument"] for o in b2.orders] == ["USD_JPY"]
    assert load_state(tmp_path / "state.json").last_rebalance_month == "2026-12"


def test_unfilled_order_also_retries(tmp_path):
    class Rejecting(FakeBroker):
        def place_market_order(self, instrument, *a, **k):
            if instrument == "USD_CHF":
                return OrderResult(filled=False, reason="BOUNDS_VIOLATION")
            return super().place_market_order(instrument, *a, **k)

    run(Rejecting(), tmp_path)
    assert load_state(tmp_path / "state.json").last_rebalance_month is None


def test_failed_forced_rebalance_retries_next_run(tmp_path):
    class Rejecting(FakeBroker):
        def place_market_order(self, instrument, *a, **k):
            if instrument == "USD_CHF":
                return OrderResult(filled=False, reason="BOUNDS_VIOLATION")
            return super().place_market_order(instrument, *a, **k)

    save_state(BotState(last_rebalance_month="2026-12"), tmp_path / "state.json")
    run_daily(Rejecting(), state_path=tmp_path / "state.json", log_path=tmp_path / "log.jsonl",
              limits=RiskLimits(), now=NOW, dry_run=False, pairs=PAIRS, n_long=1, n_short=2,
              force_rebalance=True)  # fmt: skip
    assert load_state(tmp_path / "state.json").last_rebalance_month is None
    assert run(FakeBroker(now=NOW + timedelta(days=1)), tmp_path,
               now=NOW + timedelta(days=1)).rebalance  # fmt: skip


def test_snapshot_reports_positions_and_todays_carry(tmp_path):
    b = FakeBroker(trades=[trade("USD_TRY", -10, "A"), trade("AUD_USD", 5, "B")],
                   now=NOW + timedelta(days=1))  # fmt: skip
    save_state(BotState(last_rebalance_month="2026-12"), tmp_path / "state.json")
    r = run(b, tmp_path, now=NOW + timedelta(days=1))  # not a rebalance day
    assert not r.rebalance and b.orders == [] and b.closed == []
    by = {p["instrument"]: p for p in r.positions}
    assert by["USD_TRY"]["side"] == "SHORT" and by["USD_TRY"]["financing_gbp_day"] > 0  # earns
    assert by["AUD_USD"]["to_stop_pct"] > 0 and by["AUD_USD"]["to_stop_atr"] == pytest.approx(
        3, rel=0.05
    )
    assert r.carry_now["would_close"] == ["AUD_USD"]
    text = "\n".join(r.lines())
    assert "Positions:" in text and "If rebalanced today" in text
    logged = json.loads((tmp_path / "log.jsonl").read_text().splitlines()[-1])
    assert len(logged["positions"]) == 2


def test_snapshot_failure_never_blocks_trading(tmp_path):
    class BadCandles(FakeBroker):
        def iter_candles(self, *a, **k):
            raise RuntimeError("candles down")

    later = NOW + timedelta(days=1)
    save_state(BotState(last_rebalance_month="2026-12"), tmp_path / "state.json")
    b = BadCandles(trades=[trade("USD_TRY", -10, "A")], now=later)
    r = run(b, tmp_path, now=later)  # ordinary day: only the snapshot needs candles
    assert "candles down" in r.snapshot_error
    assert r.status == "ok" and b.closed == []


CROSS_PAIR = "AUD_JPY"
MID[CROSS_PAIR], RANGE[CROSS_PAIR], PREC[CROSS_PAIR] = 99.6, 0.9, 3
FIN[CROSS_PAIR] = (0.0265, -0.0700)  # long AUD/JPY earns 2.65%


class WithCross(FakeBroker):
    def get_instruments(self):
        out = super().get_instruments()
        out.append({**out[0], "name": CROSS_PAIR, "displayPrecision": 3, "pipLocation": -2,
                    "financing": {"longRate": "0.0265", "shortRate": "-0.0700"}})  # fmt: skip
        return out

    def get_prices(self, instruments):
        pairs = [p for p in instruments if p in MID]
        return super().get_prices(pairs)


def test_cross_pairs_fill_free_slots(tmp_path):
    b = WithCross()
    r = run(b, tmp_path)
    opened = {o["instrument"]: o for o in b.orders}
    assert CROSS_PAIR in opened and int(opened[CROSS_PAIR]["units"]) > 0  # long AUD/JPY
    assert len(opened[CROSS_PAIR]["stop"].split(".")[1]) == 3
    targets = next(a for a in r.actions if a["action"] == "targets")
    assert CROSS_PAIR in targets["long"]


def test_margin_cap_skips_positions_that_would_overload_margin(tmp_path):
    class NearlyFull(WithCross):
        def get_account_summary(self):
            s = super().get_account_summary()
            return s.model_copy(update={"margin_used": Decimal("89")})

    b = NearlyFull()
    r = run(b, tmp_path)
    assert b.orders == []
    assert any("margin would reach" in a.get("reasons", "") for a in r.actions)
