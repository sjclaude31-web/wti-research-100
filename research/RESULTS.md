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
