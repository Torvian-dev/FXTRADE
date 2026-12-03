"""Strategy interface shared by the backtester and (from phase 4) the live loop.

A strategy is pure: ``prepare`` adds indicator columns to H1 bars using only data
available at each bar's close; the per-bar methods read one prepared row.
"""

from __future__ import annotations

from enum import IntEnum
from typing import Protocol

import pandas as pd


class Direction(IntEnum):
    LONG = 1
    SHORT = -1


class Strategy(Protocol):
    name: str

    def prepare(self, h1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
        """Return H1 bars with indicator columns. Row t may only use data up to t's close."""
        ...

    def entry_signal(self, row: pd.Series) -> Direction | None:
        """Decision at the bar's close: enter at the next bar's open, or do nothing."""
        ...

    def initial_stop(self, direction: Direction, fill_price: float, row: pd.Series) -> float:
        """Stop-loss price for a new position. ``row`` is the signal bar."""
        ...

    def update_stop(self, direction: Direction, stop: float, row: pd.Series) -> float:
        """New stop at the bar's close. Must never loosen the stop."""
        ...

    # Optional: strategies without a time/condition exit may omit this.
    # def should_exit(self, direction: Direction, bars_held: int, row: pd.Series) -> bool:
    #     """At the bar's close: exit at the next bar's open?"""
