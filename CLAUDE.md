# CLAUDE.md

Automated trading bots. **FX:** monthly carry across all currencies on OANDA v20
(`src/fxbot/live/runner.py`, workflow `live.yml`). **Crypto:** long-only Turtle 55 on Coinbase
GBP markets (`src/fxbot/live/crypto_runner.py`, workflow `crypto.yml`). Research tools and every test result are in `docs/results/`.
The full design is in `docs/ARCHITECTURE.md`. Read it before making structural changes.

## Safety rules (non-negotiable)
- **Live trading is the target, but never by default.** Code must default to practice. Live needs `OANDA_ENV=live` AND `ALLOW_LIVE_TRADING=true`; never remove or weaken that guard.
- **Risk settings are the owner's.** On 2026-11-23 the owner chose 2% risk per position (the maximum `RiskLimits` allows) and lifted the 1-unit rollout cap. On 2026-11-24 they chose **12 positions** (USD-pair carry plus the best-paying cross pairs filling the remaining slots, **no per-currency concentration limit**) and a **24% cap on total open risk**, after being told it concentrates in short CHF/JPY/SGD and long ZAR and could trip the 10% drawdown halt on a single risk-off day. Plus a 90%-of-NAV margin sanity cap. On 2026-12-03 they raised it to **16 positions at 2% (32% total open risk; code ceiling 35%)** and the **drawdown halt to 15%**, after being told a week like 2026-11-25 scaled to 16 positions would trip a 10% halt. Later on 2026-12-03, before the first live run, they **cut FX to 1% per position, 6 positions, 6% total open risk and a 4% daily-loss stop** (drawdown halt stays 15%), after being told the 16 positions were about three correlated bets (short CHF, short JPY, long USD) and that 32% open risk sat above the 15% halt. They plan to raise risk as results come in; that's their call. The USD-pair picks are capped at half the slots each way so they never exceed the position cap. The sanity caps (10,000 units, position value ≤ 5× NAV) and the loss halts stay. Code and agents never raise limits on their own.
- **Never commit secrets.** API keys come from environment variables only. `.env` is gitignored, and `.env.example` lists names only.
- **Agents never place orders** and never change risk limits or strategy parameters. They write structured outputs to the DB, and deterministic code decides.
- **Owner decision (2026-11-23):** run FX carry live **even though no strategy passed its pre-registered tests**, knowing it's expected to lose roughly its costs. It started at 1 unit per trade and was then resized to 2% risk per position at the owner's request. Don't present it as having an edge. Size changes are the owner's call only.
- **Owner decision (2026-11-24), crypto:** run CR-TURTLE55 live on Coinbase although it failed its pre-registered test on drawdown. Owner's settings in `CRYPTO_LIMITS`: **2% risk per trade, 50% drawdown halt** (sell everything and stop), 10% daily loss blocks new entries, spot only (position value ≤ cash). The owner first asked for 7% risk and chose 2% after seeing that 7% would have hit the 50% halt within a year. Don't present it as having passed.
- **Every order goes through `risk/`** and must carry a stop-loss. For crypto that's a stop-limit sell resting at Coinbase. Don't bypass or weaken risk checks to make a test or backtest pass.
- Changes to `risk/` need tests that try to break the limit being changed.

## Conventions
- Python 3.12, `uv` for dependencies, code in `src/fxbot/`, tests in `tests/` mirroring the source tree.
- Strategy, filter and risk logic are pure and deterministic, with no network calls, so they can run in backtests.
- Unit tests must not hit real APIs. Use the recorded fixtures in `tests/fixtures/`.
- Backtests must include spread (bid/ask candles) and slippage, and report out-of-sample results separately.

## Commands
- Install: `uv sync`
- Test: `uv run pytest`
- Lint/format: `uv run ruff check .` and `uv run ruff format .` (CI runs both, plus `format --check`)
- Crypto live: `uv run fxbot crypto-live-run [--dry-run]`, `uv run fxbot crypto-halt [--resume]`. Needs `COINBASE_API_KEY_NAME` and `COINBASE_API_PRIVATE_KEY` (signing keys can't go in the Claude vault, so they're GitHub secrets only).
- Crypto research: `uv run fxbot crypto-fetch` (public Coinbase data, no keys) and `uv run fxbot backtest-crypto --variant cr-turtle55|cr-chandelier50`.
- CLI: `uv run fxbot account | prices | instruments | fetch [--years N] [--granularity H1 H4 D] [--universe diversified-v1] | backtest [--variant NAME] [--universe U] [--eval-from D --eval-to D] [--risk 0.005] [--trades-csv f]`
- Live data needs the environment's OANDA settings (set on the `fx-trading-bot` cloud environment; the token is injected by the network proxy, so `OANDA_API_TOKEN` is just a placeholder).

## Status
- Phase 3 (risk manager, `risk/manager.py`) and phase 4 (guarded order placement + daily runner, `live/runner.py`, `fxbot live-run [--dry-run]`, `fxbot halt [--resume]`) are done.
- Phase 1 (foundations) is done: config with the live-trading guard, a read-only OANDA client, and the Parquet candle cache.
- Phase 2 (backtester + strategy v1) is done: an event-driven engine (next-bar fills, bid/ask spread, slippage, gap-through stops, GBP conversion), `TrendBreakout`, metrics, and an in-sample/out-of-sample report.
- **No strategy has passed.** Thirteen pre-registered variants have failed: v1 (H1 trend), v2 (H4/D trend, three variants), v3 (fading daily breakouts, two variants), diversified 27-market trend-following (two variants), all-currency carry / momentum / combo (three variants), and Coinbase long-only crypto trend (two variants). CR-TURTLE55 had a positive after-cost edge in both periods but failed on drawdown (~35–40%) and lagged buy-and-hold BTC on Sharpe (`docs/results/2026-11-24-crypto-results.md`). See `docs/results/`. Apart from the owner's carry decision above, no new strategy goes live until it passes pre-registered held-out criteria.
- The FX financing model (`fxbot.rates`) matches OANDA's current rates within ~0.3%/yr for most pairs but is wrong for CNH, SGD, HKD and THB. Treat carry results in those currencies with suspicion.
- Strategy research follows `docs/results/*-preregistration.md`: fix the variants and pass criteria, commit them, then run each variant once. Never tune on out-of-sample data.
