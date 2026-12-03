"""Persistent state for the crypto bot: risk bookkeeping plus the positions it manages."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class CryptoPosition:
    coin: str
    size: str  # coin units held by the bot (Decimal as text)
    entry_price: str
    stop_price: str
    stop_order_id: str | None
    entry_time: str


@dataclass
class CryptoState:
    peak_nav: float | None = None
    day: str | None = None
    day_start_nav: float | None = None
    kill_switch: bool = False
    kill_reason: str = ""
    positions: dict[str, CryptoPosition] = field(default_factory=dict)


def load_crypto_state(path: Path) -> CryptoState:
    if not path.exists():
        return CryptoState()
    raw = json.loads(path.read_text())
    positions = {k: CryptoPosition(**v) for k, v in raw.pop("positions", {}).items()}
    return CryptoState(**raw, positions=positions)


def save_crypto_state(state: CryptoState, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(state), indent=2))
    tmp.replace(path)
