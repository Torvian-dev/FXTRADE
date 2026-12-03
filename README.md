# fx-trading-bot

**New here? See [`SETUP.md`](SETUP.md)** for everything needed to run it yourself.

Two automated trading bots plus research tools: **FX carry** on OANDA (all currencies the account can trade) and **long-only crypto trend-following** on Coinbase. Both run daily on GitHub Actions. The code defaults to OANDA's **practice** environment; live trading needs explicit settings.
The design and build phases are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

> Status: both bots are built and can trade live (guarded order placement, risk manager, stop-losses at the broker, daily runs, Discord reports). **None of the 13 strategies tested passed its pre-registered test** (`docs/results/`); see `SETUP.md` before using real money.

## Setup

```bash
uv sync
cp .env.example .env   # then fill in your OANDA practice token and account ID
```

## Usage

```bash
uv run fxbot account                 # account summary
uv run fxbot prices                  # live bid/ask for EUR/USD, GBP/USD, USD/JPY, AUD/USD
uv run fxbot fetch --years 2         # cache 2 years of H1 + H4 bid/ask candles to data/
```

Running `fetch` again only downloads new bars.

## Development

```bash
uv run pytest            # tests (no network; uses fixtures in tests/fixtures/)
uv run ruff check .      # lint
uv run ruff format .     # format
```

## Safety

- Live trading needs **both** `OANDA_ENV=live` and `ALLOW_LIVE_TRADING=true`. Anything else is refused.
- Secrets only come from environment variables. Never commit `.env`.
- Trading involves risk of loss. This project exists to test strategies honestly, not to promise returns.
