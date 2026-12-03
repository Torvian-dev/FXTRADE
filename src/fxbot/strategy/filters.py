"""Strategy wrappers."""

from __future__ import annotations

import pandas as pd

from fxbot.strategy.base import Direction


class LongOnly:
    """Passes through a strategy's LONG entries only (spot crypto: no short selling)."""

    def __init__(self, inner, name: str | None = None) -> None:
        self.inner = inner
        self.name = name or f"{inner.name}_long_only"
        self.params = getattr(inner, "params", None)

    def prepare(self, h1: pd.DataFrame, h4: pd.DataFrame) -> pd.DataFrame:
        return self.inner.prepare(h1, h4)

    def entry_signal(self, row: pd.Series) -> Direction | None:
        sig = self.inner.entry_signal(row)
        return sig if sig is Direction.LONG else None

    def initial_stop(self, direction: Direction, fill_price: float, row: pd.Series) -> float:
        return self.inner.initial_stop(direction, fill_price, row)

    def update_stop(self, direction: Direction, stop: float, row: pd.Series) -> float:
        return self.inner.update_stop(direction, stop, row)
