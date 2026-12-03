# Setting up fxbot from scratch

Everything someone needs to run this project themselves. No accounts, keys or personal details
are included. You supply your own.

> **Read first.** None of the 13 strategies tested in `docs/results/` passed its pre-registered
> test. The live FX carry and crypto bots run because their owner chose to run them anyway,
> knowing they're expected to lose roughly their trading costs. This is a research and
> automation project, not a money-maker. Only risk money you can afford to lose.

## 1. Accounts you need

| Account | Needed for | Notes |
|---|---|---|
| **GitHub** (free) | Hosting the code and running the bots daily (GitHub Actions) | Use a **private** repository |
| **OANDA** (live or practice) | The FX bot | Needs v20 REST API access. Start with a **practice** account |
| **Coinbase** *(optional)* | The crypto bot | Advanced Trade; GBP markets |
| **Discord** *(optional)* | Morning report and failure alerts | Any server where you can create a webhook |

## 2. Software (for running or testing it on your own computer)

- **Python 3.12+**
- **uv** (Python package manager): https://docs.astral.sh/uv/
- **git**

```bash
uv sync          # install dependencies
uv run pytest    # 188 tests, no network or keys needed
```

## 3. Secrets and settings

Add these in GitHub under **Settings → Secrets and variables → Actions**. Never commit them.

| Name | Type | Required for | Where to get it |
|---|---|---|---|
| `OANDA_API_TOKEN` | Secret | FX bot, morning report | OANDA → *Manage API Access* → generate token |
| `OANDA_ACCOUNT_ID` | Secret or variable | FX bot, morning report | Your OANDA account number (e.g. `001-004-xxxxxxx-001`) |
| `COINBASE_API_KEY_NAME` | Secret | Crypto bot | Coinbase Developer Platform → API keys (looks like `organizations/…/apiKeys/…`) |
| `COINBASE_API_PRIVATE_KEY` | Secret | Crypto bot | Same key: the whole `-----BEGIN EC PRIVATE KEY-----` block. Choose **ECDSA** |
| `DISCORD_WEBHOOK_URL` | Secret | Discord reports and alerts | Discord → Server Settings → Integrations → Webhooks → Copy URL |
| `MAX_UNITS_PER_TRADE` | Variable *(optional)* | FX bot | A lower sanity cap on units per trade |

**Coinbase key safety:** give it **View + Trade permissions only, never Transfer**, and scope it to
a separate portfolio that holds only the bot's money.

For running locally instead, copy `.env.example` to `.env` and fill it in. `.env` is gitignored.

## 4. Decisions you must make (they're yours, not the code's)

The live bots ship with their original owner's settings. Review them before trading real money:

| Setting | FX default | Crypto default | Where |
|---|---|---|---|
| Risk per position | 1% | 2% | `src/fxbot/risk/manager.py` (`RiskLimits`), `src/fxbot/live/crypto_runner.py` (`CRYPTO_LIMITS`) |
| Max positions | 16 | 14 | same |
| Max total open risk | 32% | 20% | same |
| Daily loss: stop new entries | 2% | 10% | same |
| **Drawdown: sell everything and stop** | **15%** | **50%** | same |
| Margin sanity cap | 90% of NAV | spot only, no leverage | `live/runner.py`, `live/crypto_runner.py` |

Live trading is **off by default**. The code defaults to OANDA's practice environment, and live
orders need both `OANDA_ENV=live` and `ALLOW_LIVE_TRADING=true` (the workflows set these).
To use a practice account, change `OANDA_ENV` to `practice` in `.github/workflows/live.yml`
and `morning-report.yml`.

## 5. Turning it on

1. Create a private GitHub repository and push this code to its `main` branch.
2. Create the state branch the bots save to:
   ```bash
   git checkout --orphan bot-state && git rm -rq --cached . && git clean -fdq
   mkdir -p live && echo "{}" > live/state.json && touch live/log.jsonl
   git add -A && git commit -m "Initial bot state" && git push -u origin bot-state
   git checkout main
   ```
   (`{}` gives an empty state: the first run starts fresh.)
3. Add the secrets from section 3.
4. **Test without trading:** Actions → *Live trading* → Run workflow → **dry-run**. Then
   **dry-run-rebalance** to see exactly what it would buy. Do the same for *Crypto trading*.
5. When you're happy, run **rebalance-now** (FX), or just let the schedules run.

| Workflow | Schedule (UTC) | Manual options |
|---|---|---|
| `live.yml` (FX carry) | 23:15 Sun–Thu, 03:15 Mon–Fri | dry-run, dry-run-rebalance, live-run, rebalance-now, halt, resume |
| `crypto.yml` (crypto trend) | 00:30 and 04:30 daily | dry-run, live-run, halt, resume |
| `morning-report.yml` (Discord) | 06:45 daily | run now |
| `ci.yml` | every push | — |

GitHub can start scheduled jobs hours late. Stop-losses always sit at the broker, so positions
stay protected between runs.

## 6. Research tools (optional)

```bash
uv run fxbot fetch --years 2                      # OANDA candles (needs the OANDA settings)
uv run fxbot backtest --variant v2-d55            # FX trend backtests
uv run fxbot rates && uv run fxbot backtest-fx-xs --variant fx-carry   # all-currency carry
uv run fxbot crypto-fetch && uv run fxbot backtest-crypto --variant cr-turtle55   # crypto
```

Every result and pre-registration is in `docs/results/`. The method: commit the rules and pass
criteria first, then run each variant once.

## 7. Costs

- GitHub Actions: free for this usage (private repos get 2,000 minutes a month).
- OANDA: spreads plus overnight financing (credited or charged per position).
- Coinbase: about 0.4–0.6% per trade at low volumes.
- Nothing in the bots uses an AI service at runtime.
