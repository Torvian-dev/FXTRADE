from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from fxbot.broker import OandaClient

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


def make_client(handler: Callable[[httpx.Request], httpx.Response], **kwargs: Any) -> OandaClient:
    return OandaClient(
        "test-token",
        "101-004-1234567-001",
        "https://api-fxpractice.oanda.com",
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
        **kwargs,
    )


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000000000Z")


def parse(value: str) -> datetime:
    return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)


class FakeCandleServer:
    """Simulates OANDA's /candles endpoint over a synthetic H1 series.

    Weekdays only (FX is closed at weekends), honours from/count/includeFirst,
    and marks the final bar incomplete, like the live API.
    """

    def __init__(self, start: datetime, hours: int, *, step: timedelta = timedelta(hours=1)):
        times, t = [], start
        while len(times) < hours:
            if t.weekday() < 5:
                times.append(t)
            t += step
        self.times = times
        self.requests: list[httpx.Request] = []

    def candle(self, i: int, t: datetime) -> dict[str, Any]:
        mid = 1.08 + i * 0.0001
        return {
            "complete": i < len(self.times) - 1,
            "volume": 100 + i,
            "time": fmt(t),
            "bid": {k: f"{mid - 0.00006:.5f}" for k in "ohlc"},
            "ask": {k: f"{mid + 0.00006:.5f}" for k in "ohlc"},
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        params = request.url.params
        start = parse(params["from"])
        count = int(params["count"])
        include_first = params.get("includeFirst", "true") == "true"
        # Like the real API: the window is `count` candles from `from`, and
        # includeFirst=false drops the first one (so the page has count - 1).
        idx = [i for i, t in enumerate(self.times) if t >= start][:count]
        if not include_first and idx and self.times[idx[0]] == start:
            idx = idx[1:]
        return httpx.Response(200, json={"candles": [self.candle(i, self.times[i]) for i in idx]})


@pytest.fixture
def no_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate Settings from the real environment and any local .env file."""
    for var in (
        "OANDA_ENV",
        "OANDA_API_TOKEN",
        "OANDA_ACCOUNT_ID",
        "ALLOW_LIVE_TRADING",
        "FXBOT_DATA_DIR",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)
