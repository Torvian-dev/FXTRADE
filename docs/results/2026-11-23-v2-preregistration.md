# Pre-registration: strategy v2 (slower timeframes)

Written and committed **before** any v2 backtest was run. The variants, settings and pass
criteria below are fixed. They will not be changed after seeing results.

## Why
v1 (H1 breakout) had ~0 edge before costs and lost ~0.1R/trade to spread and slippage, because
its ~28-pip stops made a 2–3 pip round-trip cost about 10% of the risk on every trade
(`2026-11-23-trend-v1.md`). Slower bars mean wider stops and fewer trades, so costs become a
small fraction of each trade's risk.

## Variants (same rules as v1, different timeframes and lookbacks)

| Variant | Signal bars | Trend filter | Entry breakout | Trailing exit | Stop |
|---|---|---|---|---|---|
| **V2-H4** | H4 | Daily close vs daily EMA(200) | 20-bar | 10-bar | 2 × ATR(14) |
| **V2-D55** | Daily | Daily close vs daily EMA(200) | 55-bar | 20-bar | 2 × ATR(20) |
| **V2-D20** | Daily | Daily close vs daily EMA(200) | 20-bar | 10-bar | 2 × ATR(20) |

## Common settings
- Pairs: EUR/USD, GBP/USD, USD/JPY, AUD/USD. Account in GBP, £100 start, 0.5% risk per trade.
- Data: OANDA bid/ask candles, 2016-11-22 → 2026-11-23 (10 years). The first ~200 trading days are used to warm up the EMA.
- Costs: real bid/ask spread on every fill, 0.5 pip slippage per fill, and **overnight financing
  charged at 3% a year of position value** for the time held. That's deliberately pessimistic:
  real swaps are sometimes a credit.
- Split: first 70% of the timeline in-sample, last 30% (about Nov 2023 → Nov 2026) out-of-sample.

## Pass criteria (all must hold)
1. Out-of-sample average R ≥ **+0.10** per trade
2. Out-of-sample profit factor ≥ **1.2**
3. At least **40** out-of-sample trades across the basket
4. In-sample average R **> 0**
5. Full-period max drawdown ≤ **25%**

If more than one variant passes, the one with the **higher in-sample** average R is chosen
(out-of-sample is a pass/fail gate only, never used to choose). If none pass, there's no tuning
until one does: we record the result and rethink the approach.

## Caveat
Three variants are being tested, so there's some chance one passes by luck. A pass earns a
small-size live trial, not full size.
