# Results: trade all currencies (cross-sectional FX)

Pre-registration: `2026-11-23-fx-xs-preregistration.md` (committed in f3568a6, before the 13 new pairs' history was downloaded).

## Verdict: all three variants FAIL. None goes forward, so nothing goes live.

| Variant | Period | Trades | Avg R (≥ +0.10) | Profit factor (≥ 1.2) | Max DD (≤ 25%) | Peak margin (≤ 100%) | Result |
|---|---|---|---|---|---|---|---|
| FX-CARRY | P1 2006–2015 | 168 | −0.00 ✗ | 0.96 ✗ | −24.4% ✓ | 74% ✓ | Fail |
| FX-CARRY | P2 2016–2026 | 132 | +0.24 ✓ | 1.32 ✓ | −10.9% ✓ | 57% ✓ | (pass) |
| FX-MOM | P1 | 585 | −0.20 ✗ | 0.69 ✗ | −45.9% ✗ | 198% ✗ | Fail |
| FX-MOM | P2 | 576 | −0.27 ✗ | 0.56 ✗ | −56.4% ✗ | 76% ✓ | Fail |
| FX-COMBO | P1 | 524 | −0.19 ✗ | 0.70 ✗ | −42.5% ✗ | 194% ✗ | Fail |
| FX-COMBO | P2 | 502 | −0.09 ✗ | 0.82 ✗ | −24.6% ✓ | 73% ✓ | Fail |

Best-currency-removed check (full period): carry +0.002R without CNH (pass, barely), momentum
−0.27R without JPY, combo −0.19R without DKK. Carry fails overall because P1 fails. A variant must pass both periods.

Each variant was run once. The £100 feasibility run was pre-registered only for a passing variant,
so it wasn't run.

*Report note:* the "financing 3.0%/yr" header line in the full reports below was a labelling bug.
The rate-differential financing model **was** used (the per-trade financing column has credits and
charges of the expected sign and size). The label is fixed in later reports.

## Diagnostics (after the verdict)

**Carry's P2 "pass" came from modelled interest, mostly CNH, not from prices.**

| Carry, avg R per trade | Total | From price moves | From financing |
|---|---|---|---|
| P1 | −0.13 | −0.28 | +0.16 |
| P2 | +0.24 | −0.29 | +0.53 |

(This split counts 2005 trades in P1, so its total differs slightly from the table above.)

CNH: +2.06R per trade from financing, −0.02R from price. The pre-registration flagged that China's
BIS rate is a lending rate that overstates CNH carry. A direct check confirms it.

**Financing model vs OANDA's actual rates today.** Interest-rate differential implied by the model vs
OANDA's current long/short rates:
- Within ±0.3%/yr for 15 of 20 pairs (median error 0.18%), so the model is sound for most currencies.
- Large errors: **CNH 1.9%** (model overstates CNH carry), **SGD 2.2%** and **HKD 1.5%** (proxies
  wrong), **THB 3.4%**, TRY 0.9%.

So the one partly passing period rests largely on interest income that OANDA wouldn't actually
have paid.

**Momentum has no edge before costs**: about −0.03R (P1) and −0.01R (P2) from price. All its loss is
financing and spread. Pegged or managed currencies are a structural problem for
volatility-sized positions: HKD's tiny moves mean huge positions, so its financing cost is
−1.5R/trade, and peak margin reaches ~195% of equity in P1. Shorting TRY earned +0.85R from price
but paid −1.36R in Turkish interest.

## Conclusion
Trading all 20 currencies with the two best-documented FX strategies (carry, momentum) and their
combination doesn't produce an edge after OANDA's real costs. Carry made money in 2016–2026 only on
paper, from overstated CNH interest, and broke even in 2006–2015, which includes the 2008 carry
crash. This is the ninth, tenth and eleventh failed pre-registered variant.

## Full reports

### fx-carry
```
Variant fx-carry, equity 10,000

=== P1
Strategy: fx-carry
Account: GBP, start equity 10,000.00, risk 0.50%/trade, slippage 0.5 pips/fill, financing 3.0%/yr
Evaluation window: 2006-01-01 → 2016-01-01 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2006-01-01 → 2015-12-30  9,252.62 → 8,495.06 GBP  -8.2%   -0.9%  -24.4%  -0.09   168 (1.4/mo)  18%    0.96           -0.00

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AUD_USD     3       +22.15     33%    +0.21
EUR_USD     1       +3.78      100%   +0.10
GBP_USD     4       -9.64      25%    -0.05
NZD_USD     10      -63.19     20%    -0.15
USD_CAD     8       +160.09    25%    +0.48
USD_CHF     22      -370.68    9%     -0.42
USD_CNH     4       +563.26    50%    +3.81
USD_CZK     17      -381.63    6%     -0.49
USD_DKK     7       +623.23    29%    +2.38
USD_HKD     4       -357.19    0%     -2.07
USD_HUF     10      +166.07    30%    +0.38
USD_JPY     14      +171.50    14%    +0.39
USD_MXN     10      +350.15    40%    +0.83
USD_SEK     8       +385.79    38%    +1.23
USD_SGD     8       -415.05    0%     -1.32
USD_THB     5       -137.94    20%    -0.65
USD_TRY     21      -604.69    10%    -0.72
USD_ZAR     12      -310.04    8%     -0.62

Exit reasons: {'stop': 141, 'exit': 27}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 7.3 / max 9; margin used avg 11% / max 74% of equity; open risk to stops avg 12.6% / max 26.1% of equity

Asset class  Trades  P/L      Win %  Avg R
-----------  ------  -------  -----  -----
AUD          3       +22.15   33%    +0.21
CAD          8       +160.09  25%    +0.48
CHF          22      -370.68  9%     -0.42
CNH          4       +563.26  50%    +3.81
CZK          17      -381.63  6%     -0.49
DKK          7       +623.23  29%    +2.38
EUR          1       +3.78    100%   +0.10
GBP          4       -9.64    25%    -0.05
HKD          4       -357.19  0%     -2.07
HUF          10      +166.07  30%    +0.38
JPY          14      +171.50  14%    +0.39
MXN          10      +350.15  40%    +0.83
NZD          10      -63.19   20%    -0.15
SEK          8       +385.79  38%    +1.23
SGD          8       -415.05  0%     -1.32
THB          5       -137.94  20%    -0.65
TRY          21      -604.69  10%    -0.72
ZAR          12      -310.04  8%     -0.62

=== P2
Strategy: fx-carry
Account: GBP, start equity 10,000.00, risk 0.50%/trade, slippage 0.5 pips/fill, financing 3.0%/yr
Evaluation window: 2016-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2016-01-03 → 2026-11-19  8,435.45 → 9,756.79 GBP  +15.7%  +1.3%  -10.9%  0.26    132 (1.0/mo)  30%    1.32           +0.24

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
EUR_USD     6       +377.95    33%    +1.59
USD_CHF     5       +110.48    40%    +0.49
USD_CNH     11      +605.08    36%    +1.40
USD_CZK     8       -181.27    12%    -0.52
USD_DKK     5       +81.18     40%    +0.37
USD_HUF     5       +68.96     20%    +0.27
USD_JPY     10      +859.41    10%    +2.21
USD_MXN     8       +53.76     25%    +0.21
USD_SEK     3       +74.71     67%    +0.53
USD_THB     7       -620.00    14%    -1.99
USD_TRY     57      -458.09    32%    -0.20
USD_ZAR     7       +187.15    43%    +0.65

Exit reasons: {'stop': 115, 'exit': 10, 'end_of_data': 7}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 7.5 / max 8; margin used avg 9% / max 57% of equity; open risk to stops avg 18.9% / max 30.5% of equity

Asset class  Trades  P/L      Win %  Avg R
-----------  ------  -------  -----  -----
CHF          5       +110.48  40%    +0.49
CNH          11      +605.08  36%    +1.40
CZK          8       -181.27  12%    -0.52
DKK          5       +81.18   40%    +0.37
EUR          6       +377.95  33%    +1.59
HUF          5       +68.96   20%    +0.27
JPY          10      +859.41  10%    +2.21
MXN          8       +53.76   25%    +0.21
SEK          3       +74.71   67%    +0.53
THB          7       -620.00  14%    -1.99
TRY          57      -458.09  32%    -0.20
ZAR          7       +187.15  43%    +0.65

=== Criteria
P1: avgR -0.001 PF 0.96 trades 168 maxDD -24.4% peak margin 74% Sharpe -0.09 -> avgR>=0.1 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% PASS, margin<=100% PASS
P2: avgR +0.236 PF 1.32 trades 132 maxDD -10.9% peak margin 57% Sharpe 0.26 -> avgR>=0.1 PASS, PF>=1.2 PASS, trades>=100 PASS, maxDD<=25% PASS, margin<=100% PASS
Full period without best group (CNH): avgR +0.002 -> PASS
OVERALL: FAIL
```

### fx-mom
```
Variant fx-mom, equity 10,000

=== P1
Strategy: fx-mom
Account: GBP, start equity 10,000.00, risk 0.50%/trade, slippage 0.5 pips/fill, financing 3.0%/yr
Evaluation window: 2006-01-01 → 2016-01-01 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2006-01-01 → 2015-12-30  9,219.96 → 5,208.79 GBP  -43.5%  -5.6%  -45.9%  -0.59   585 (4.9/mo)  33%    0.69           -0.20

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AUD_USD     36      +158.01    44%    +0.13
EUR_USD     15      +96.13     27%    +0.08
GBP_USD     30      -319.74    33%    -0.30
NZD_USD     36      -83.37     28%    -0.13
USD_CAD     28      -235.90    32%    -0.28
USD_CHF     23      -291.11    26%    -0.33
USD_CNH     17      +440.31    65%    +0.85
USD_CZK     41      -187.47    29%    -0.13
USD_DKK     13      +4.26      23%    -0.02
USD_HKD     36      -2,110.68  17%    -1.60
USD_HUF     33      -424.82    24%    -0.33
USD_JPY     34      +496.43    44%    +0.46
USD_MXN     31      -212.16    29%    -0.15
USD_NOK     28      +288.58    57%    +0.30
USD_PLN     31      -128.90    39%    -0.12
USD_SEK     24      +102.98    38%    +0.22
USD_SGD     18      +340.65    39%    +0.38
USD_THB     45      -1,363.81  20%    -0.88
USD_TRY     28      -556.90    21%    -0.55
USD_ZAR     38      -259.90    37%    -0.20

Exit reasons: {'exit': 314, 'stop': 271}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 6.7 / max 10; margin used avg 33% / max 198% of equity; open risk to stops avg 5.9% / max 16.7% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
AUD          36      +158.01    44%    +0.13
CAD          28      -235.90    32%    -0.28
CHF          23      -291.11    26%    -0.33
CNH          17      +440.31    65%    +0.85
CZK          41      -187.47    29%    -0.13
DKK          13      +4.26      23%    -0.02
EUR          15      +96.13     27%    +0.08
GBP          30      -319.74    33%    -0.30
HKD          36      -2,110.68  17%    -1.60
HUF          33      -424.82    24%    -0.33
JPY          34      +496.43    44%    +0.46
MXN          31      -212.16    29%    -0.15
NOK          28      +288.58    57%    +0.30
NZD          36      -83.37     28%    -0.13
PLN          31      -128.90    39%    -0.12
SEK          24      +102.98    38%    +0.22
SGD          18      +340.65    39%    +0.38
THB          45      -1,363.81  20%    -0.88
TRY          28      -556.90    21%    -0.55
ZAR          38      -259.90    37%    -0.20

=== P2
Strategy: fx-mom
Account: GBP, start equity 10,000.00, risk 0.50%/trade, slippage 0.5 pips/fill, financing 3.0%/yr
Evaluation window: 2016-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2016-01-03 → 2026-11-19  5,181.71 → 2,269.71 GBP  -56.2%  -7.3%  -56.4%  -0.85   576 (4.4/mo)  31%    0.56           -0.27

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AUD_USD     36      -252.62    17%    -0.39
EUR_USD     6       -34.61     33%    -0.31
GBP_USD     26      -200.63    23%    -0.39
NZD_USD     30      -182.27    27%    -0.38
USD_CAD     27      -204.61    33%    -0.39
USD_CHF     27      -173.72    30%    -0.42
USD_CNH     34      +42.64     47%    +0.08
USD_CZK     23      -72.75     39%    -0.19
USD_DKK     8       +48.27     50%    +0.26
USD_HKD     35      -283.48    26%    -0.42
USD_HUF     30      +51.96     47%    +0.11
USD_JPY     43      +55.70     28%    +0.10
USD_MXN     44      -373.80    27%    -0.41
USD_NOK     41      -448.77    22%    -0.58
USD_PLN     33      -61.59     39%    -0.08
USD_SEK     28      -59.55     32%    -0.07
USD_SGD     15      +69.40     53%    +0.20
USD_THB     28      -335.66    18%    -0.67
USD_TRY     28      -178.44    32%    -0.47
USD_ZAR     34      -205.71    32%    -0.37

Exit reasons: {'exit': 319, 'stop': 251, 'end_of_data': 6}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 7.0 / max 9; margin used avg 25% / max 76% of equity; open risk to stops avg 7.3% / max 16.0% of equity

Asset class  Trades  P/L      Win %  Avg R
-----------  ------  -------  -----  -----
AUD          36      -252.62  17%    -0.39
CAD          27      -204.61  33%    -0.39
CHF          27      -173.72  30%    -0.42
CNH          34      +42.64   47%    +0.08
CZK          23      -72.75   39%    -0.19
DKK          8       +48.27   50%    +0.26
EUR          6       -34.61   33%    -0.31
GBP          26      -200.63  23%    -0.39
HKD          35      -283.48  26%    -0.42
HUF          30      +51.96   47%    +0.11
JPY          43      +55.70   28%    +0.10
MXN          44      -373.80  27%    -0.41
NOK          41      -448.77  22%    -0.58
NZD          30      -182.27  27%    -0.38
PLN          33      -61.59   39%    -0.08
SEK          28      -59.55   32%    -0.07
SGD          15      +69.40   53%    +0.20
THB          28      -335.66  18%    -0.67
TRY          28      -178.44  32%    -0.47
ZAR          34      -205.71  32%    -0.37

=== Criteria
P1: avgR -0.201 PF 0.69 trades 585 maxDD -45.9% peak margin 198% Sharpe -0.59 -> avgR>=0.1 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% FAIL, margin<=100% FAIL
P2: avgR -0.266 PF 0.56 trades 576 maxDD -56.4% peak margin 76% Sharpe -0.85 -> avgR>=0.1 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% FAIL, margin<=100% PASS
Full period without best group (JPY): avgR -0.268 -> FAIL
OVERALL: FAIL
```

### fx-combo
```
Variant fx-combo, equity 10,000

=== P1
Strategy: fx-combo
Account: GBP, start equity 10,000.00, risk 0.50%/trade, slippage 0.5 pips/fill, financing 3.0%/yr
Evaluation window: 2006-01-01 → 2016-01-01 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2006-01-01 → 2015-12-30  9,207.50 → 5,548.50 GBP  -39.7%  -4.9%  -42.5%  -0.55   524 (4.4/mo)  33%    0.70           -0.19

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AUD_USD     26      +144.53    46%    +0.16
EUR_USD     20      +213.72    50%    +0.29
GBP_USD     27      -296.96    30%    -0.31
NZD_USD     29      -364.18    31%    -0.37
USD_CAD     25      -347.89    24%    -0.39
USD_CHF     24      -382.92    25%    -0.43
USD_CNH     12      +787.66    75%    +2.27
USD_CZK     27      -288.84    22%    -0.26
USD_DKK     20      +583.71    45%    +0.97
USD_HKD     33      -1,940.08  15%    -1.85
USD_HUF     22      -153.44    27%    -0.17
USD_JPY     25      +430.37    24%    +0.67
USD_MXN     30      -304.93    33%    -0.30
USD_NOK     24      +111.95    58%    +0.18
USD_PLN     28      -197.68    36%    -0.19
USD_SEK     26      +163.12    38%    +0.29
USD_SGD     32      +5.59      44%    -0.07
USD_THB     37      -1,109.56  19%    -0.89
USD_TRY     31      -558.55    23%    -0.55
USD_ZAR     26      -170.07    31%    -0.20

Exit reasons: {'stop': 274, 'exit': 250}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 6.7 / max 9; margin used avg 30% / max 194% of equity; open risk to stops avg 6.5% / max 17.3% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
AUD          26      +144.53    46%    +0.16
CAD          25      -347.89    24%    -0.39
CHF          24      -382.92    25%    -0.43
CNH          12      +787.66    75%    +2.27
CZK          27      -288.84    22%    -0.26
DKK          20      +583.71    45%    +0.97
EUR          20      +213.72    50%    +0.29
GBP          27      -296.96    30%    -0.31
HKD          33      -1,940.08  15%    -1.85
HUF          22      -153.44    27%    -0.17
JPY          25      +430.37    24%    +0.67
MXN          30      -304.93    33%    -0.30
NOK          24      +111.95    58%    +0.18
NZD          29      -364.18    31%    -0.37
PLN          28      -197.68    36%    -0.19
SEK          26      +163.12    38%    +0.29
SGD          32      +5.59      44%    -0.07
THB          37      -1,109.56  19%    -0.89
TRY          31      -558.55    23%    -0.55
ZAR          26      -170.07    31%    -0.20

=== P2
Strategy: fx-combo
Account: GBP, start equity 10,000.00, risk 0.50%/trade, slippage 0.5 pips/fill, financing 3.0%/yr
Evaluation window: 2016-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades        Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  ------------  -----  -------------  -----
Window  2016-01-03 → 2026-11-19  5,522.79 → 4,322.46 GBP  -21.7%  -2.2%  -24.6%  -0.44   502 (3.8/mo)  34%    0.82           -0.09

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AUD_USD     35      -218.90    31%    -0.25
EUR_USD     16      +133.25    69%    +0.37
GBP_USD     21      -156.93    33%    -0.31
NZD_USD     30      -268.53    23%    -0.40
USD_CAD     26      -77.33     38%    -0.12
USD_CHF     27      +26.78     41%    +0.05
USD_CNH     24      +170.76    46%    +0.30
USD_CZK     21      -120.25    29%    -0.25
USD_DKK     24      +403.00    50%    +0.75
USD_HKD     26      -296.60    19%    -0.48
USD_HUF     23      +46.44     39%    +0.09
USD_JPY     23      +200.01    26%    +0.46
USD_MXN     28      -53.56     36%    -0.06
USD_NOK     31      -413.47    26%    -0.57
USD_PLN     22      +98.81     41%    +0.17
USD_SEK     33      +9.22      30%    +0.01
USD_SGD     25      -146.08    44%    -0.25
USD_THB     28      -350.61    18%    -0.55
USD_TRY     19      -147.36    37%    -0.32
USD_ZAR     20      -5.92      35%    -0.03

Exit reasons: {'exit': 261, 'stop': 236, 'end_of_data': 5}. Signals skipped (below minimum size, whole run): 0
Exposure: open positions avg 7.1 / max 8; margin used avg 19% / max 73% of equity; open risk to stops avg 6.6% / max 14.8% of equity

Asset class  Trades  P/L      Win %  Avg R
-----------  ------  -------  -----  -----
AUD          35      -218.90  31%    -0.25
CAD          26      -77.33   38%    -0.12
CHF          27      +26.78   41%    +0.05
CNH          24      +170.76  46%    +0.30
CZK          21      -120.25  29%    -0.25
DKK          24      +403.00  50%    +0.75
EUR          16      +133.25  69%    +0.37
GBP          21      -156.93  33%    -0.31
HKD          26      -296.60  19%    -0.48
HUF          23      +46.44   39%    +0.09
JPY          23      +200.01  26%    +0.46
MXN          28      -53.56   36%    -0.06
NOK          31      -413.47  26%    -0.57
NZD          30      -268.53  23%    -0.40
PLN          22      +98.81   41%    +0.17
SEK          33      +9.22    30%    +0.01
SGD          25      -146.08  44%    -0.25
THB          28      -350.61  18%    -0.55
TRY          19      -147.36  37%    -0.32
ZAR          20      -5.92    35%    -0.03

=== Criteria
P1: avgR -0.186 PF 0.70 trades 524 maxDD -42.5% peak margin 194% Sharpe -0.55 -> avgR>=0.1 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% FAIL, margin<=100% FAIL
P2: avgR -0.092 PF 0.82 trades 502 maxDD -24.6% peak margin 73% Sharpe -0.44 -> avgR>=0.1 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% PASS, margin<=100% PASS
Full period without best group (DKK): avgR -0.185 -> FAIL
OVERALL: FAIL
```
