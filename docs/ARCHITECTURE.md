# fx-trading-bot: Architecture & Build Plan

Status: **draft for review**. No code yet.

## 1. Goals and non-goals

**Goals**
- Fully automated trend-following on the majors basket (EUR/USD, GBP/USD, USD/JPY, AUD/USD), 1-hour bars.
- OANDA v20 REST API on a **live account** (owner's decision). The code still defaults to practice, and live is enabled explicitly via config, never a code change.
- Live rollout starts at **minimum size** under a hard per-trade unit cap, which the owner raises step by step once fills, spreads and behaviour match expectations.
- Claude agents for news/sentiment filtering, economic-calendar watch, daily review, and strategy research.
- Honest measurement: realistic backtests (bid/ask spreads, slippage), out-of-sample testing, then paper trading.
- Runs 24/5 on a small cloud server as a Docker service.

**Non-goals**
- High-frequency or sub-minute trading.
- LLMs placing orders or changing risk limits. Agents advise, and deterministic code decides.
- Guaranteeing profit. The system is built to find out whether the strategy has an edge.

## 2. Architecture

```
                 ┌──────────────────────────── scheduler (every H1 close) ───────────────────────────┐
                 │                                                                                    │
 OANDA API ──► Market Data ──► Strategy ──► Signal ──► Filters ──► Risk Manager ──► Execution ──► OANDA API
 (candles,      (bid/ask H1,     (trend      (intent:    (calendar   (HARD limits,    (orders w/
  pricing)       H4 for trend)    rules)      pair,dir,   blackout,   sizing, kill     stop-loss,
                                              stop)       sentiment)  switch)          reconcile)
                                                             ▲                              │
                                    Agent outputs (DB) ──────┘                              ▼
                                    ▲                                                 Store (SQLite)
   Claude agents (scheduled, out of the trading path):                          trades, signals, equity,
   • Calendar agent  • News/sentiment agent  • Daily review agent  • Research agent   agent outputs, costs
                                                                                            │
                                                                     Notifier (Telegram/email): alerts, daily report
```

**Key rule:** agents run on their own schedules and write **structured, time-limited outputs** to the database. The trading loop reads them as optional inputs. If an agent fails or its output has expired, trading continues on the deterministic rules:
- **Calendar blackout fails closed.** If calendar data is missing, no new entries are allowed within the known fixed-time risk windows.
- **Sentiment fails open.** If sentiment data is missing, the filter is skipped.

## 3. Components

| Module | Responsibility |
|---|---|
| `config/` | Typed settings (pydantic-settings) from env vars. `OANDA_ENV=practice\|live` with **practice as default**; live requires an extra explicit flag. |
| `broker/` | OANDA v20 client: candles (bid/ask), pricing, account, orders, open trades. Retries, rate limiting, request logging. Behind a `Broker` interface so a `SimBroker` can run in backtests. |
| `data/` | Candle fetching, caching to disk (Parquet), gap checks. |
| `strategy/` | `Strategy` interface. First implementation: **trend-following** (below). Pure functions of data, so it's easy to test. |
| `filters/` | Calendar blackout and sentiment gate. These read agent outputs from the DB. |
| `risk/` | Independent, heavily tested hard limits and position sizing. Every order passes through it. |
| `execution/` | Turns approved intents into orders (stop-loss always attached), reconciles state with the broker on startup and each cycle. |
| `backtest/` | Event-driven bar-by-bar engine using the **same** strategy, filters and risk code, plus `SimBroker` with spread and slippage. Reports and walk-forward testing. |
| `agents/` | Claude API agents with structured (JSON-schema) outputs, cost tracking, and prompt and response logging. |
| `store/` | SQLite via SQLAlchemy: signals, orders, trades, equity snapshots, agent outputs, agent costs. |
| `notify/` | Telegram bot (or email): fills, errors, limit breaches, daily report. |
| `app/` | Scheduler and service entrypoint, health check, kill switch (`HALT` flag in the DB, plus a CLI command). |

## 4. Strategy v1: trend-following

- **Trend filter:** trade only in the direction of the H4 trend, where price is above or below the H4 200-EMA.
- **Entry:** H1 Donchian breakout (close beyond the 20-bar high or low) in the trend direction.
- **Stop:** 2 × ATR(14) from entry. **Exit:** trailing stop at the 10-bar opposite Donchian channel, or the stop is hit.
- **Sizing:** volatility-based. The position size is set so that hitting the stop loses exactly the configured risk %.
- All parameters live in config. The research agent can only *propose* changes.

This is a deliberately simple, well-known baseline. The point is to prove the pipeline end to end and measure honestly before getting clever.

## 5. Risk manager (deterministic, proposed defaults)

| Limit | Default |
|---|---|
| Risk per trade | **1%** of equity (owner, 2026-12-03, cut from 2% before the first live run; the code allows at most 2%) |
| Max daily loss | **4%** of start-of-day equity (owner, 2026-12-03; was 2%), which halts new entries until the next day |
| Max drawdown from peak | **15%** (owner, 2026-12-03; was 10%): halts everything and alerts (needs a manual resume) |
| Max open positions | **6** (owner, 2026-12-03; was 16): USD-pair carry (at most half the slots each way), then the best-paying cross pairs fill the free slots. No per-currency limit. |
| Max total open risk | **6%** of equity (6 × 1%, owner, 2026-12-03; was 32%; the code allows at most 35%). Well inside the 15% drawdown halt. |
| Margin | a new position is skipped if margin used would exceed 90% of NAV |
| Stop-loss | required on every order. Orders without one are rejected. |
| Spread guard | skip the entry if the current spread is more than 2× the pair's typical spread |
| Stale data guard | no trading if the latest candle or price is older than expected |
| Kill switch | close all positions or halt entries, via CLI or Telegram command |
| Sanity caps | at most 10,000 units (`MAX_UNITS_PER_TRADE` can lower it), and one position's value ≤ 5× NAV. Both only ever shrink a position. |
| Resizing | at each rebalance, a held position less than half or more than double its correct size is closed and reopened at the right size (only on days when entries are allowed) |
| Stale price / spread | no entry if the price is over 5 minutes old, or the spread is more than 10% of the stop distance |

Implemented in `src/fxbot/risk/manager.py`, with adversarial tests in `tests/risk/test_manager.py`.
Limits trigger *at* the threshold.

## 6. Agents (Claude API)

Models: a cheap, fast model (Claude Haiku) for frequent jobs, and a stronger model (Claude Sonnet) for the daily review and research. Every call logs tokens and cost, and there's a monthly budget cap.

| Agent | Schedule | Input | Output (structured) | Used by |
|---|---|---|---|---|
| Calendar watch | Every few hours plus daily | Economic calendar feed | High-impact events per currency with times, and blackout windows | Blackout filter (no new entries ±30 min, configurable) |
| News/sentiment | Hourly | Headlines from news feeds | Per-pair score −1…+1, confidence, rationale, expiry | Sentiment gate: blocks entries strongly against sentiment |
| Daily review | After NY close | Day's trades, signals, equity, agent outputs | Plain-English report, sent via Telegram/email | You |
| Strategy research | Weekly / on demand | Backtest and live stats | Proposed parameter or strategy changes, with evidence | You. **Never auto-applied.** Proposals are validated by backtest before you approve. |

## 7. Tech stack

Python 3.12 · `uv` for dependencies · `httpx` · `pandas` · `pydantic` / `pydantic-settings` · SQLAlchemy + SQLite · `anthropic` SDK · APScheduler · `structlog` · `pytest` (with recorded API fixtures) · `ruff` · Docker + docker-compose · GitHub Actions CI (lint + tests).

## 8. Repository layout

```
fx-trading-bot/
├── CLAUDE.md
├── README.md
├── pyproject.toml
├── Dockerfile / docker-compose.yml
├── .env.example                 # names only, never real secrets
├── docs/ARCHITECTURE.md
├── src/fxbot/
│   ├── config/  broker/  data/  strategy/  filters/  risk/
│   ├── execution/  backtest/  agents/  store/  notify/  app/
│   └── cli.py                   # backtest, run, halt, report
└── tests/                       # mirrors src; fixtures/ holds recorded API responses
```

## 9. Phased build plan

Each phase ends with passing tests and a commit, and is reviewed before the next one starts.

1. **Foundations:** repo scaffold, config, CI, OANDA client (read-only: candles, pricing, account), and data caching. *Done when:* it can fetch and cache two years of H1 bid/ask candles for all four pairs against the practice API.
2. **Backtester + strategy v1:** SimBroker with spread and slippage, trend strategy, metrics report (win rate, profit factor, max drawdown, Sharpe, trades/month). *Done when:* an in-sample vs out-of-sample report is produced.
3. **Risk manager:** all limits from §5, with adversarial tests that try to break each one. *Done when:* the backtest runs through the risk manager and every limit test passes.
4. **Execution loop:** orders, reconciliation, kill switch, Telegram alerts. This is tested end to end on a practice account first (a free one works), then switched on live at minimum size. *Done when:* it runs unattended on live at minimum size for a week with no errors.
5. **Agents:** calendar watch, then news/sentiment, then daily review, then research. Each one is backtested or shadow-tested (its output is logged but not acted on) before it can affect trades.
6. **Deployment:** Docker image, VPS setup guide, monitoring and health check, backups of the SQLite DB.
7. **Scale-up:** code and security review, then compare live minimum-size results with the backtest. Raise `MAX_UNITS_PER_TRADE` in steps only if live results match expectations.

## 10. Decisions

| Topic | Decision |
|---|---|
| News source | RSS feeds (central banks, major outlets) plus the Finnhub free tier |
| Economic calendar | Finnhub calendar API. We check its coverage and plan limits during phase 5, and fall back to a paid feed if it falls short. |
| Notifications | Telegram bot: alerts, daily report, and `/status` and `/halt` commands restricted to your chat ID |
| VPS provider | Open. Any small Linux VPS works (e.g. Hetzner, DigitalOcean). This is decided in phase 6. |

Secrets needed over time (stored as environment secrets, never in the repo): OANDA live account token and account ID (phase 1), Telegram bot token and chat ID (phase 4), Anthropic API key and Finnhub API key (phase 5).
