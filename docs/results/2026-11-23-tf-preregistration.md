# Pre-registration: diversified trend-following

Written and committed **before** any price history for the non-FX markets was downloaded.
The market list, rules, settings and pass criteria are fixed. They will not be changed after seeing results.

## Why
Six FX-only strategies failed (`2026-11-23-trend-v1.md`, `-v2-results.md`, `-v3-results.md`).
The strongest published evidence for systematic trend-following (managed futures,
"time-series momentum") comes from trading **many unrelated markets at once**: equity indices,
bonds, commodities and currencies. A few strong trends somewhere pay for many small losses
everywhere else. Four correlated FX pairs can't capture that. This tests whether it works on
the markets this OANDA account can actually trade, after real costs.

## Markets: `diversified-v1` (27 markets, `src/fxbot/universe.py`)
Picked from the account's tradeable list for liquidity and spread across asset classes, before any of their price history was seen.

| Asset class | Markets |
|---|---|
| Equity indices (6) | US S&P 500, US Nasdaq 100, UK 100, Germany 30, Japan 225, Australia 200 |
| Government bonds (4) | US 10Y T-Note, US 30Y T-Bond, German Bund, UK 10Y Gilt |
| Energy (3) | Brent crude, WTI crude, Natural gas |
| Metals (4) | Gold, Silver, Copper, Platinum |
| Agriculture (4) | Corn, Wheat, Soybeans, Sugar |
| Currencies (6) | EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF |

## Rules: two standard, untuned trend systems (daily bars)

| Variant | Trend filter | Entry | Initial stop | Exit |
|---|---|---|---|---|
| **TF-TURTLE55** (`tf-turtle55`) | Close vs EMA(200) | Close beyond the prior 55-day high/low | 2 × ATR(20) | Trailing 20-day low/high, or the stop |
| **TF-CHANDELIER50** (`tf-chandelier50`) | EMA(50) vs EMA(100) | Close beyond the prior 50-day highest/lowest close | 3 × ATR(100) | Stop trails at close ∓ 3 × ATR(100), never loosens |

TF-TURTLE55 uses exactly the v2-D55 rules, which are known to have failed on the four FX majors.
Here they're applied unchanged to the diversified list. TF-CHANDELIER50 follows the core system in
Andreas Clenow's *Following the Trend*. Neither is tuned on this data.

## Settings
- **Edge test** at a simulated **£10,000** account, so broker minimum sizes don't distort it.
  **0.25% risk per trade** (lower than before, because many markets are held at once). No cap on
  open positions.
- Costs: real OANDA bid/ask on every fill, 0.5 pip slippage per fill (pip size per market), and
  overnight financing charged at **5% a year** of position value, never credited. That's
  deliberately pessimistic for CFDs.
- Sizing respects each market's minimum trade size and unit step.
- Data: OANDA daily bid/ask candles from April 2005. A market joins once its data and indicators
  are warmed up.

## Test periods
| Period | Trades entered in |
|---|---|
| **P1** | 2006-01-01 → 2016-01-01 |
| **P2** | 2016-01-01 → 2026-11-20 |

## Pass criteria. A variant passes only if BOTH P1 and P2 meet all of these:
1. Average R ≥ **+0.10** per trade
2. Profit factor ≥ **1.2**
3. At least **100** trades
4. Max drawdown ≤ **25%**
5. Peak margin used ≤ **100%** of equity (so it could actually be held on this account's margin rates)

Also, over the full period, **average R must still be positive with the single best asset class
removed**, so one lucky market or class can't carry the result.

If both variants pass, the one with the higher full-period Sharpe ratio is chosen.

## Account-size feasibility (reported, not part of pass/fail)
A variant that passes is re-run at £100, £500, £1,000, £2,500 and £5,000 to measure how many
signals are too small to place at the broker's minimum sizes. It only goes live once the account is at least the
smallest size where **no more than 10% of signals are skipped**. Below that, the live system
wouldn't be the one that was tested.

## Caveats
- The FX part overlaps data already used in v1–v3.
- OANDA commodity CFDs follow futures that roll. Any roll jumps in the candles would add noise,
  and they'll be checked as a diagnostic after the verdict.
- Real CFD financing varies with interest rates (it was higher in 2006–08 and 2023–25). 5% charged on
  everything is a simplification on the pessimistic side.
- A pass earns a small-size live trial under the phase 3 risk manager, not full size.
