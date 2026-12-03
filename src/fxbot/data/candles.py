"""Candle caching to Parquet, incremental updates, and gap detection."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

import pandas as pd

from fxbot.broker.models import Candle

COLUMNS = [
    "bid_o", "bid_h", "bid_l", "bid_c",
    "ask_o", "ask_h", "ask_l", "ask_c",
    "volume",
]  # fmt: skip

_GRANULARITY = {
    "M1": timedelta(minutes=1),
    "M5": timedelta(minutes=5),
    "M15": timedelta(minutes=15),
    "M30": timedelta(minutes=30),
    "H1": timedelta(hours=1),
    "H4": timedelta(hours=4),
    "D": timedelta(days=1),
}


def granularity_delta(granularity: str) -> timedelta:
    try:
        return _GRANULARITY[granularity]
    except KeyError:
        raise ValueError(f"Unsupported granularity: {granularity}") from None


class CandleSource(Protocol):
    def iter_candles(
        self, instrument: str, granularity: str, *, start: datetime, end: datetime | None = None
    ) -> Iterable[Candle]: ...


def candles_to_frame(candles: Iterable[Candle]) -> pd.DataFrame:
    """Complete candles → DataFrame indexed by UTC open time, float prices."""
    rows = [
        {
            "time": c.time,
            "bid_o": float(c.bid.o),
            "bid_h": float(c.bid.h),
            "bid_l": float(c.bid.l),
            "bid_c": float(c.bid.c),
            "ask_o": float(c.ask.o),
            "ask_h": float(c.ask.h),
            "ask_l": float(c.ask.l),
            "ask_c": float(c.ask.c),
            "volume": c.volume,
        }  # fmt: skip
        for c in candles
        if c.complete
    ]
    if not rows:
        return _empty_frame()
    df = pd.DataFrame(rows).set_index("time")
    df.index = pd.DatetimeIndex(df.index, tz="UTC", name="time")
    return df[COLUMNS].sort_index()


def _empty_frame() -> pd.DataFrame:
    df = pd.DataFrame(columns=COLUMNS, dtype="float64")
    df["volume"] = df["volume"].astype("int64")
    df.index = pd.DatetimeIndex([], tz="UTC", name="time")
    return df


def find_gaps(
    df: pd.DataFrame, granularity: str, *, max_gap: timedelta | None = None
) -> pd.DataFrame:
    """Return gaps between consecutive candles larger than ``max_gap``.

    FX closes at weekends, and for an extra day at Christmas/New Year. Daily bars also
    shift by an hour in the weeks when US and EU clocks change on different dates. The
    default threshold (4 days 2 hours) flags real missing data but none of those closures.
    """
    if max_gap is None:
        max_gap = max(timedelta(days=4, hours=2), granularity_delta(granularity) * 2)
    if len(df) < 2:
        return pd.DataFrame(columns=["start", "end", "gap"])
    times = df.index.to_series()
    deltas = times.diff()
    mask = deltas > max_gap
    return pd.DataFrame(
        {"start": times.shift(1)[mask], "end": times[mask], "gap": deltas[mask]}
    ).reset_index(drop=True)


class CandleStore:
    """Parquet cache: one file per (instrument, granularity) under ``root``."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def path(self, instrument: str, granularity: str) -> Path:
        return self.root / "candles" / granularity / f"{instrument}.parquet"

    def load(self, instrument: str, granularity: str) -> pd.DataFrame:
        path = self.path(instrument, granularity)
        if not path.exists():
            return _empty_frame()
        return pd.read_parquet(path)

    def save(self, instrument: str, granularity: str, df: pd.DataFrame) -> None:
        path = self.path(instrument, granularity)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".parquet.tmp")
        df.to_parquet(tmp)
        tmp.replace(path)  # atomic: never leave a half-written cache

    def update(
        self,
        source: CandleSource,
        instrument: str,
        granularity: str,
        *,
        start: datetime,
        end: datetime | None = None,
    ) -> pd.DataFrame:
        """Fetch only what's missing and merge it into the cache.

        If the cache already covers ``start``, fetching resumes after the last cached bar.
        If ``start`` is earlier than the cache, the earlier range is backfilled too.
        """
        cached = self.load(instrument, granularity)
        step = granularity_delta(granularity)
        new_frames = []

        if cached.empty:
            new_frames.append(
                candles_to_frame(source.iter_candles(instrument, granularity, start=start, end=end))
            )
        else:
            first, last = cached.index[0].to_pydatetime(), cached.index[-1].to_pydatetime()
            if start < first:
                new_frames.append(
                    candles_to_frame(
                        source.iter_candles(instrument, granularity, start=start, end=first)
                    )
                )
            if end is None or end > last + step:
                new_frames.append(
                    candles_to_frame(
                        source.iter_candles(instrument, granularity, start=last + step, end=end)
                    )
                )

        frames = [f for f in (cached, *new_frames) if not f.empty]
        merged = pd.concat(frames) if frames else _empty_frame()
        merged = merged[~merged.index.duplicated(keep="last")].sort_index()
        self.save(instrument, granularity, merged)
        return merged
