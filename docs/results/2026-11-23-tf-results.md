# Results: diversified trend-following (27 markets)

Pre-registration: `2026-11-23-tf-preregistration.md` (committed in 92b41be, before any non-FX price history was downloaded).

## Verdict: both variants FAIL. Neither goes forward.

| Variant | Period | Trades | Avg R (≥ +0.10) | Profit factor (≥ 1.2) | Max DD (≤ 25%) | Peak margin (≤ 100%) | Result |
|---|---|---|---|---|---|---|---|
| TF-TURTLE55 | P1 2006–2015 | 1,215 | +0.02 ✗ | 1.00 ✗ | −25.6% ✗ | 33% ✓ | Fail |
| TF-TURTLE55 | P2 2016–2026 | 1,238 | −0.18 ✗ | 0.73 ✗ | −48.2% ✗ | 34% ✓ | Fail |
| TF-CHANDELIER50 | P1 2006–2015 | 1,176 | −0.04 ✗ | 0.91 ✗ | −22.5% ✓ | 21% ✓ | Fail |
| TF-CHANDELIER50 | P2 2016–2026 | 1,122 | −0.11 ✗ | 0.78 ✗ | −28.4% ✗ | 21% ✓ | Fail |

Robustness check (full period, best asset class removed): Turtle −0.14R (without metals),
Chandelier −0.10R (without energy). Both **fail**.

Full-period Sharpe: Turtle −0.18, Chandelier −0.30. Each variant was run once. The account-size
feasibility runs were pre-registered only for a passing variant, so they weren't run.

## Diagnostics (after the verdict)

**Financing explains much of the loss, but not the failure.** Average R per trade before the
(pessimistic) 5%/yr financing charge:

| Variant | P1 2006–2015 | P2 2016–2026 | Financing cost per trade |
|---|---|---|---|
| TF-TURTLE55 | **+0.23** | +0.04 | 0.22R |
| TF-CHANDELIER50 | +0.09 | +0.04 | 0.13–0.15R |

- **2006–2015 had a genuine trend-following edge before financing** (Turtle +0.23R), consistent
  with the published managed-futures record (2008 and the commodity trends).
- **2016–2026 had almost none:** +0.04R before *any* financing, below the +0.10R bar even if
  financing were free. The verdict doesn't depend on the financing assumption.
- **CFD financing is structurally expensive for trend-following.** It's charged on position
  value, so low-volatility markets held in large sizes pay the most: bonds 0.29–0.44R per trade,
  FX 0.19–0.29R, metals and energy 0.06–0.15R. Institutional trend-followers trade futures,
  where there's no retail financing markup.
- Before financing, by asset class (Turtle): metals +0.46R, energy +0.35R, agriculture +0.22R,
  bonds +0.09R, equities 0.00R, FX −0.01R. Trends showed up in commodities. FX had none,
  which is consistent with v1–v3.

**Other notes**
- "Signals skipped" counts signal-days, not distinct trades. A breakout signal that persists
  while too small to size is counted on each day. Even at £10,000, UK 100 and platinum were often
  below OANDA's minimum size at 0.25% risk (UK 100: 27–81 trades vs ~90 for other markets).
  On the actual £100 account, most of this universe couldn't be traded at all.
- Data holes: Australia 200 has three gaps in 2011–12 (up to 15 days) and platinum one gap in
  Dec 2010 (19 days). Everything else is exchange holidays.

## Conclusion
Eight pre-registered variants have now failed: FX trend (H1, H4, D), FX mean reversion, and
diversified multi-asset trend. The only real edge found (multi-asset trend, 2006–2015, before
financing) faded in the last decade, and on a retail CFD account its financing costs are about
as large as the historical edge. **There's no evidence-backed strategy to automate on this account.**

## Full reports

### turtle
```
[tf-turtle55 @ £10,000: ran in 72s]

=== P1
Strategy: tf_turtle55
Account: GBP, start equity 10,000.00, risk 0.25%/trade, slippage 0.5 pips/fill, financing 5.0%/yr
Evaluation window: 2006-01-01 → 2016-01-01 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades          Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  --------------  -----  -------------  -----
Window  2006-01-01 → 2015-12-31  9,832.38 → 9,957.83 GBP  +1.3%   +0.1%  -25.6%  0.06    1215 (10.1/mo)  30%    1.00           +0.01

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AU200_AUD   51      -445.11    25%    -0.36
AUD_USD     54      +186.22    30%    +0.15
BCO_USD     42      +915.59    40%    +0.90
CORN_USD    48      -56.50     21%    -0.02
DE10YB_EUR  46      -488.60    22%    -0.41
DE30_EUR    42      +12.87     36%    +0.03
EUR_USD     46      +299.69    35%    +0.30
GBP_USD     59      -461.22    22%    -0.26
JP225_USD   46      -26.12     24%    -0.04
NAS100_USD  43      +151.13    42%    +0.15
NATGAS_USD  56      -254.95    29%    -0.16
SOYBN_USD   35      +470.71    43%    +0.57
SPX500_USD  47      -281.61    32%    -0.24
SUGAR_USD   39      +408.04    41%    +0.41
UK100_GBP   52      -538.88    17%    -0.55
UK10YB_GBP  43      -272.48    30%    -0.26
USB10Y_USD  46      -819.50    20%    -0.68
USB30Y_USD  39      -221.92    26%    -0.21
USD_CAD     51      -243.57    25%    -0.14
USD_CHF     49      -224.33    24%    -0.17
USD_JPY     47      -185.88    28%    -0.14
WHEAT_USD   46      -43.14     28%    +0.01
WTICO_USD   38      +913.22    45%    +1.02
XAG_USD     40      +348.93    30%    +0.30
XAU_USD     39      +537.01    31%    +0.53
XCU_USD     44      +371.53    41%    +0.38
XPT_USD     27      +9.42      33%    +0.12

Exit reasons: {'stop': 1215}. Signals skipped (below minimum size, whole run): 353
Exposure: open positions avg 11.4 / max 23; margin used avg 12% / max 33% of equity; open risk to stops avg 4.6% / max 20.2% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
agriculture  168     +779.10    32%    +0.21
bonds        174     -1,802.50  24%    -0.40
energy       136     +1,573.86  37%    +0.50
equities     281     -1,127.73  29%    -0.19
fx           306     -629.09    27%    -0.05
metals       150     +1,266.89  34%    +0.35

=== P2
Strategy: tf_turtle55
Account: GBP, start equity 10,000.00, risk 0.25%/trade, slippage 0.5 pips/fill, financing 5.0%/yr
Evaluation window: 2016-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades         Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  -------------  -----  -------------  -----
Window  2016-01-01 → 2026-11-19  9,953.00 → 5,586.36 GBP  -43.9%  -5.2%  -48.2%  -0.49   1238 (9.5/mo)  26%    0.73           -0.18

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AU200_AUD   51      -407.88    20%    -0.50
AUD_USD     58      -615.81    17%    -0.53
BCO_USD     42      +235.49    29%    +0.33
CORN_USD    40      +533.79    40%    +0.62
DE10YB_EUR  44      -378.79    23%    -0.51
DE30_EUR    54      -201.69    24%    -0.27
EUR_USD     55      -637.40    18%    -0.59
GBP_USD     52      -512.90    29%    -0.53
JP225_USD   40      +69.23     28%    +0.13
NAS100_USD  48      +55.84     33%    +0.08
NATGAS_USD  58      -270.10    22%    -0.24
SOYBN_USD   48      +259.26    29%    +0.21
SPX500_USD  53      -70.65     34%    -0.08
SUGAR_USD   44      -14.79     36%    +0.00
UK100_GBP   29      -204.68    24%    -0.38
UK10YB_GBP  45      -334.80    24%    -0.43
USB10Y_USD  41      -168.14    27%    -0.21
USB30Y_USD  45      -22.79     29%    -0.06
USD_CAD     54      -701.69    15%    -0.68
USD_CHF     48      -464.93    19%    -0.46
USD_JPY     51      -347.64    27%    -0.38
WHEAT_USD   60      -662.86    17%    -0.56
WTICO_USD   47      +109.16    28%    +0.12
XAG_USD     48      -90.55     29%    -0.03
XAU_USD     38      +378.05    42%    +0.76
XCU_USD     41      +128.25    29%    +0.16
XPT_USD     4       +32.51     50%    +0.39

Exit reasons: {'stop': 1224, 'end_of_data': 14}. Signals skipped (below minimum size, whole run): 353
Exposure: open positions avg 10.7 / max 23; margin used avg 12% / max 34% of equity; open risk to stops avg 4.1% / max 23.9% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
agriculture  192     +115.40    29%    +0.01
bonds        175     -904.53    26%    -0.30
energy       147     +74.54     26%    +0.04
equities     275     -759.83    27%    -0.17
fx           318     -3,280.38  21%    -0.53
metals       131     +448.25    34%    +0.27

=== FULL
Strategy: tf_turtle55
Account: GBP, start equity 10,000.00, risk 0.25%/trade, slippage 0.5 pips/fill, financing 5.0%/yr
Evaluation window: 2006-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades         Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  -------------  -----  -------------  -----
Window  2006-01-01 → 2026-11-19  9,832.38 → 5,586.36 GBP  -43.2%  -2.7%  -58.5%  -0.18   2453 (9.8/mo)  28%    0.88           -0.08

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AU200_AUD   102     -852.99    23%    -0.43
AUD_USD     112     -429.59    23%    -0.20
BCO_USD     84      +1,151.08  35%    +0.62
CORN_USD    88      +477.29    30%    +0.27
DE10YB_EUR  90      -867.40    22%    -0.46
DE30_EUR    96      -188.82    29%    -0.14
EUR_USD     101     -337.72    26%    -0.18
GBP_USD     111     -974.12    25%    -0.39
JP225_USD   86      +43.10     26%    +0.04
NAS100_USD  91      +206.97    37%    +0.12
NATGAS_USD  114     -525.05    25%    -0.20
SOYBN_USD   83      +729.97    35%    +0.36
SPX500_USD  100     -352.26    33%    -0.15
SUGAR_USD   83      +393.24    39%    +0.20
UK100_GBP   81      -743.56    20%    -0.49
UK10YB_GBP  88      -607.28    27%    -0.35
USB10Y_USD  87      -987.64    23%    -0.46
USB30Y_USD  84      -244.71    27%    -0.13
USD_CAD     105     -945.26    20%    -0.42
USD_CHF     97      -689.26    22%    -0.31
USD_JPY     98      -533.52    28%    -0.27
WHEAT_USD   106     -706.00    22%    -0.31
WTICO_USD   85      +1,022.38  35%    +0.52
XAG_USD     88      +258.38    30%    +0.12
XAU_USD     77      +915.06    36%    +0.64
XCU_USD     85      +499.77    35%    +0.27
XPT_USD     31      +41.93     35%    +0.16

Exit reasons: {'stop': 2439, 'end_of_data': 14}. Signals skipped (below minimum size, whole run): 353
Exposure: open positions avg 11.1 / max 23; margin used avg 12% / max 34% of equity; open risk to stops avg 4.3% / max 23.9% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
agriculture  360     +894.50    31%    +0.10
bonds        349     -2,707.03  25%    -0.35
energy       283     +1,648.41  31%    +0.26
equities     556     -1,887.56  28%    -0.18
fx           624     -3,909.47  24%    -0.30
metals       281     +1,715.14  34%    +0.31

=== Criteria
P1: avgR +0.015 PF 1.00 trades 1215 maxDD -25.6% peak margin 33% -> avgR>=0.10 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% FAIL, margin<=100% PASS
P2: avgR -0.183 PF 0.73 trades 1238 maxDD -48.2% peak margin 34% -> avgR>=0.10 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% FAIL, margin<=100% PASS
Full period without best class (metals): avgR -0.136 -> FAIL
Full-period Sharpe -0.18
```

### chand
```
[tf-chandelier50 @ £10,000: ran in 70s]

=== P1
Strategy: tf_chandelier50
Account: GBP, start equity 10,000.00, risk 0.25%/trade, slippage 0.5 pips/fill, financing 5.0%/yr
Evaluation window: 2006-01-01 → 2016-01-01 (entries only)

Period  Dates                    Equity                    Return  CAGR   Max DD  Sharpe  Trades         Win %  Profit factor  Avg R
------  -----------------------  ------------------------  ------  -----  ------  ------  -------------  -----  -------------  -----
Window  2006-01-01 → 2015-12-31  10,110.03 → 8,916.64 GBP  -11.8%  -1.2%  -22.5%  -0.15   1176 (9.8/mo)  36%    0.91           -0.04

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AU200_AUD   47      -157.92    36%    -0.20
AUD_USD     50      +17.00     42%    +0.02
BCO_USD     40      +520.97    50%    +0.58
CORN_USD    50      -22.49     24%    -0.01
DE10YB_EUR  49      -496.63    22%    -0.41
DE30_EUR    43      -111.18    33%    -0.11
EUR_USD     50      +25.37     42%    +0.03
GBP_USD     57      -297.69    30%    -0.21
JP225_USD   46      -140.77    28%    -0.13
NAS100_USD  45      -120.98    36%    -0.11
NATGAS_USD  43      +123.80    49%    +0.12
SOYBN_USD   42      +114.47    38%    +0.10
SPX500_USD  43      -255.98    35%    -0.25
SUGAR_USD   42      +206.04    38%    +0.19
UK100_GBP   24      -317.54    17%    -0.58
UK10YB_GBP  35      -29.66     43%    -0.03
USB10Y_USD  41      -323.41    29%    -0.33
USB30Y_USD  40      -134.04    35%    -0.15
USD_CAD     55      -179.01    31%    -0.12
USD_CHF     50      -102.37    30%    -0.09
USD_JPY     49      -92.13     41%    -0.06
WHEAT_USD   43      +127.34    37%    +0.11
WTICO_USD   51      +116.74    37%    +0.12
XAG_USD     46      +18.70     37%    +0.02
XAU_USD     46      +61.45     39%    +0.05
XCU_USD     40      +232.16    42%    +0.23
XPT_USD     9       +48.25     56%    +0.30

Exit reasons: {'stop': 1176}. Signals skipped (below minimum size, whole run): 1043
Exposure: open positions avg 10.6 / max 23; margin used avg 7% / max 21% of equity; open risk to stops avg 1.9% / max 4.9% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
agriculture  177     +425.36    34%    +0.09
bonds        165     -983.74    32%    -0.25
energy       134     +761.50    45%    +0.26
equities     248     -1,104.36  32%    -0.20
fx           311     -628.83    36%    -0.08
metals       141     +360.55    40%    +0.11

=== P2
Strategy: tf_chandelier50
Account: GBP, start equity 10,000.00, risk 0.25%/trade, slippage 0.5 pips/fill, financing 5.0%/yr
Evaluation window: 2016-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                   Return  CAGR   Max DD  Sharpe  Trades         Win %  Profit factor  Avg R
------  -----------------------  -----------------------  ------  -----  ------  ------  -------------  -----  -------------  -----
Window  2016-01-01 → 2026-11-19  8,916.64 → 6,665.07 GBP  -25.3%  -2.6%  -28.4%  -0.49   1122 (8.6/mo)  32%    0.78           -0.11

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AU200_AUD   43      -271.87    19%    -0.45
AUD_USD     51      -374.59    22%    -0.36
BCO_USD     44      +75.00     34%    +0.07
CORN_USD    46      -0.62      37%    +0.00
DE10YB_EUR  40      -109.71    30%    -0.15
DE30_EUR    51      -148.35    22%    -0.23
EUR_USD     42      -227.55    29%    -0.27
GBP_USD     52      -387.30    23%    -0.39
JP225_USD   40      +0.07      38%    -0.03
NAS100_USD  45      +155.55    47%    +0.22
NATGAS_USD  53      -193.96    28%    -0.20
SOYBN_USD   46      -7.88      41%    -0.02
SPX500_USD  47      +7.85      36%    -0.00
SUGAR_USD   43      -53.89     37%    -0.07
UK100_GBP   3       -36.95     0%     -0.61
UK10YB_GBP  47      -184.54    32%    -0.24
USB10Y_USD  42      -51.18     38%    -0.07
USB30Y_USD  41      +51.71     34%    +0.06
USD_CAD     43      -331.08    21%    -0.38
USD_CHF     45      -360.08    24%    -0.39
USD_JPY     46      -164.89    35%    -0.20
WHEAT_USD   43      -137.25    26%    -0.17
WTICO_USD   39      +157.06    38%    +0.23
XAG_USD     47      +132.07    38%    +0.20
XAU_USD     42      +176.38    45%    +0.27
XCU_USD     41      +75.33     41%    +0.09

Exit reasons: {'stop': 1112, 'end_of_data': 10}. Signals skipped (below minimum size, whole run): 1043
Exposure: open positions avg 10.3 / max 22; margin used avg 7% / max 21% of equity; open risk to stops avg 1.7% / max 4.1% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
agriculture  178     -199.65    35%    -0.06
bonds        170     -293.72    34%    -0.10
energy       136     +38.10     33%    +0.01
equities     229     -293.70    31%    -0.11
fx           279     -1,845.48  25%    -0.33
metals       130     +383.78    42%    +0.19

=== FULL
Strategy: tf_chandelier50
Account: GBP, start equity 10,000.00, risk 0.25%/trade, slippage 0.5 pips/fill, financing 5.0%/yr
Evaluation window: 2006-01-01 → 2026-11-20 (entries only)

Period  Dates                    Equity                    Return  CAGR   Max DD  Sharpe  Trades         Win %  Profit factor  Avg R
------  -----------------------  ------------------------  ------  -----  ------  ------  -------------  -----  -------------  -----
Window  2006-01-01 → 2026-11-19  10,110.03 → 6,665.07 GBP  -34.1%  -2.0%  -41.7%  -0.30   2298 (9.2/mo)  34%    0.85           -0.07

Instrument  Trades  P/L (GBP)  Win %  Avg R
----------  ------  ---------  -----  -----
AU200_AUD   90      -429.79    28%    -0.32
AUD_USD     101     -357.59    32%    -0.17
BCO_USD     84      +595.97    42%    +0.31
CORN_USD    96      -23.11     30%    -0.01
DE10YB_EUR  89      -606.34    26%    -0.30
DE30_EUR    94      -259.53    27%    -0.18
EUR_USD     92      -202.19    36%    -0.11
GBP_USD     109     -684.99    27%    -0.29
JP225_USD   86      -140.70    33%    -0.08
NAS100_USD  90      +34.57     41%    +0.06
NATGAS_USD  96      -70.16     38%    -0.05
SOYBN_USD   88      +106.59    40%    +0.04
SPX500_USD  90      -248.13    36%    -0.12
SUGAR_USD   85      +152.14    38%    +0.06
UK100_GBP   27      -354.49    15%    -0.59
UK10YB_GBP  82      -214.20    37%    -0.15
USB10Y_USD  83      -374.59    34%    -0.20
USB30Y_USD  81      -82.34     35%    -0.04
USD_CAD     98      -510.09    27%    -0.24
USD_CHF     95      -462.45    27%    -0.23
USD_JPY     95      -257.02    38%    -0.13
WHEAT_USD   86      -9.91      31%    -0.03
WTICO_USD   90      +273.80    38%    +0.17
XAG_USD     93      +150.77    38%    +0.11
XAU_USD     88      +237.83    42%    +0.16
XCU_USD     81      +307.49    42%    +0.16
XPT_USD     9       +48.25     56%    +0.30

Exit reasons: {'stop': 2288, 'end_of_data': 10}. Signals skipped (below minimum size, whole run): 1043
Exposure: open positions avg 10.4 / max 23; margin used avg 7% / max 21% of equity; open risk to stops avg 1.8% / max 4.9% of equity

Asset class  Trades  P/L        Win %  Avg R
-----------  ------  ---------  -----  -----
agriculture  355     +225.71    35%    +0.02
bonds        335     -1,277.47  33%    -0.17
energy       270     +799.60    39%    +0.13
equities     477     -1,398.06  32%    -0.16
fx           590     -2,474.32  31%    -0.20
metals       271     +744.32    41%    +0.15

=== Criteria
P1: avgR -0.041 PF 0.91 trades 1176 maxDD -22.5% peak margin 21% -> avgR>=0.10 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% PASS, margin<=100% PASS
P2: avgR -0.107 PF 0.78 trades 1122 maxDD -28.4% peak margin 21% -> avgR>=0.10 FAIL, PF>=1.2 FAIL, trades>=100 PASS, maxDD<=25% FAIL, margin<=100% PASS
Full period without best class (energy): avgR -0.101 -> FAIL
Full-period Sharpe -0.30
```
