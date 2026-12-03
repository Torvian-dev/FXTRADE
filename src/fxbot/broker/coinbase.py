"""Read-only client for Coinbase Advanced Trade's PUBLIC market data (no keys, no account).

Used for research: daily candles for backtests. It can't log in, read balances or trade.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pandas as pd

log = logging.getLogger(__name__)

BASE_URL = "https://api.coinbase.com"
MAX_CANDLES = 300  # the API allows 350 per request; stay under it
_RETRY = {429, 500, 502, 503, 504}


class CoinbasePublic:
    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int = 4,
        pause: float = 0.15,
    ) -> None:
        self._http = httpx.Client(base_url=BASE_URL, timeout=30, transport=transport)
        self._sleep, self._max_retries, self._pause = sleep, max_retries, pause

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> CoinbasePublic:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _get(self, path: str, params: dict) -> dict:
        for attempt in range(self._max_retries + 1):
            resp = self._http.get(path, params=params)
            if resp.status_code < 400:
                return resp.json()
            if resp.status_code not in _RETRY or attempt == self._max_retries:
                raise RuntimeError(f"Coinbase API error {resp.status_code}: {resp.text[:200]}")
            log.warning("Coinbase returned %s, retrying", resp.status_code)
            self._sleep(2**attempt)
        raise AssertionError("unreachable")

    def daily_candles(self, product: str, start: datetime, end: datetime) -> pd.DataFrame:
        """Daily OHLCV (UTC midnight bars) from ``start`` to ``end``, oldest first."""
        rows: dict[int, dict] = {}
        window = timedelta(days=MAX_CANDLES)
        t = start
        while t < end:
            t2 = min(t + window, end)
            data = self._get(
                f"/api/v3/brokerage/market/products/{product}/candles",
                {"start": int(t.timestamp()), "end": int(t2.timestamp()), "granularity": "ONE_DAY"},
            )
            for c in data.get("candles", []):
                rows[int(c["start"])] = c
            t = t2
            self._sleep(self._pause)
        if not rows:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        df = pd.DataFrame(
            [
                {
                    "time": datetime.fromtimestamp(k, UTC),
                    **{f: float(v[f]) for f in ("open", "high", "low", "close", "volume")},
                }
                for k, v in sorted(rows.items())
            ]
        ).set_index("time")
        df.index = pd.DatetimeIndex(df.index, name="time")
        # Drop today's still-forming bar.
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        return df[df.index < today]
