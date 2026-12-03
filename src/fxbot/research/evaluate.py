"""Pass/fail evaluation of a backtest against pre-registered criteria."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from fxbot.backtest import BacktestResult, build_window_report, compute_metrics


@dataclass(frozen=True)
class Criteria:
    min_avg_r: float = 0.10
    min_profit_factor: float = 1.2
    min_trades: int = 100
    max_drawdown: float = 0.25
    max_margin: float = 1.0


def _ts(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz="UTC")


def evaluate(
    result: BacktestResult,
    periods: dict[str, tuple[str, str]],
    criteria: Criteria,
    group_of: dict[str, str] | None = None,
) -> tuple[bool, list[str]]:
    """Return (passed, report lines). Every period must meet every criterion.

    With ``group_of`` (instrument -> group), full-period average R must also stay positive
    with the single most profitable group removed.
    """
    lines, passed = [], True
    for label, (a, b) in periods.items():
        lines += ["", f"=== {label}", build_window_report(result, a, b)]
    lines += ["", "=== Criteria"]
    for label, (a, b) in periods.items():
        m = compute_metrics(result.equity, result.trades, start=_ts(a), end=_ts(b))
        ex = result.exposure
        peak_margin = float(ex.loc[_ts(a) : _ts(b), "margin_used"].max()) if ex is not None else 0
        checks = {
            f"avgR>={criteria.min_avg_r}": m.avg_r >= criteria.min_avg_r,
            f"PF>={criteria.min_profit_factor}": m.profit_factor >= criteria.min_profit_factor,
            f"trades>={criteria.min_trades}": m.trades >= criteria.min_trades,
            f"maxDD<={criteria.max_drawdown:.0%}": m.max_drawdown >= -criteria.max_drawdown,
            f"margin<={criteria.max_margin:.0%}": peak_margin <= criteria.max_margin,
        }
        passed &= all(checks.values())
        lines.append(
            f"{label}: avgR {m.avg_r:+.3f} PF {m.profit_factor:.2f} trades {m.trades} "
            f"maxDD {m.max_drawdown:.1%} peak margin {peak_margin:.0%} Sharpe {m.sharpe:.2f} -> "
            + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in checks.items())
        )
    if group_of:
        start = min(_ts(a) for a, _ in periods.values())
        end = max(_ts(b) for _, b in periods.values())
        tr = result.trades[(result.trades.entry_time >= start) & (result.trades.entry_time < end)]
        groups = tr.instrument.map(group_of)
        best = tr.groupby(groups).pnl.sum().idxmax() if len(tr) else None
        rest = tr[groups != best]
        ok = len(rest) > 0 and rest.r_multiple.mean() > 0
        passed &= ok
        lines.append(
            f"Full period without best group ({best}): avgR "
            f"{rest.r_multiple.mean() if len(rest) else float('nan'):+.3f} -> "
            f"{'PASS' if ok else 'FAIL'}"
        )
    lines.append(f"OVERALL: {'PASS' if passed else 'FAIL'}")
    return passed, lines
