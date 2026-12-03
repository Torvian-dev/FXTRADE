"""Position sizing: how many units so that hitting the stop loses a fixed fraction of equity.

Pure and deterministic. The full risk manager (daily loss halt, drawdown halt, exposure
limits, max open positions, kill switch) arrives in phase 3 and wraps this.
"""

from __future__ import annotations

import math


def position_units(
    *,
    equity: float,
    risk_fraction: float,
    entry_price: float,
    stop_price: float,
    quote_to_account: float,
    max_units: float | None = None,
    units_step: float = 1.0,
    min_units: float = 1.0,
) -> float:
    """Units to trade so that a stop-out loses at most ``equity * risk_fraction``.

    Units are rounded **down** to the broker's step (1 for FX, 0.1 or 0.01 for many CFDs), so
    the real risk never exceeds the target. Returns 0 (skip the trade) when inputs are invalid
    or the risk budget doesn't reach the broker's minimum trade size. ``max_units`` is a hard
    cap applied after risk-based sizing.
    """
    values = (equity, risk_fraction, entry_price, stop_price, quote_to_account, units_step)
    if not all(math.isfinite(v) for v in values):
        return 0
    if equity <= 0 or risk_fraction <= 0 or entry_price <= 0 or quote_to_account <= 0:
        return 0
    if units_step <= 0 or min_units < 0:
        raise ValueError("units_step must be positive and min_units non-negative")
    if risk_fraction > 0.05:
        raise ValueError(f"risk_fraction {risk_fraction} is above the 5% hard ceiling")
    stop_distance = abs(entry_price - stop_price)
    if stop_distance <= 0:
        return 0

    loss_per_unit = stop_distance * quote_to_account
    raw = equity * risk_fraction / loss_per_unit
    if max_units is not None:
        raw = min(raw, max_units)
    # Round down to the step; the small epsilon absorbs float error (e.g. 2.9999999 steps).
    steps = math.floor(raw / units_step + 1e-9)
    units = round(steps * units_step, 10)
    if units * loss_per_unit > equity * risk_fraction:  # guard against epsilon rounding up
        units = round((steps - 1) * units_step, 10)
    if units < min_units or units <= 0:
        return 0
    return units
