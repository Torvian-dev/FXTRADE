# Pre-registration: candlestick swing trading (CS)

**Status: DRAFT, awaiting the owner's approval.** Once approved, this file is committed with
the status changed to "approved", and nothing below may change after that. The variants,
test sets and pass criteria are then fixed. Each variant is run **once**.

Written before any candlestick pattern has been measured on any data. The price history of
the pairs below was used for earlier, unrelated strategies (v1–v3 trend and breakout tests),
but no pattern statistics have been looked at.

## Hypothesis
Two classic reversal candles, **engulfing** and **pin bar**, mark points where a pullback
inside a trend ends. When one appears **in the direction of the main trend** and **near a
recent swing low (longs) or high (shorts)**, price moves on average far enough in the trend's
direction to reach 2× the risk before the stop, often enough to profit after OANDA's real costs.

Most published studies find candlestick patterns on their own have little or no value after
costs. This test only asks whether the filtered version (trend + location) does better. The
prior is that it probably doesn't.

## Definitions
All pattern and indicator calculations use **mid** candles, (bid + ask) / 2, of the signal
timeframe. Fills use real bid/ask (see Common settings). For a candle: O, H, L, C;
body = |C − O|; range = H − L; ATR = ATR(14) of the signal timeframe; EMA = EMA(200) of closes.

**Bullish engulfing** (candle t):
1. Candle t−1 is bearish (C < O) and candle t is bullish (C > O).
2. O[t] ≤ C[t−1] and C[t] ≥ O[t−1] (t's body covers t−1's body).
3. body[t] ≥ 0.3 × ATR (ignores tiny candles).

**Bearish engulfing:** the mirror image: t−1 bullish, t bearish, O[t] ≥ C[t−1], C[t] ≤ O[t−1],
body[t] ≥ 0.3 × ATR.

**Bullish pin bar** (candle t):
1. Lower wick, min(O, C) − L, ≥ 0.6 × range.
2. Close in the top third: C ≥ L + (2/3) × range.
3. range ≥ 1.0 × ATR.

**Bearish pin bar:** the mirror image: upper wick, H − max(O, C), ≥ 0.6 × range; close in the
bottom third, C ≤ H − (2/3) × range; range ≥ 1.0 × ATR.

**Trend filter:** longs only if C[t] > EMA; shorts only if C[t] < EMA.

**Location filter:** longs only if L[t] ≤ (lowest low of the previous 20 candles) + 0.5 × ATR.
Shorts only if H[t] ≥ (highest high of the previous 20 candles) − 0.5 × ATR.

A signal needs the pattern **and** both filters on the same closed candle.

## Variants

| Variant | Timeframe | Pattern |
|---|---|---|
| **CS-ENGULF-H4** | 4-hour | Engulfing (bullish → long, bearish → short) |
| **CS-PIN-H4** | 4-hour | Pin bar (bullish → long, bearish → short) |
| **CS-PIN-D** | Daily (OANDA's daily candle) | Pin bar (bullish → long, bearish → short) |

## Trade rules (identical for all variants)
- **Entry:** at the open of the first hourly bar after the signal candle closes.
- **Stop:** fixed, never moved.
  - Long: L[t] − 0.1 × ATR. Short: H[t] + 0.1 × ATR.
  - If that's closer to the fill than 0.5 × ATR, the stop is placed 0.5 × ATR from the fill.
- **R:** the distance from fill to stop.
- **Target:** at each hourly close, if the mid close is at least 2R in the trade's favour,
  exit at the next hourly open. Checked on closes, not as a resting order, so the exit price
  can be better or worse than exactly 2R.
- **Time exit:** after 10 signal candles (40 hours for H4, 10 trading days for D), exit at
  the next hourly open, unless the stop or target ended the trade first.
- **One position per pair.** A signal on a pair that already has an open trade is ignored.

## Pairs and test sets

| Test | Pairs | Trades entered in |
|---|---|---|
| **A** | EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF, NZD/USD | 2006-01-01 → 2015-12-31 |
| **B** | Same 7 pairs | 2016-01-01 → 2026-11-30 |

The backtest runs over all downloaded data so the indicators warm up, but only trades
**entered** inside each window count. The 7 pairs are traded together as one basket per test.

If OANDA's history doesn't give Test A at least 8 years of trades after warm-up, Test A is
recorded as "insufficient data" and **no variant can pass**.

## Common settings (same as v3)
GBP account, £100 start, 0.5% risk per trade, real OANDA bid/ask on every fill, 0.5 pip slippage
per fill, overnight financing charged at 3% a year of position value (never credited).

## Pass criteria
A variant passes only if **both** Test A and Test B meet **all** of these:
1. Average R ≥ **+0.10** per trade
2. Profit factor ≥ **1.2**
3. At least **100** trades
4. Max drawdown ≤ **25%**
5. **Not one pair's luck:** with the single most profitable pair removed, average R is still ≥ **+0.05**

## What happens next
- **No variant passes:** the candlestick idea is rejected. There's no tuning of patterns,
  filters, target or hold time after seeing results. A new idea needs a new pre-registration.
- **One or more pass:** results never pick between them. Every passing variant goes to an OANDA
  **practice** account for 4–8 weeks, then a separate live sub-account at 0.25–0.5% risk per trade.
  The owner decides which, if any, goes live, based on practice results.
- A live version needs its own runner and a schedule that fires within about an hour of each
  4-hour close. GitHub Actions can be late, so this may need another host.

## Caveats
- 3 variants × 2 tests. Requiring both tests and the pair check to pass makes a lucky pass much
  less likely, but not impossible.
- Thirteen earlier variants on this account failed. A pass earns a practice trial, not trust.
- The target is checked on hourly closes, which is slightly conservative compared with a
  resting take-profit order.
