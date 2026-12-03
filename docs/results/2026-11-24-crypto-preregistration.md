# Pre-registration: crypto trend-following on Coinbase

Written and committed **before** any crypto price history was downloaded. The coins, rules,
costs and pass criteria below are fixed. They will not be changed after seeing results.

## Why
The owner wants to try crypto on their Coinbase account. UK retail traders can only trade spot
crypto (no CFDs, no leverage, in practice no shorting), so this tests **long-only**
trend-following, the approach with the most published support in crypto. It uses the same two
untuned systems tested on 27 markets before (`2026-11-23-tf-results.md`).

## Coins (`COINS`, `src/fxbot/research/crypto.py`)
Coinbase GBP markets trading at least £20,000 a day on 2026-11-24, excluding stablecoins (14):
BTC, ETH, SOL, DOT, LTC, ATOM, ETC, UNI, DOGE, SHIB, ADA, LINK, ALGO, BCH.

## Rules: two untuned systems, daily bars, LONG ONLY
| Variant | Trend filter | Entry | Initial stop | Exit |
|---|---|---|---|---|
| **CR-TURTLE55** (`cr-turtle55`) | Close above EMA(200) | Close above the prior 55-day high | 2 × ATR(20) | Trailing 20-day low, or the stop |
| **CR-CHANDELIER50** (`cr-chandelier50`) | EMA(50) above EMA(100) | Close above the prior 50-day highest close | 3 × ATR(100) | Stop trails at close − 3 × ATR(100) |

These are exactly `tf-turtle55` and `tf-chandelier50` with short signals ignored.

## Data
- Coinbase public daily candles for each coin's **USD** market (longer history than the GBP
  markets), from 2015 or when the coin was listed. A coin joins once its indicators have warmed up.
- Converted to **GBP** with OANDA's GBP/USD daily close, using the latest close known when each
  crypto bar opens. So the backtest trades the GBP prices the live bot would see.

## Settings and costs
- Simulated **£10,000**, **1% risk per trade** (to the stop). **Spot: total position value can't
  exceed equity**, so new entries are shrunk to fit or skipped. No financing.
- Costs per side: **half the coin's current GBP bid/ask spread** (0.04%–0.5%, recorded from
  Coinbase's order book on 2026-11-24) **+ 0.05% slippage + 0.60% Coinbase taker fee**. That's about
  1.3%–2.2% per round trip.

## Test periods
**P1:** trades entered 2016-07-01 → 2021-07-01. **P2:** 2021-07-01 → 2026-11-20.

## Pass criteria. A variant passes only if BOTH P1 and P2 meet all of these:
1. Average R ≥ **+0.10** per trade (after all costs)
2. Profit factor ≥ **1.2**
3. At least **40** trades
4. Max drawdown ≤ **25%**
5. Peak position value ≤ **100%** of equity (holds by construction for spot)

Also, over the full period, **average R must stay positive with the single most profitable coin
removed**.

If both pass, the one with the higher full-period Sharpe ratio is chosen. **Buy-and-hold BTC** is
reported for each period as a benchmark, but isn't a pass criterion.

## If one passes
It's re-checked at the real account size, then (only if the owner wants) a Coinbase API key with
**View + Trade permissions only** and a separate scheduled job are set up, starting small.

## Caveats, read before trusting a pass
- **Survivorship bias:** the coins were picked because they're big and liquid *today*. Coins that
  collapsed or were delisted aren't in the test. This flatters long-only results, so treat a pass
  with extra suspicion.
- P1 starts with very few coins (BTC, then ETH, LTC, BCH, ETC, LINK, ALGO, ATOM as they list).
  Most of the 14 only exist from 2020–21.
- Spreads are today's snapshot. Past spreads (especially 2016–18) were often wider.
- Coinbase stops are stop-limit orders. In a crash they may not fill. The backtest assumes a stop
  fills at the stop, or at the open if price gaps through it.
- Holding coins at an exchange carries counterparty risk.
- GBP/USD is OANDA's cached series to 2026-11-19, carried forward for the last few days.
