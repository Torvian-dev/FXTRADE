"""Plain-text backtest report with in-sample / out-of-sample split."""

from __future__ import annotations

import pandas as pd

from fxbot.backtest.engine import BacktestResult
from fxbot.backtest.metrics import Metrics, compute_metrics


def split_time(equity: pd.Series, in_sample_fraction: float) -> pd.Timestamp:
    if not 0 < in_sample_fraction < 1:
        raise ValueError("in_sample_fraction must be between 0 and 1")
    return equity.index[int(len(equity) * in_sample_fraction)]


def _row(label: str, m: Metrics, ccy: str) -> list[str]:
    return [
        label,
        f"{m.start:%Y-%m-%d} → {m.end:%Y-%m-%d}",
        f"{m.start_equity:,.2f} → {m.end_equity:,.2f} {ccy}",
        f"{m.total_return:+.1%}",
        f"{m.cagr:+.1%}",
        f"{m.max_drawdown:.1%}",
        f"{m.sharpe:.2f}",
        f"{m.trades} ({m.trades_per_month:.1f}/mo)",
        f"{m.win_rate:.0%}",
        "∞" if m.profit_factor == float("inf") else f"{m.profit_factor:.2f}",
        f"{m.avg_r:+.2f}",
    ]


HEADERS = [
    "Period", "Dates", "Equity", "Return", "CAGR", "Max DD", "Sharpe",
    "Trades", "Win %", "Profit factor", "Avg R",
]  # fmt: skip


def build_report(result: BacktestResult, in_sample_fraction: float = 0.7) -> str:
    cfg, eq, tr = result.config, result.equity, result.trades
    cut = split_time(eq, in_sample_fraction)
    rows = [
        _row("In-sample", compute_metrics(eq, tr, end=cut), cfg.account_ccy),
        _row("Out-of-sample", compute_metrics(eq, tr, start=cut), cfg.account_ccy),
        _row("Full period", compute_metrics(eq, tr), cfg.account_ccy),
    ]
    table = _table(HEADERS, rows)

    by_inst = (
        tr.groupby("instrument")
        .agg(
            trades=("pnl", "size"),
            pnl=("pnl", "sum"),
            win_rate=("pnl", lambda s: (s > 0).mean()),
            avg_r=("r_multiple", "mean"),
        )
        .reset_index()
        if len(tr)
        else pd.DataFrame(columns=["instrument", "trades", "pnl", "win_rate", "avg_r"])
    )
    inst_rows = [
        [r.instrument, str(r.trades), f"{r.pnl:+,.2f}", f"{r.win_rate:.0%}", f"{r.avg_r:+.2f}"]
        for r in by_inst.itertuples()
    ]
    exits = tr["exit_reason"].value_counts().to_dict() if len(tr) else {}

    lines = [
        f"Strategy: {result.strategy}",
        f"Account: {cfg.account_ccy}, start equity {cfg.initial_equity:,.2f}, "
        f"risk {cfg.risk_fraction:.2%}/trade, slippage {cfg.slippage_pips} pips/fill, "
        f"{_financing_label(result)}"
        + (f", max {cfg.max_units} units/trade" if cfg.max_units else ""),
        f"Split: first {in_sample_fraction:.0%} in-sample, rest out-of-sample (cut {cut:%Y-%m-%d})",
        "",
        table,
        "",
        _table(["Instrument", "Trades", f"P/L ({cfg.account_ccy})", "Win %", "Avg R"], inst_rows),
        "",
        f"Exit reasons: {exits}. Signals skipped (below minimum size): {result.skipped_signals}",
        *exposure_lines(result),
        "Not modelled: margin limits (measured only), phase 3 risk limits.",
    ]
    return "\n".join(lines)


def build_window_report(result: BacktestResult, eval_from: str | None, eval_to: str | None) -> str:
    """Report on one evaluation window only (e.g. a held-out period).

    The backtest runs over all the data (so indicators are warmed up), but only trades
    ENTERED inside [eval_from, eval_to) count.
    """
    cfg, eq, tr = result.config, result.equity, result.trades
    start = pd.Timestamp(eval_from, tz="UTC") if eval_from else None
    end = pd.Timestamp(eval_to, tz="UTC") if eval_to else None
    m = compute_metrics(eq, tr, start=start, end=end)
    window = tr
    if start is not None:
        window = window[window["entry_time"] >= start]
    if end is not None:
        window = window[window["entry_time"] < end]
    inst_rows = [
        [inst, str(len(g)), f"{g.pnl.sum():+,.2f}", f"{(g.pnl > 0).mean():.0%}",
         f"{g.r_multiple.mean():+.2f}"]
        for inst, g in window.groupby("instrument")
    ]  # fmt: skip
    exits = window["exit_reason"].value_counts().to_dict() if len(window) else {}
    return "\n".join(
        [
            f"Strategy: {result.strategy}",
            f"Account: {cfg.account_ccy}, start equity {cfg.initial_equity:,.2f}, "
            f"risk {cfg.risk_fraction:.2%}/trade, slippage {cfg.slippage_pips} pips/fill, "
            f"{_financing_label(result)}",
            f"Evaluation window: {eval_from or 'start'} → {eval_to or 'end'} (entries only)",
            "",
            _table(HEADERS, [_row("Window", m, cfg.account_ccy)]),
            "",
            _table(
                ["Instrument", "Trades", f"P/L ({cfg.account_ccy})", "Win %", "Avg R"], inst_rows
            ),
            "",
            f"Exit reasons: {exits}. "
            f"Signals skipped (below minimum size, whole run): {result.skipped_signals}",
            *exposure_lines(result, start, end),
        ]
    )


def _financing_label(result: BacktestResult) -> str:
    if "financing: rate-differential model" in result.notes:
        return "financing: rate differential minus OANDA markup"
    return f"financing {result.config.financing_annual:.1%}/yr"


def exposure_lines(
    result: BacktestResult, start: pd.Timestamp | None = None, end: pd.Timestamp | None = None
) -> list[str]:
    """Peak/average open positions, margin use and open risk, plus P/L by asset class."""
    lines: list[str] = []
    ex = result.exposure
    if ex is not None and len(ex):
        ex = ex.loc[start:end] if start is not None or end is not None else ex
        lines.append(
            f"Exposure: open positions avg {ex.open_positions.mean():.1f} / max "
            f"{ex.open_positions.max():.0f}; margin used avg {ex.margin_used.mean():.0%} / max "
            f"{ex.margin_used.max():.0%} of equity; open risk to stops avg "
            f"{ex.open_risk.mean():.1%} / max {ex.open_risk.max():.1%} of equity"
        )
    classes, tr = result.instrument_classes, result.trades
    if classes and len(tr):
        if start is not None:
            tr = tr[tr["entry_time"] >= start]
        if end is not None:
            tr = tr[tr["entry_time"] < end]
        rows = [
            [cls, str(len(g)), f"{g.pnl.sum():+,.2f}", f"{(g.pnl > 0).mean():.0%}",
             f"{g.r_multiple.mean():+.2f}"]
            for cls, g in tr.assign(asset_class=tr.instrument.map(classes)).groupby("asset_class")
        ]  # fmt: skip
        lines += ["", _table(["Asset class", "Trades", "P/L", "Win %", "Avg R"], rows)]
    return lines


def _table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    sep = "  ".join("-" * w for w in widths)
    return "\n".join([fmt.format(*headers), sep, *(fmt.format(*r) for r in rows)])
