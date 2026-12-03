"""Command-line entry point: ``fxbot <command>``."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import UTC, datetime, timedelta

from fxbot import DEFAULT_INSTRUMENTS
from fxbot.broker import OandaClient
from fxbot.config import Settings
from fxbot.data import CandleStore, find_gaps
from fxbot.instruments import (
    InstrumentSpec,
    instruments_needed_for_conversion,
    load_specs,
    save_specs,
)
from fxbot.rates import implied_markups
from fxbot.universe import UNIVERSES


def _cmd_account(settings: Settings, _: argparse.Namespace) -> int:
    with OandaClient.from_settings(settings) as client:
        a = client.get_account_summary()
    print(f"Environment: {settings.oanda_env.value}")
    print(f"Account:     {a.id} ({a.currency})")
    print(f"Balance:     {a.balance}   NAV: {a.nav}   Unrealised P/L: {a.unrealized_pl}")
    print(f"Open trades: {a.open_trade_count}   Open positions: {a.open_position_count}")
    return 0


def _cmd_prices(settings: Settings, args: argparse.Namespace) -> int:
    with OandaClient.from_settings(settings) as client:
        prices = client.get_prices(args.instruments)
    for p in prices:
        status = "" if p.tradeable else "  (not tradeable)"
        print(f"{p.instrument:8} bid {p.bid}  ask {p.ask}  spread {p.spread}{status}")
    return 0


def _cmd_fetch(settings: Settings, args: argparse.Namespace) -> int:
    start = datetime.now(UTC) - timedelta(days=round(365.25 * args.years))
    store = CandleStore(settings.data_dir)
    if args.universe:
        args.instruments = list(UNIVERSES[args.universe])
    with OandaClient.from_settings(settings) as client:
        for instrument in args.instruments:
            for granularity in args.granularity:
                df = store.update(client, instrument, granularity, start=start)
                gaps = find_gaps(df, granularity)
                span = f"{df.index[0]:%Y-%m-%d} → {df.index[-1]:%Y-%m-%d %H:%M}" if len(df) else "-"
                print(
                    f"{instrument:8} {granularity:3} {len(df):>7} candles  {span}"
                    f"  gaps: {len(gaps)}"
                )
                for g in gaps.itertuples():
                    print(f"    gap {g.start} → {g.end} ({g.gap})")
    print(f"Cached under {store.root / 'candles'}")
    return 0


def _specs_path(settings: Settings):
    return settings.data_dir / "instruments.json"


def _cmd_instruments(settings: Settings, args: argparse.Namespace) -> int:
    with OandaClient.from_settings(settings) as client:
        raw = client.get_instruments()
    specs = {r["name"]: InstrumentSpec.from_oanda(r) for r in raw}
    save_specs(specs, _specs_path(settings))
    markups_path = settings.data_dir / "rates" / "oanda_markups.json"
    markups_path.parent.mkdir(parents=True, exist_ok=True)
    markups_path.write_text(json.dumps(implied_markups(raw), indent=2, sort_keys=True))
    print(f"Saved {len(specs)} instruments to {_specs_path(settings)}, markups to {markups_path}")
    return 0


def _cmd_rates(settings: Settings, args: argparse.Namespace) -> int:
    import httpx

    from fxbot.rates import BIS_URL

    path = settings.data_dir / "rates" / "bis_cbpol_monthly.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    resp = httpx.get(BIS_URL, timeout=60)
    resp.raise_for_status()
    path.write_bytes(resp.content)
    print(f"Saved BIS policy rates to {path}")
    return 0


def _cmd_crypto_fetch(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.broker.coinbase import CoinbasePublic
    from fxbot.research.crypto import COINS, HISTORY_START, candle_path

    start = datetime.fromisoformat(HISTORY_START).replace(tzinfo=UTC)
    with CoinbasePublic() as cb:
        for coin in COINS:
            product = f"{coin}-USD"
            df = cb.daily_candles(product, start, datetime.now(UTC))
            path = candle_path(settings.data_dir, product)
            path.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(path)
            span = f"{df.index[0]:%Y-%m-%d} → {df.index[-1]:%Y-%m-%d}" if len(df) else "-"
            print(f"{product:10} {len(df):>5} daily candles  {span}")
    return 0


def _cmd_crypto_backtest(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.research.crypto import COINS, PERIODS, buy_and_hold, load_frames, run
    from fxbot.research.evaluate import Criteria, evaluate

    result = run(args.variant, args.equity, settings.data_dir)
    print(f"Variant {args.variant}, equity {args.equity:,.0f} GBP")
    _, lines = evaluate(result, PERIODS, Criteria(min_trades=40),
                        group_of={f"{c}_GBP": c for c in COINS})  # fmt: skip
    print("\n".join(lines))
    btc = load_frames(settings.data_dir, coins=("BTC",))["BTC_GBP"]
    print("\nBenchmark (not a pass criterion): buy and hold BTC, after fees")
    for label, (a, b) in PERIODS.items():
        bh = buy_and_hold(btc, a, b)
        print(f"  {label}: return {bh['return']:+.0%}, max drawdown {bh['max_drawdown']:.0%}, "
              f"Sharpe {bh['sharpe']:.2f}")  # fmt: skip
    if args.trades_csv:
        result.trades.to_csv(args.trades_csv, index=False)
    return 0


def _cmd_fx_xs(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.research.evaluate import Criteria, evaluate
    from fxbot.research.fx_xs import PERIODS, currency_of, run
    from fxbot.universe import FX_USD_PAIRS_V1

    result = run(args.variant, args.equity, settings.data_dir)
    print(f"Variant {args.variant}, equity {args.equity:,.0f}")
    if args.feasibility:
        taken, skipped = len(result.trades), result.skipped_signals
        print(
            f"Entries taken {taken}, entry signals skipped below minimum size {skipped} "
            f"({skipped / max(taken + skipped, 1):.0%})"
        )
        return 0
    passed, lines = evaluate(
        result, PERIODS, Criteria(), group_of={p: currency_of(p) for p in FX_USD_PAIRS_V1}
    )
    print("\n".join(lines))
    if args.trades_csv:
        result.trades.to_csv(args.trades_csv, index=False)
    return 0


def _live_paths(settings: Settings):
    live = settings.data_dir / "live"
    return live / "state.json", live / "log.jsonl"


def _cmd_live_run(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.live.runner import run_daily
    from fxbot.risk import RiskLimits

    state_path, log_path = _live_paths(settings)
    with OandaClient.from_settings(settings, allow_orders=not args.dry_run) as client:
        report = run_daily(
            client, state_path=state_path, log_path=log_path, limits=RiskLimits.from_env(),
            dry_run=args.dry_run, force_rebalance=args.rebalance_now,
        )  # fmt: skip
    print(f"Environment: {settings.oanda_env.value}, account {settings.oanda_account_id}")
    print("\n".join(report.lines()))
    return 0


def _crypto_paths(settings: Settings):
    live = settings.data_dir / "crypto-live"
    return live / "state.json", live / "log.jsonl"


def _cmd_crypto_live_run(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.broker.coinbase import CoinbasePublic
    from fxbot.broker.coinbase_trade import CoinbaseTrade
    from fxbot.live.crypto_runner import run_crypto

    key_name, private_key = settings.require_coinbase_credentials()
    if not args.dry_run and not settings.allow_live_trading:
        raise ValueError("Live crypto orders need ALLOW_LIVE_TRADING=true (or use --dry-run)")
    state_path, log_path = _crypto_paths(settings)
    with (
        CoinbaseTrade(key_name, private_key, allow_orders=not args.dry_run) as trade,
        CoinbasePublic() as public,
    ):
        report = run_crypto(trade, public, state_path=state_path, log_path=log_path,
                            dry_run=args.dry_run)  # fmt: skip
    print("\n".join(report.lines()))
    return 1 if report.errors else 0


def _cmd_crypto_halt(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.live.crypto_state import load_crypto_state, save_crypto_state

    state_path, _ = _crypto_paths(settings)
    state = load_crypto_state(state_path)
    if args.resume:
        state.kill_switch, state.kill_reason = False, ""
        print("Crypto kill switch OFF. Trading resumes on the next run.")
    else:
        state.kill_switch, state.kill_reason = True, "manual halt"
        print("Crypto kill switch ON. The next run sells the bot's coins and opens nothing.")
    save_crypto_state(state, state_path)
    return 0


def _cmd_morning_report(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.live.report import morning_report

    state_path, log_path = _live_paths(settings)
    with OandaClient.from_settings(settings) as client:  # read-only: orders not allowed
        print(morning_report(client, state_path=state_path, log_path=log_path))
    return 0


def _cmd_halt(settings: Settings, args: argparse.Namespace) -> int:
    from dataclasses import replace

    from fxbot.live.state import load_state, save_state

    state_path, _ = _live_paths(settings)
    state = load_state(state_path)
    if args.resume:
        save_state(replace(state, kill_switch=False, kill_reason=""), state_path)
        print("Kill switch OFF. Trading resumes on the next run.")
    else:
        save_state(replace(state, kill_switch=True, kill_reason="manual halt"), state_path)
        print("Kill switch ON. The next run closes all bot trades and opens nothing.")
    return 0


def _cmd_backtest(settings: Settings, args: argparse.Namespace) -> int:
    from fxbot.backtest import BacktestConfig, Backtester, build_report, build_window_report
    from fxbot.strategy import STRATEGIES, build_strategy

    signal_tf, trend_tf = STRATEGIES[args.variant][:2]
    classes = None
    if args.universe:
        classes = UNIVERSES[args.universe]
        args.instruments = list(classes)
    specs = load_specs(_specs_path(settings))
    missing_specs = [i for i in args.instruments if i not in specs]
    if specs and missing_specs:
        raise ValueError(f"No instrument specs for {missing_specs}. Run: fxbot instruments")

    store = CandleStore(settings.data_dir)
    extra = instruments_needed_for_conversion(args.instruments, args.account_ccy)
    h1, h4, conv = {}, {}, {}
    for inst in [*args.instruments, *sorted(extra)]:
        frame = store.load(inst, signal_tf)
        if frame.empty:
            raise ValueError(
                f"No cached {signal_tf} candles for {inst}. "
                f"Run: fxbot fetch --instruments {inst} --granularity {signal_tf}"
            )
        (h1 if inst in args.instruments else conv)[inst] = frame
    for inst in args.instruments:
        h4[inst] = store.load(inst, trend_tf)
        if h4[inst].empty:
            raise ValueError(f"No cached {trend_tf} candles for {inst}. Run: fxbot fetch")

    config = BacktestConfig(
        account_ccy=args.account_ccy,
        initial_equity=args.equity,
        risk_fraction=args.risk,
        slippage_pips=args.slippage,
        max_units=args.max_units,
        financing_annual=args.financing,
    )
    result = Backtester(build_strategy(args.variant), config, specs=specs).run(h1, h4, conv)
    result.instrument_classes = classes
    bars = {i: f"{len(df)} {signal_tf} bars {df.index[0]:%Y-%m-%d}→{df.index[-1]:%Y-%m-%d}"
            for i, df in h1.items()}  # fmt: skip
    print(
        f"Bars: {signal_tf} signals, {trend_tf} trend. "
        + "; ".join(f"{k}: {v}" for k, v in bars.items())
    )
    if args.eval_from or args.eval_to:
        print(build_window_report(result, args.eval_from, args.eval_to))
    else:
        print(build_report(result, in_sample_fraction=args.split))
    if args.trades_csv:
        result.trades.to_csv(args.trades_csv, index=False)
        print(f"Trades written to {args.trades_csv}")
    return 0


def _strategy_names() -> list[str]:
    from fxbot.strategy import STRATEGIES

    return list(STRATEGIES)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fxbot", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("account", help="Show OANDA account summary")
    sub.add_parser("instruments", help="Save the account's tradeable instrument specs")
    sub.add_parser("rates", help="Download BIS central bank policy rates")
    sub.add_parser("crypto-fetch", help="Download Coinbase daily candles (public data)")
    cb = sub.add_parser("backtest-crypto", help="Pre-registered crypto trend test")
    cb.add_argument("--variant", required=True, choices=["cr-turtle55", "cr-chandelier50"])
    cb.add_argument("--equity", type=float, default=10_000.0)
    cb.add_argument("--trades-csv", default=None)
    cl = sub.add_parser("crypto-live-run", help="Daily live crypto run (Coinbase, Turtle 55)")
    cl.add_argument("--dry-run", action="store_true", help="compute everything, send nothing")
    ch = sub.add_parser("crypto-halt", help="Crypto kill switch")
    ch.add_argument("--resume", action="store_true", help="turn the crypto kill switch off")
    lr = sub.add_parser("live-run", help="Daily live run (carry on all currencies)")
    lr.add_argument("--dry-run", action="store_true", help="compute everything, send nothing")
    lr.add_argument(
        "--rebalance-now",
        action="store_true",
        help="rebalance (and resize) now instead of waiting for the new month",
    )
    sub.add_parser("morning-report", help="Read-only FX snapshot formatted for Discord")
    h = sub.add_parser("halt", help="Kill switch: close all bot trades on the next run")
    h.add_argument("--resume", action="store_true", help="turn the kill switch off")
    x = sub.add_parser("backtest-fx-xs", help="Pre-registered cross-sectional FX test")
    x.add_argument("--variant", required=True, choices=["fx-carry", "fx-mom", "fx-combo"])
    x.add_argument("--equity", type=float, default=10_000.0)
    x.add_argument("--feasibility", action="store_true", help="only report skipped entries")
    x.add_argument("--trades-csv", default=None)

    p = sub.add_parser("prices", help="Show current bid/ask prices")
    p.add_argument("instruments", nargs="*", default=list(DEFAULT_INSTRUMENTS))

    f = sub.add_parser("fetch", help="Download and cache historical bid/ask candles")
    f.add_argument("--instruments", nargs="+", default=list(DEFAULT_INSTRUMENTS))
    f.add_argument("--granularity", nargs="+", default=["H1", "H4"])
    f.add_argument("--years", type=float, default=2.0)
    f.add_argument("--universe", choices=sorted(UNIVERSES), default=None)

    b = sub.add_parser("backtest", help="Backtest a strategy variant on cached candles")
    b.add_argument("--variant", default="v1", choices=sorted(_strategy_names()))
    b.add_argument("--instruments", nargs="+", default=list(DEFAULT_INSTRUMENTS))
    b.add_argument(
        "--universe",
        choices=sorted(UNIVERSES),
        default=None,
        help="use a pre-registered instrument universe instead of --instruments",
    )
    b.add_argument("--equity", type=float, default=100.0, help="starting equity")
    b.add_argument("--account-ccy", default="GBP")
    b.add_argument("--risk", type=float, default=0.005, help="risk per trade (0.005 = 0.5%%)")
    b.add_argument("--slippage", type=float, default=0.5, help="slippage in pips per fill")
    b.add_argument("--max-units", type=float, default=None)
    b.add_argument("--financing", type=float, default=0.03, help="annual financing charge")
    b.add_argument("--split", type=float, default=0.7, help="in-sample fraction")
    b.add_argument("--trades-csv", default=None, help="write all trades to this CSV")
    b.add_argument("--eval-from", default=None, help="report only trades entered from this date")
    b.add_argument("--eval-to", default=None, help="report only trades entered before this date")
    return parser


_COMMANDS = {
    "account": _cmd_account,
    "prices": _cmd_prices,
    "fetch": _cmd_fetch,
    "instruments": _cmd_instruments,
    "rates": _cmd_rates,
    "live-run": _cmd_live_run,
    "halt": _cmd_halt,
    "morning-report": _cmd_morning_report,
    "backtest-fx-xs": _cmd_fx_xs,
    "crypto-fetch": _cmd_crypto_fetch,
    "backtest-crypto": _cmd_crypto_backtest,
    "crypto-live-run": _cmd_crypto_live_run,
    "crypto-halt": _cmd_crypto_halt,
    "backtest": _cmd_backtest,
}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        settings = Settings()
        return _COMMANDS[args.command](settings, args)
    except ValueError as exc:  # config problems: show a clean message, not a traceback
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
