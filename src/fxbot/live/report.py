"""Morning report for the FX bot: a read-only snapshot formatted for Discord.

Takes a fresh dry-run snapshot (it never places orders or saves state) and compares the balance
with the bot's own log. The text stays under Discord's 2,000-character message limit.
"""

from __future__ import annotations

import contextlib
import json
import math
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fxbot.live.runner import run_daily
from fxbot.risk import RiskLimits

DISCORD_LIMIT = 1900


def _log_entries(log_path: Path) -> list[dict]:
    if not log_path.exists():
        return []
    out = []
    for line in log_path.read_text().splitlines():
        try:
            d = json.loads(line)
            d["_t"] = datetime.fromisoformat(d["time"])
            out.append(d)
        except (ValueError, KeyError):
            continue
    return out


def morning_report(client, *, state_path: Path, log_path: Path, now: datetime | None = None,
                   limits: RiskLimits | None = None, **run_kwargs) -> str:  # fmt: skip
    now = now or datetime.now(UTC)
    limits = limits or RiskLimits.from_env()
    with tempfile.TemporaryDirectory() as tmp:  # the snapshot's own log entry is thrown away
        r = run_daily(client, state_path=state_path, log_path=Path(tmp) / "x.jsonl",
                      limits=limits, now=now, dry_run=True, **run_kwargs)  # fmt: skip
    entries = [e for e in _log_entries(log_path) if not e.get("dry_run")]
    start_nav = entries[0]["nav"] if entries else None
    day_ago = [e for e in entries if e["_t"] <= now - timedelta(hours=20)]
    prev = day_ago[-1] if day_ago else (entries[0] if entries else None)
    overnight = [e for e in entries if e["_t"] > now - timedelta(hours=12)]

    def change(old: float | None) -> str:
        if not old:
            return "n/a"
        d = r.nav - old
        return f"{'+' if d >= 0 else '−'}£{abs(d):.2f} ({d / old:+.2%})"

    peak = None
    with contextlib.suppress(OSError, ValueError):
        peak = json.loads(state_path.read_text()).get("peak_nav")
    halt_at = (peak or r.nav) * (1 - limits.max_drawdown)

    lines = [
        f"**FX bot: morning report** ({now:%a %d %b %Y, %H:%M} UTC)",
        f"Balance **£{r.nav:,.2f}**: {change(prev['nav'] if prev else None)} since "
        f"{prev['_t']:%a %H:%M} UTC" if prev else f"Balance **£{r.nav:,.2f}**",
        f"Since start (£{start_nav:,.2f}): {change(start_nav)}" if start_nav else "",
        f"Status: {r.status}" + (f" ({r.status_reason})" if r.status_reason else "")
        + f". {len(r.positions)} positions. Drawdown halt at £{halt_at:,.2f}",
        "Overnight runs: " + (", ".join(f"{e['_t']:%H:%M} {e['status']}" for e in overnight)
                              if overnight else "none recorded in the last 12h (check Actions)"),
    ]  # fmt: skip
    if r.positions:
        rows = ["Pair     Side   P/L £  To stop  ATRs  £/day"]
        for p in sorted(r.positions, key=lambda p: p["pl_gbp"]):
            atrs = p["to_stop_atr"]
            rows.append(
                f"{p['instrument']:<8} {p['side']:<5} {p['pl_gbp']:>+6.2f} "
                f"{p['to_stop_pct']:>6.2f}% {atrs if math.isfinite(atrs) else 0:>5.1f} "
                f"{p['financing_gbp_day']:>+6.3f}"
            )
        total_pl = sum(p["pl_gbp"] for p in r.positions)
        total_fin = sum(p["financing_gbp_day"] for p in r.positions)
        rows.append(f"Total          {total_pl:>+6.2f}                {total_fin:>+6.3f}")
        lines += ["```", *rows, "```"]
        close = [p["instrument"] for p in r.positions if p["to_stop_atr"] < 1]
        if close:
            lines.append(f"⚠️ Within 1 ATR of the stop: {', '.join(close)}")
    if r.carry_now.get("would_close"):
        lines.append(f"Next rebalance would close: {', '.join(r.carry_now['would_close'])}")
    if r.snapshot_error:
        lines.append(f"(snapshot problem: {r.snapshot_error})")
    text = "\n".join(line for line in lines if line)
    return text if len(text) <= DISCORD_LIMIT else text[: DISCORD_LIMIT - 20] + "\n…(truncated)"
