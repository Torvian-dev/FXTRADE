import json
from datetime import timedelta

from fxbot.live.report import DISCORD_LIMIT, morning_report
from fxbot.live.state import BotState, save_state
from tests.live.test_runner import NOW, PAIRS, FakeBroker, trade


def test_morning_report_is_read_only_and_fits_discord(tmp_path):
    later = NOW + timedelta(days=1)
    save_state(BotState(peak_nav=101.0, last_rebalance_month="2026-12"), tmp_path / "state.json")
    log = tmp_path / "log.jsonl"
    entries = [
        {"time": (later - timedelta(hours=26)).isoformat(), "dry_run": False, "nav": 100.0,
         "status": "ok"},
        {"time": (later - timedelta(hours=8)).isoformat(), "dry_run": False, "nav": 99.8,
         "status": "ok"},
        {"time": (later - timedelta(hours=4)).isoformat(), "dry_run": False, "nav": 99.9,
         "status": "ok"},
    ]  # fmt: skip
    log.write_text("\n".join(json.dumps(e) for e in entries) + "\n")
    before = log.read_text()
    b = FakeBroker(trades=[trade("USD_TRY", -10, "A"), trade("USD_JPY", 3, "B")], now=later)
    text = morning_report(
        b,
        state_path=tmp_path / "state.json",
        log_path=log,
        now=later,
        pairs=PAIRS,
        n_long=1,
        n_short=2,
    )
    assert b.orders == [] and b.closed == []  # never trades
    assert log.read_text() == before  # never writes to the bot's log
    assert "Balance **£100.00**" in text and "since" in text
    assert "USD_TRY" in text and "USD_JPY" in text and "Total" in text
    assert "Overnight runs:" in text and "ok" in text
    assert "Drawdown halt at £85.85" in text  # 15% below the £101 peak
    assert len(text) <= DISCORD_LIMIT
