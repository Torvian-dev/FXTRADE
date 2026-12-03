# Pre-registration: strategy v3 (fade daily breakouts)

Written and committed **before** the held-out data used below was downloaded or looked at.
The variants, test sets and pass criteria are fixed. They will not be changed after seeing results.

## Hypothesis
In the v2 tests (`2026-11-23-v2-results.md`), price on the four majors over 2016–2026 moved on
average *against* trend-filtered daily breakouts over the next 5–20 days (strongest at 10 days:
−0.45 ATR for 55-day breakouts, −0.28 ATR for 20-day). If that's a real, lasting market effect,
**fading** those breakouts should be profitable, and it should also show up in data where it
wasn't discovered.

Because the idea came from the 2016–2026 majors data, **that period doesn't count as
evidence**. It's reported for reference only. Judgement rests entirely on the two held-out
tests below.

## Variants

| Variant | Signal (identical to v2) | Entry | Stop | Exit |
|---|---|---|---|---|
| **V3-FADE-D20** | Daily close vs daily EMA(200) trend filter + 20-day breakout | **Opposite** direction, next daily open | 2 × ATR(20), fixed | Next open after 10 daily closes, or the stop |
| **V3-FADE-D55** | Same, with a 55-day breakout | **Opposite** direction, next daily open | 2 × ATR(20), fixed | Next open after 10 daily closes, or the stop |

Implemented as `v3-fade-d20` and `v3-fade-d55` in `src/fxbot/strategy/registry.py`.

## Test sets (held-out data)

| Test | Pairs | Trades entered in | Held out by |
|---|---|---|---|
| **A** | EUR/USD, GBP/USD, USD/JPY, AUD/USD | 2006-01-01 → 2016-11-22 | **time**: the decade before the discovery data |
| **B** | EUR/GBP, USD/CAD, USD/CHF, NZD/USD, EUR/JPY | 2016-11-22 → 2026-11-20 | **instruments**: pairs never used before |
| Reference only | The four majors | 2016-11-22 → 2026-11-20 | Not held out (the discovery data) |

The backtest runs over all downloaded data so the indicators warm up (the EMA needs ~200 daily
bars), but only trades **entered** inside the window count. Pairs are tested together per test
set, as a basket.

If OANDA's history doesn't reach back far enough for Test A to cover at least 8 years after
warm-up, Test A is recorded as "insufficient data" and v3 **cannot pass**.

## Common settings (same as v2)
GBP account, £100 start, 0.5% risk per trade, real OANDA bid/ask on every fill, 0.5 pip slippage
per fill, overnight financing charged at 3% a year of position value (never credited).

## Pass criteria. A variant passes only if BOTH Test A and Test B meet all of these:
1. Average R ≥ **+0.10** per trade
2. Profit factor ≥ **1.2**
3. At least **40** trades
4. Max drawdown ≤ **25%**

If both variants pass, the one with the higher average R on the reference (discovery) data is
chosen, so the held-out tests are only ever pass/fail and never used to pick. If neither passes,
the reversal idea is rejected. There's no tuning of hold time, stop or lookback until something passes.

## Caveats
- 2 variants × 2 tests. Requiring both tests to pass makes a lucky pass much less likely, but not impossible.
- A pass earns a small-size live trial under the phase 3 risk manager, not full size.
