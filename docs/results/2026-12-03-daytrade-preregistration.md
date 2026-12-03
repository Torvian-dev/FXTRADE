# Pre-registration: day trading (DT)

**Status: DRAFT, awaiting the owner's approval.** Once approved, this file is committed with
the status changed to "approved", and nothing below may change after that. The variants,
test sets and pass criteria are then fixed. Each variant is run **once**.

This replaces an earlier swing-trading draft (4-hour and daily candlesticks), which the owner
dropped before approval and before any test was run.

Written before any of these signals has been measured on any data. The hourly price history of
the pairs below was used for earlier, unrelated strategies (v1 hourly trend), but no candlestick
or session-range statistics have been looked at.

The live carry bot (`live/runner.py`, `live.yml`) is not touched by this work. A day-trading bot,
if any variant passes, gets its own code, workflow and OANDA sub-account.

## Hypotheses
1. **Candlesticks:** engulfing and pin-bar candles on hourly charts, taken only **in the trend's
   direction**, **near a recent swing low or high**, and **during London and New York hours**,
   mark the end of intraday pullbacks. Price goes on to reach 1.5× the risk before the stop
   often enough to profit after OANDA's real costs.
2. **London open breakout:** the quiet Asian-session range is often broken when London opens,
   and a break tends to carry on far enough to profit after costs.

Most published studies find simple candlestick patterns have little or no value after costs.
The project's earlier hourly trend test (v1) failed largely on costs. The prior is that these
probably don't pass either.

## Definitions
All signal and indicator calculations use **mid** hourly candles, (bid + ask) / 2. Fills use
real bid/ask (see Common settings). All times are **UTC**, the same as UK time in winter (UK
summer time is UTC+1, so 20:00 UTC is 21:00 in the UK then). A candle is named by its open time,
so the "07:00 candle" runs 07:00–08:00.

For a candle: O, H, L, C; body = |C − O|; range = H − L.
- **ATR:** ATR(14) of hourly candles.
- **EMA:** EMA(200) of hourly closes.
- **Daily ATR:** ATR(14) of daily candles built from hourly candles, each UTC day 00:00–23:59.

**Bullish engulfing** (candle t):
1. Candle t−1 is bearish (C < O) and candle t is bullish (C > O).
2. O[t] ≤ C[t−1] and C[t] ≥ O[t−1] (t's body covers t−1's body).
3. body[t] ≥ 0.3 × ATR.

**Bearish engulfing:** the mirror image: t−1 bullish, t bearish, O[t] ≥ C[t−1], C[t] ≤ O[t−1],
body[t] ≥ 0.3 × ATR.

**Bullish pin bar** (candle t):
1. Lower wick, min(O, C) − L, ≥ 0.6 × range.
2. Close in the top third: C ≥ L + (2/3) × range.
3. range ≥ 1.0 × ATR.

**Bearish pin bar:** the mirror image: upper wick, H − max(O, C), ≥ 0.6 × range; close in the
bottom third, C ≤ H − (2/3) × range; range ≥ 1.0 × ATR.

**Trend filter (candlestick variants):** longs only if C[t] > EMA; shorts only if C[t] < EMA.

**Location filter (candlestick variants):** longs only if L[t] ≤ (lowest low of the previous 20
candles) + 0.5 × ATR. Shorts only if H[t] ≥ (highest high of the previous 20 candles) − 0.5 × ATR.

**Asian range (breakout variant):** the highest high and lowest low of the 00:00 to 06:00 candles
(7 candles, 00:00–07:00) of the same UTC day.

## Variants

| Variant | Signal | Signal candles allowed |
|---|---|---|
| **DT-ENGULF-H1** | Engulfing + trend filter + location filter | 07:00 to 15:00 candles |
| **DT-PIN-H1** | Pin bar + trend filter + location filter | 07:00 to 15:00 candles |
| **DT-LDN-ORB** | First hourly close above the Asian high (long) or below the Asian low (short) | 07:00 to 11:00 candles |

**DT-LDN-ORB extra rules:**
- The day is skipped if the Asian range's width is less than 0.2 × daily ATR or more than
  1.0 × daily ATR.
- At most one trade per pair per day: after the first break, later breaks that day are ignored.

## Trade rules
- **Entry:** at the open of the next hourly candle after the signal candle closes.
- **Stop:** fixed, never moved.
  - **Candlestick variants:** long L[t] − 0.1 × ATR; short H[t] + 0.1 × ATR.
  - **DT-LDN-ORB:** the middle of the Asian range.
  - **All variants:** if the stop is closer to the fill than 0.5 × ATR, it's placed 0.5 × ATR
    from the fill.
- **R:** the distance from fill to stop.
- **Target:** at each hourly close, if the mid close is at least **1.5R** in the trade's favour,
  exit at the next hourly open. Checked on closes, not as a resting order, so the exit price can
  be better or worse than exactly 1.5R.
- **Flat every evening:** any trade still open is closed at the open of the 20:00 candle. No
  trade is held overnight or over the weekend.
- **Days:** Monday to Friday only.
- **One position per pair.** A signal on a pair that already has an open trade is ignored.

## Pairs and test sets

| Test | Pairs | Trades entered in |
|---|---|---|
| **A** | EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF, NZD/USD | 2006-01-01 → 2015-12-31 |
| **B** | Same 7 pairs | 2016-01-01 → 2026-11-30 |

The backtest runs over all downloaded data so the indicators warm up, but only trades
**entered** inside each window count. The 7 pairs are traded together as one basket per test.

If OANDA's hourly history doesn't give Test A at least 8 years of trades after warm-up, Test A
is recorded as "insufficient data" and **no variant can pass**.

## Common settings (same as v3)
GBP account, £100 start, 0.5% risk per trade, real OANDA bid/ask on every fill, 0.5 pip slippage
per fill. Financing is charged at 3% a year of position value, pro rata, but since trades close
the same day it's close to zero.

The results also report the **average cost per trade in R** (spread + slippage), because costs
decide most intraday strategies.

## Pass criteria
A variant passes only if **both** Test A and Test B meet **all** of these:
1. Average R ≥ **+0.10** per trade
2. Profit factor ≥ **1.2**
3. At least **200** trades
4. Max drawdown ≤ **25%**
5. **Not one pair's luck:** with the single most profitable pair removed, average R is still ≥ **+0.05**

## What happens next
- **No variant passes:** the idea is rejected. There's no tuning of patterns, filters, session
  times, target or range rules after seeing results. A new idea needs a new pre-registration.
- **One or more pass:** results never pick between them. Every passing variant goes to an OANDA
  **practice** account for 4–8 weeks, then a separate live sub-account at **0.25%** risk per trade.
  The owner decides which, if any, goes live, based on practice results.
- **A live version needs an always-on host.** It runs at the start of every hour from 07:00 to
  20:00 UTC on weekdays. GitHub Actions' timer can be hours late, so it can't be used for this;
  a small server or the owner's computer would be needed.

## Caveats
- 3 variants × 2 tests. Requiring both tests and the pair check to pass makes a lucky pass much
  less likely, but not impossible.
- Thirteen earlier variants on this account failed, including hourly trend-following. A pass
  earns a practice trial, not trust.
- The target is checked on hourly closes, which is slightly conservative compared with a resting
  take-profit order. Stops are checked within each hour, against the bid low or ask high.
- Fixed UTC session times shift by an hour against London's clock in summer.
