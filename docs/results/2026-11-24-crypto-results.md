# Results: crypto trend-following on Coinbase (long-only)

Pre-registration: `2026-11-24-crypto-preregistration.md` (committed in dedacb7, before any crypto price history was downloaded).

## Verdict: both variants FAIL. Neither goes forward.

| Variant | Period | Trades | Avg R (≥ +0.10) | Profit factor (≥ 1.2) | Max DD (≤ 25%) | Peak exposure (≤ 100%) | Result |
|---|---|---|---|---|---|---|---|
| CR-TURTLE55 | P1 2016–2021 | 81 | **+4.14** ✓ | 3.88 ✓ | **−40.6%** ✗ | 100% ✓ | Fail |
| CR-TURTLE55 | P2 2021–2026 | 176 | **+0.38** ✓ | 1.27 ✓ | **−37.5%** ✗ | 100% ✓ | Fail |
| CR-CHANDELIER50 | P1 | 154 | +0.53 ✓ | 2.18 ✓ | −9.3% ✓ | 60% ✓ | (pass) |
| CR-CHANDELIER50 | P2 | 191 | +0.05 ✗ | 1.02 ✗ | −25.8% ✗ | 100% ✓ | Fail |

Best-coin-removed check (full period): Turtle +1.28R and Chandelier +0.21R without BTC (both pass).
Turtle fails on drawdown alone. **It's the first of the 13 strategies tested in this project with a
positive average R after costs in both periods.** Chandelier has no edge in P2.

**Benchmark, buy and hold BTC after fees:** P1 +4,624% (max DD −83%, Sharpe 1.36), P2 +75%
(max DD −74%, Sharpe 0.48). Turtle returned +892% / +38% with Sharpe 1.12 / 0.29: about half
the drawdown, but **lower risk-adjusted return than holding BTC in both periods**.

## Process note: one invalid run discarded
The first run broke the spot no-leverage rule: position value reached 102–132% of equity, because
the engine let new entries spend *unrealised* gains. It was fixed so only cash (realised balance
minus the cost basis of open positions, fees included) can be spent, with a regression test that
fails on the old engine (commit 9917402). The runs below are the first valid run of each variant.
Nothing about the coins, rules, costs or criteria was changed.

## Diagnostics (after the verdict, not evidence)
- **The drawdown is structural, not a sizing choice.** Turtle at 0.5% risk instead of 1%: max DD
  −32.4% (P1) and −31.8% (P2), still over 25%. The 20-day trailing exit sits far below price after
  big run-ups (open risk to stops peaked at 45–56% of equity), so large open profits are given back.
- **The edge is extremely concentrated:** 92% of total R came from the top 10 of 261 trades.
  The top 5: ETH Feb 2017 (+158R), BTC Oct 2020 (+60R), LTC Nov 2020 (+25R), ETH Nov 2020 (+24R),
  SOL Oct 2023 (+23R). The result depends on a few historic mega-trends recurring.
- Fees cost about 0.13R per trade.
- Survivorship bias (the coins were chosen as today's large, liquid coins) flatters these results,
  as the pre-registration warned. P2 winners include ADA, DOGE, SOL and ALGO.

## Conclusion
Long-only crypto trend-following on Coinbase has shown a real, after-cost edge in both periods. That's
the strongest result in this project. But its drawdowns (~35–40%) exceed the pre-registered limit,
and it didn't beat simply holding BTC on a risk-adjusted basis. It would also trip the live bot's 10%
drawdown halt almost immediately. **It doesn't pass, so it isn't taken live under the testing rules.**

## Full reports

### cr-turtle55
```
Variant cr-turtle55, equity 10,000 GBP

=== P1
Strategy: cr_turtle55
Account: GBP, start equity 10,000.00, risk 1.00%/trade, slippage 0.0 pips/fill, financing 0.0%/yr
Evaluation window: 2016-07-01 → 2021-07-01 (entries only)

Period  Dates                    Equity                    Return   CAGR    Max DD  Sharpe  Trades       Win %  Profit factor  Avg R
------  -----------------------  ------------------------  -------  ------  ------  ------  -----------  -----  -------------  -----
Window  2016-07-01 → 2021-06-30  9,512.78 → 94,362.61 GBP  +892.0%  +58.3%  -40.6%  1.12    81 (1.4/mo)  33%    3.88           +4.14

Instrument  Trades  P/L (GBP)   Win %  Avg R 
----------  ------  ----------  -----  ------
ALGO_GBP    5       +2,391.54   40%    +0.93 
ATOM_GBP    4       +2,451.01   25%    +0.97 
BCH_GBP     8       -2,415.92   25%    -0.57 
BTC_GBP     14      +37,350.52  50%    +7.05 
ETC_GBP     10      -3,663.87   10%    -0.35 
ETH_GBP     13      +34,921.95  54%    +15.07
LINK_GBP    11      +620.46     27%    +0.69 
LTC_GBP     14      +15,357.95  29%    +2.50 
UNI_GBP     2       -2,163.82   0%     -1.07 

Exit reasons: {'stop': 81}. Signals skipped (below minimum size, whole run): 10
Exposure: open positions avg 1.2 / max 8; margin used avg 20% / max 100% of equity; open risk to stops avg 5.6% / max 56.4% of equity

Asset class  Trades  P/L         Win %  Avg R 
-----------  ------  ----------  -----  ------
ALGO         5       +2,391.54   40%    +0.93 
ATOM         4       +2,451.01   25%    +0.97 
BCH          8       -2,415.92   25%    -0.57 
BTC          14      +37,350.52  50%    +7.05 
ETC          10      -3,663.87   10%    -0.35 
ETH          13      +34,921.95  54%    +15.07
LINK         11      +620.46     27%    +0.69 
LTC          14      +15,357.95  29%    +2.50 
UNI          2       -2,163.82   0%     -1.07 

=== P2
Strategy: cr_turtle55
Account: GBP, start equity 10,000.00, risk 1.00%/trade, slippage 0.0 pips/fill, financing 0.0%/yr
Evaluation window: 2021-07-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                      Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  --------------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2021-07-01 → 2026-11-19  94,362.61 → 130,619.60 GBP  +38.4%  +6.2%  -37.5%  0.29    176 (2.7/mo)  25%    1.27           +0.38

Instrument  Trades  P/L (GBP)   Win %  Avg R
----------  ------  ----------  -----  -----
ADA_GBP     7       +17,705.55  29%    +2.55
ALGO_GBP    9       -3,302.79   33%    +1.30
ATOM_GBP    12      -2,859.89   25%    +0.06
BCH_GBP     18      -7,689.28   11%    -0.39
BTC_GBP     15      +11,260.92  47%    +0.86
DOGE_GBP    11      +19,158.04  27%    +1.78
DOT_GBP     8       -5,587.52   25%    -0.05
ETC_GBP     13      -4,273.13   23%    -0.34
ETH_GBP     13      +9,546.09   46%    +0.64
LINK_GBP    15      +796.03     20%    +0.03
LTC_GBP     16      -15,241.86  12%    -0.65
SHIB_GBP    10      +6,552.74   10%    +0.25
SOL_GBP     12      +16,039.46  33%    +1.83
UNI_GBP     17      -5,847.35   18%    -0.41

Exit reasons: {'stop': 176}. Signals skipped (below minimum size, whole run): 10
Exposure: open positions avg 1.8 / max 14; margin used avg 19% / max 100% of equity; open risk to stops avg 3.5% / max 45.9% of equity

Asset class  Trades  P/L         Win %  Avg R
-----------  ------  ----------  -----  -----
ADA          7       +17,705.55  29%    +2.55
ALGO         9       -3,302.79   33%    +1.30
ATOM         12      -2,859.89   25%    +0.06
BCH          18      -7,689.28   11%    -0.39
BTC          15      +11,260.92  47%    +0.86
DOGE         11      +19,158.04  27%    +1.78
DOT          8       -5,587.52   25%    -0.05
ETC          13      -4,273.13   23%    -0.34
ETH          13      +9,546.09   46%    +0.64
LINK         15      +796.03     20%    +0.03
LTC          16      -15,241.86  12%    -0.65
SHIB         10      +6,552.74   10%    +0.25
SOL          12      +16,039.46  33%    +1.83
UNI          17      -5,847.35   18%    -0.41

=== Criteria
P1: avgR +4.144 PF 3.88 trades 81 maxDD -40.6% peak margin 100% Sharpe 1.12 -> avgR>=0.1 PASS, PF>=1.2 PASS, trades>=40 PASS, maxDD<=25% FAIL, margin<=100% PASS
P2: avgR +0.379 PF 1.27 trades 176 maxDD -37.5% peak margin 100% Sharpe 0.29 -> avgR>=0.1 PASS, PF>=1.2 PASS, trades>=40 PASS, maxDD<=25% FAIL, margin<=100% PASS
Full period without best group (BTC): avgR +1.275 -> PASS
OVERALL: FAIL

Benchmark (not a pass criterion): buy and hold BTC, after fees
  P1: return +4624%, max drawdown -83%, Sharpe 1.36
  P2: return +75%, max drawdown -74%, Sharpe 0.48
```

### cr-chandelier50
```
Variant cr-chandelier50, equity 10,000 GBP

=== P1
Strategy: cr_chandelier50
Account: GBP, start equity 10,000.00, risk 1.00%/trade, slippage 0.0 pips/fill, financing 0.0%/yr
Evaluation window: 2016-07-01 → 2021-07-01 (entries only)

Period  Dates                    Equity                    Return   CAGR    Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  ------------------------  -------  ------  ------  ------  ------------  -----  -------------  -----
Window  2016-07-01 → 2021-06-30  9,625.24 → 20,859.10 GBP  +116.7%  +16.7%  -9.3%   0.98    154 (2.6/mo)  48%    2.18           +0.53

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
ALGO_GBP    7       +1,005.61  43%    +0.82
ATOM_GBP    8       +337.96    25%    +0.26
BCH_GBP     8       +145.01    38%    +0.18
BTC_GBP     31      +3,147.39  61%    +0.81
ETC_GBP     11      +2,335.64  45%    +1.02
ETH_GBP     36      +2,905.59  56%    +0.65
LINK_GBP    14      +272.22    50%    +0.19
LTC_GBP     33      +748.91    39%    +0.21
UNI_GBP     6       +335.53    33%    +0.37

Exit reasons: {'stop': 154}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 0.9 / max 9; margin used avg 6% / max 60% of equity; open risk to stops avg 0.7% / max 8.5% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
ALGO         7       +1,005.61  43%    +0.82
ATOM         8       +337.96    25%    +0.26
BCH          8       +145.01    38%    +0.18
BTC          31      +3,147.39  61%    +0.81
ETC          11      +2,335.64  45%    +1.02
ETH          36      +2,905.59  56%    +0.65
LINK         14      +272.22    50%    +0.19
LTC          33      +748.91    39%    +0.21
UNI          6       +335.53    33%    +0.37

=== P2
Strategy: cr_chandelier50
Account: GBP, start equity 10,000.00, risk 1.00%/trade, slippage 0.0 pips/fill, financing 0.0%/yr
Evaluation window: 2021-07-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                     Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -------------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2021-07-01 → 2026-11-19  20,859.10 → 21,243.88 GBP  +1.8%   +0.3%  -25.8%  0.09    191 (3.0/mo)  37%    1.02           +0.05

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
ADA_GBP     11      +412.42    45%    +0.22
ALGO_GBP    14      +228.08    57%    +0.06
ATOM_GBP    11      -598.80    27%    -0.25
BCH_GBP     14      +296.76    36%    +0.14
BTC_GBP     18      +291.34    33%    +0.17
DOGE_GBP    13      +686.32    38%    +0.32
DOT_GBP     12      -609.27    42%    -0.27
ETC_GBP     11      -1,010.50  18%    -0.47
ETH_GBP     17      -341.49    47%    -0.08
LINK_GBP    15      +87.41     33%    +0.09
LTC_GBP     15      -1,100.75  33%    -0.35
SHIB_GBP    7       +516.83    43%    +0.52
SOL_GBP     16      +1,301.11  38%    +0.49
UNI_GBP     17      +225.33    29%    +0.13

Exit reasons: {'stop': 191}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 1.3 / max 13; margin used avg 9% / max 100% of equity; open risk to stops avg 0.9% / max 10.9% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
ADA          11      +412.42    45%    +0.22
ALGO         14      +228.08    57%    +0.06
ATOM         11      -598.80    27%    -0.25
BCH          14      +296.76    36%    +0.14
BTC          18      +291.34    33%    +0.17
DOGE         13      +686.32    38%    +0.32
DOT          12      -609.27    42%    -0.27
ETC          11      -1,010.50  18%    -0.47
ETH          17      -341.49    47%    -0.08
LINK         15      +87.41     33%    +0.09
LTC          15      -1,100.75  33%    -0.35
SHIB         7       +516.83    43%    +0.52
SOL          16      +1,301.11  38%    +0.49
UNI          17      +225.33    29%    +0.13

=== Criteria
P1: avgR +0.525 PF 2.18 trades 154 maxDD -9.3% peak margin 60% Sharpe 0.98 -> avgR>=0.1 PASS, PF>=1.2 PASS, trades>=40 PASS, maxDD<=25% PASS, margin<=100% PASS
P2: avgR +0.051 PF 1.02 trades 191 maxDD -25.8% peak margin 100% Sharpe 0.09 -> avgR>=0.1 FAIL, PF>=1.2 FAIL, trades>=40 PASS, maxDD<=25% FAIL, margin<=100% PASS
Full period without best group (BTC): avgR +0.211 -> PASS
OVERALL: FAIL

Benchmark (not a pass criterion): buy and hold BTC, after fees
  P1: return +4624%, max drawdown -83%, Sharpe 1.36
  P2: return +75%, max drawdown -74%, Sharpe 0.48
```
