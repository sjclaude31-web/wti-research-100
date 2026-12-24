# Petroleum carry + trend: result
| | Sharpe | Return/yr | Vol | Max DD | $100 becomes |
|---|---|---|---|---|---|
| Dev, 1986-2018 (after red-team fixes) | 0.51 | 4.1% | 8.0% | -20.6% | $350 |
| Holdout, 2019-Mar 2024 (opened once) | 0.04 | 0.3% | 7.1% | -15.8% | $100.11 |
Holdout beats 17% of random-timing nulls; alpha vs SP+CL -0.4%/yr (t=-0.1).
Preregistered verdict: CONSISTENT BUT UNPROVEN (0 < Sharpe < 0.5). Not desk-grade. Deflated Sharpe on dev: 0.15.
The 2019-2024 holdout is now SPENT: any later variant tested on it is in-sample.
Reproduce: build_data.py, dev_run.py, holdout_run.py. Blotter: trades.csv. Equity: equity.csv.

# Tanker flows (PortWatch, 2019-2026): all five preregistered tests FAIL
Net Sharpe: Hormuz -0.61, Red Sea 0.09, Malacca 0.20, Cape share -0.16, Hormuz event rule 0.00. Best null percentile 81%.
Always-long reference: 0.55. Returns after Mar 2024 use spot as a proxy. Reproduce: data/fetch_portwatch.py, research/tanker_test.py.
2026 closure: first usable PortWatch week was 2026-03-11 with WTI already at 86.80 (65.30 two weeks earlier).

# Diversified carry + trend: 111 futures markets, same rule, no retuning
| Net of costs | 1987-2018 | 2019-Mar 2024 |
|---|---|---|
| Preregistered run | Sharpe 0.92, max DD -20.4% | Sharpe 0.18, max DD -15.2% |
| After stale-market fix (post-hoc) | Sharpe 0.90, max DD -20.4% | Sharpe 0.59, max DD -13.7% |
Winning trades 33-39%, payoff about 3.3x. Requested bar (Sharpe 2.0, 65% wins) NOT met.
The fix blocks markets with frozen prices or uneconomic costs; ethanol alone cost 3.4%/yr in the first run. It was made
after seeing 2019-24, so 0.59 is not a clean out-of-sample figure. In 2019-24 it beats 70% of random timings; alpha t = 0.7.
Reproduce: data/fetch_universe.py, research/diversified.py (add --raw for the preregistered run).

# Small-account version (15 micro/mini markets, whole contracts): FAILS its preregistered bar
| Account, 10% vol target | Sharpe 1987-2018 | Sharpe 2019-Mar 2024 | Max DD 2019-24 |
|---|---|---|---|
| $12k | -0.14 | -0.53 | -19.3% |
| $25k | 0.28 | 0.16 | -17.7% |
| $50k | 0.38 | -0.20 | -21.4% |
| $100k | 0.44 | 0.15 | -16.5% |
| Fractional contracts (ideal) | 0.52 | 0.15 | -15.8% |
$12k at 15% vol: 0.08 / -0.06. Drawdowns are % of starting capital; 1987-2018 drawdowns were 41-52%.
Not tuned further. Reproduce: research/small_account.py.

# Swarm 2: automatic price-only model on 23 markets. FAILED the sealed test
Two of ~25 tried signals were admitted (four-speed trend; yearly-refit ridge). Rules fixed in SWARM2_PREREG.md, model frozen in git before opening.
| Net of costs | 1990-2018 (built on) | 2019-Mar 2024 (check) | Apr 2024-Dec 2026 (sealed, opened once) |
|---|---|---|---|
| Sharpe | 0.86 | 0.58 | **-0.71** |
| Return a year | 9.5% | 6.3% | -7.5% |
| Max drawdown | -19.6% | -11.8% | **-29.7%** |
| $100 becomes | $1,318 | $136 | **$80** |
| Beats random timing | 96% | 73% | 3% |
| Winning trades | 21% | 19% | 20% |
Caveats: 2.7 years is short (standard error ~0.6); the Yahoo feed is worse than adjusted futures (2012-Mar 2024 Sharpe 0.26 vs 0.53),
so part of the gap may be data quality. The period is now spent: do not tune on it. WTI alone: 0.42 / -0.05 / -0.56.

# Volatility premium with a contango filter (VOL_PREREG.md): FAILED the sealed test
| Net Sharpe (max drawdown, months won) | to 2018 | 2019-Mar 2024 | Apr 2024-Dec 2026 (sealed) |
|---|---|---|---|
| V1 short VIX futures in contango | 0.42 (-15%, 53%) | 0.57 (-9%, 60%) | **-0.67 (-22%, 55%)** |
| V2 sell WTI variance when OVX > realised | -0.04 (-26%, 65%) | -0.47 (-34%, 71%) | **-0.13 (-15%, 77%)** |
| V3 both | 0.37 (-24%, 61%) | -0.10 (-28%, 65%) | **-0.59 (-22%, 61%)** |
V2 is the 65% trap: it wins 65-77% of the time and still loses money, because rare losses are huge (March 2020: -25% in a month).
The first run had a sign bug in V1 (pandas minus on booleans inverts them), spotted from an impossible beta; the table is the
corrected run of the committed rule, so the sealed period was seen once by the wrong V1 first. V2 was unaffected.
V2 is a synthetic variance proxy built on Yahoo data, not traded option prices. April 2024 onward is now spent for these rules too.

# Swarm 3: curve-based strategies (three researchers + red team). Holdout verdict: WEAK, no usable edge
Rules in s3/PREREG.md, model frozen in git before 2019-Mar 2024 was opened once (s3/open_holdout.py).
| Family (development 1990-2018, net of costs) | Logged trials | Result |
|---|---|---|
| Curve signals ranked across 36 commodities | 15 | best Sharpe 0.39, none admitted (costs) |
| Calendar spreads, WTI-Brent, cracks | 21 | none admitted; daily spread versions -4 to -8 net |
| WTI timing from curve and Brent | 20 | one admitted: curve composite, 0.61 |

| WTI curve composite, 10% vol | Sharpe | Return/yr | Max DD | $100 becomes |
|---|---|---|---|---|
| Development 1991-2018 | 0.61 | 6.1% | -20.5% | $475 |
| **Holdout 2019-Mar 2024** | **0.11** | 1.2% | **-26.2%** | $104 |
| Always long WTI, same holdout | 0.46 | 4.9% | -22.3% | $126 |

Holdout beats 25% of random timings. Red team found no look-ahead but put the deflated Sharpe probability at 0.71-0.81 (bar 0.95).
Kelly: on a shrunk Sharpe of 0.06, full Kelly is a 6% vol target and quarter Kelly 1.4%, which is close to not trading.
"WTI" here is the pysystemtrade December contract (rolled once a year), not the monthly front.
2019-Mar 2024 is now spent for these families. COT positioning and EIA inventories were not tested (sites blocked).

# Positioning (CFTC) + inventories (EIA) for WTI (s3/ALT_PREREG.md): FAILED
Five textbook signals, equal weight, rules committed before the run (s3/alt_test.py).
| Net Sharpe (max drawdown) | 1990-2018 | 2019-Mar 2024 | Apr 2024-Dec 2026 | 2019-2026 |
|---|---|---|---|---|
| Composite (the only judged model) | 0.21 (-38%) | 0.31 (-20%) | -0.21 (-12%) | 0.13 (-20%) |
| Always long WTI, same sizing | 0.29 (-42%) | 0.46 (-22%) | 0.33 (-13%) | 0.41 (-22%) |

2019-2026 beats 8% of random timings. Components, reported only: inventory surprise -0.33, inventory level -0.21, flow -0.12,
crowding 0.49 (but -0.12 in 1990-2018), hedging pressure 0.33. Picking the best one now would be hindsight.
All periods are now spent for these signals. The only clean test left for anything here is forward, on new data.

# Swarm 4: cross-commodity positioning and energy fundamentals (s4/PREREG.md): nothing admitted
Development 1990-2018, net of costs. The 2019-2026 holdout was NOT opened and stays unspent for these families.
- CFTC positioning ranked across 21 commodities, 5 specs: Sharpe -0.03 to -0.68 (about zero before costs).
- EIA fundamentals on crude, products and natural gas, 9 specs: best 0.46 (product supplied), below the 0.5 bar.

# Forward paper test (research/forward/), started on data of 2026-12-23
The frozen carry+trend rule on current Yahoo data: 47 markets, 36 tradable. Simulated money only; no result yet.
Pass bar (forward/README.md): 12 months, net Sharpe >= 0.5, max drawdown <= 20%. Run paper.py each weekday.
