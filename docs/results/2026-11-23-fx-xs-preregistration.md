# Pre-registration: trade all currencies (cross-sectional FX)

Written and committed **before** the daily price history for the 13 new currency pairs was
downloaded. (Seven pairs, EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF and NZD/USD, were
used in earlier tests.) The rules, costs and pass criteria below are fixed. They will not be changed
after seeing results.

## Why
The owner wants the bot to trade all currencies. Eight earlier strategies failed (`docs/results/`).
With every currency available, the two best-documented sources of return in FX become
testable: **carry** (own high-interest currencies against low-interest ones) and
**cross-sectional momentum** (own recent winners against recent losers). Both rank currencies
against each other rather than timing one pair.

## Markets: every currency the account offers (`FX_USD_PAIRS_V1`, `src/fxbot/universe.py`)
20 currencies, each traded through its USD pair: AUD, EUR, GBP, NZD, CAD, CHF, CNH, CZK, DKK,
HKD, HUF, JPY, MXN, NOK, PLN, SEK, SGD, THB, TRY, ZAR.

## Rules (`src/fxbot/strategy/xsection.py`, `src/fxbot/research/fx_xs.py`)
At the last daily close of each month, rank every eligible currency against USD,
**go long the top 4 and short the bottom 4** (through each currency's USD pair), and hold until
the next month-end.

| Variant | Ranking |
|---|---|
| **FX-CARRY** (`fx-carry`) | Policy rate minus the US policy rate |
| **FX-MOM** (`fx-mom`) | Change in value against USD over the last 63 trading days (~3 months) |
| **FX-COMBO** (`fx-combo`) | Average of the two percentile ranks |

- Positions whose target is unchanged at month-end stay open (no needless trading). Changed
  targets are closed at the next open and the new position opened the bar after.
- Every position has a fixed stop at 3 × ATR(20) from entry. If stopped out, it stays flat until the
  next month-end.
- 0.5% of equity risked per position (to its stop).
- A currency is eligible only if its pair traded in the last 5 bars and it has a full momentum
  history (and a rate, for carry).

## Data
- OANDA daily bid/ask candles, April 2005 → November 2026.
- **Interest rates:** BIS central bank policy rates (monthly, end of period), downloaded from
  stats.bis.org. To avoid lookahead, **each month's rate is only used from the following month**.
  Fills: JPY's missing months (2004-01..2006-02, 2013-05..2016-08, both zero-rate periods) are set
  to 0%. SGD has no policy rate, so the US rate is used as its proxy (zero carry vs USD).
  Any other missing month is forward-filled.

## Costs
- Real OANDA bid/ask spread on every fill, plus 0.5 pip slippage per fill.
- **Financing modelled the way OANDA charges it:** a long BASE/QUOTE position earns
  (base rate − quote rate) and a short earns the reverse, and **either side pays OANDA's markup**.
  The markup per pair is estimated from OANDA's current long/short financing rates
  (markup = −(long + short) / 2): about 1.0–1.15% a year for most pairs, 2.0% for
  CZK, HUF and ZAR, 4.6% for TRY and 10.9% for THB. It's applied throughout history.

## Test periods and equity
- Edge test at a simulated **£10,000**.
- **P1:** trades entered 2006-01-01 → 2016-01-01. **P2:** 2016-01-01 → 2026-11-20.

## Pass criteria. A variant passes only if BOTH P1 and P2 meet all of these:
1. Average R ≥ **+0.10** per trade
2. Profit factor ≥ **1.2**
3. At least **100** trades
4. Max drawdown ≤ **25%**
5. Peak margin used ≤ **100%** of equity

Also, over the full period, **average R must stay positive with the single most profitable
currency removed**.

If more than one variant passes, the one with the higher full-period Sharpe ratio is chosen.

## Going live (agreed with the owner: test first, then live only if it passes)
A passing variant is re-run at the real account size (**£100**). It goes live only if **no more
than 10% of entry signals** are below OANDA's minimum trade size there. Then, after the owner
reviews the results, the risk manager and live order placement are built, and it starts at
minimum size.

## Caveats
- Policy rates aren't exactly the rates OANDA uses. In particular, China's BIS rate is a lending
  rate (it overstates CNH carry), and Turkish offshore rates diverged from the policy rate at times.
- Markups are estimated from today's financing rates. Historical markups may have differed.
- Carry is known for sudden crashes (e.g. 2008). The stops limit but don't remove that.
- Three variants are tested, so requiring both periods to pass limits, but doesn't eliminate, a lucky pass.
