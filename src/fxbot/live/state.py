"""Small persistent state the risk limits need between runs (peak NAV, day start, kill switch)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class BotState:
    peak_nav: float | None = None
    day: str | None = None  # UTC date of the first run of the day, YYYY-MM-DD
    day_start_nav: float | None = None
    kill_switch: bool = False
    kill_reason: str = ""
    last_rebalance_month: str | None = None  # YYYY-MM


def load_state(path: Path) -> BotState:
    if not path.exists():
        return BotState()
    return BotState(**json.loads(path.read_text()))


def save_state(state: BotState, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(state), indent=2))
    tmp.replace(path)


def roll_forward(state: BotState, nav: float, today: str) -> BotState:
    """New day → new day-start NAV; the peak only ever rises."""
    if state.day != today or state.day_start_nav is None:
        state = replace(state, day=today, day_start_nav=nav)
    return replace(state, peak_nav=max(state.peak_nav or nav, nav))
