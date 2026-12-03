"""Performance metrics for a slice of a backtest (e.g. in-sample vs out-of-sample)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Metrics:
    start: pd.Timestamp
    end: pd.Timestamp
    start_equity: float
    end_equity: float
    total_return: float
    cagr: float
    max_drawdown: float
    sharpe: float
    trades: int
    trades_per_month: float
    win_rate: float
    profit_factor: float
    avg_r: float
    expectancy: float  # average P/L per trade, account currency

    def as_dict(self) -> dict:
        return asdict(self)


def compute_metrics(
    equity: pd.Series,
    trades: pd.DataFrame,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> Metrics:
    """Metrics over [start, end). Trades are attributed to the slice they were ENTERED in."""
    eq = equity.loc[start:end] if start is not None or end is not None else equity
    if end is not None and len(eq) and eq.index[-1] == end:
        eq = eq.iloc[:-1]
    tr = trades
    if start is not None:
        tr = tr[tr["entry_time"] >= start]
    if end is not None:
        tr = tr[tr["entry_time"] < end]

    start_eq, end_eq = float(eq.iloc[0]), float(eq.iloc[-1])
    years = max((eq.index[-1] - eq.index[0]).total_seconds() / (365.25 * 86400), 1e-9)
    total_return = end_eq / start_eq - 1
    cagr = (end_eq / start_eq) ** (1 / years) - 1 if end_eq > 0 else -1.0

    daily = eq.resample("1D").last().dropna()
    rets = daily.pct_change().dropna()
    sharpe = float(rets.mean() / rets.std() * np.sqrt(252)) if rets.std() > 0 else 0.0
    max_dd = float((eq / eq.cummax() - 1).min())

    n = len(tr)
    wins, losses = tr.loc[tr["pnl"] > 0, "pnl"], tr.loc[tr["pnl"] <= 0, "pnl"]
    gross_loss = -losses.sum()
    profit_factor = float(wins.sum() / gross_loss) if gross_loss > 0 else float("inf")
    months = years * 12

    return Metrics(
        start=eq.index[0],
        end=eq.index[-1],
        start_equity=start_eq,
        end_equity=end_eq,
        total_return=total_return,
        cagr=cagr,
        max_drawdown=max_dd,
        sharpe=sharpe,
        trades=n,
        trades_per_month=n / months if months else 0.0,
        win_rate=len(wins) / n if n else 0.0,
        profit_factor=profit_factor if n else 0.0,
        avg_r=float(tr["r_multiple"].mean()) if n else 0.0,
        expectancy=float(tr["pnl"].mean()) if n else 0.0,
    )
