# Volatility premium, conditioned on contango. Written before computing any return.
V1 (stock volatility): short front VIX futures on days after VIX < VIX3M (contango) at the close; flat in backwardation.
V2 (crude volatility): each 21 trading days, sell 30-day WTI variance at OVX if OVX > the last 21 days' realised vol; otherwise skip.
   Payoff per unit vega = (K^2 - RV^2) / (2K), RV capped at 2.5K (standard cap), minus 2 vol points of cost. Synthetic: a pricing proxy, not a traded price.
V3: equal-risk half V1 + half V2.
Sizing: 10% vol target from trailing 1-year realised strategy risk (V1: trailing 60-day VIX-future vol), AND a crash cap:
   V1 notional <= 15% of account (a one-day doubling costs 15%); V2 vega <= 0.25% of account per vol point.
Trade at the NEXT close. V1 costs: 0.2% of notional traded + 12 rolls a year; 3%/yr borrow on the ETF leg.
Data: VIX futures (pysystemtrade) to Mar 2024, then short VIXY. Yahoo ^VIX, ^VIX3M, ^OVX, CL=F (cleaned).
Periods: to 2018 | 2019-Mar 2024 | SEALED Apr 2024-Dec 2026, one run, no variants afterwards.
Pass (sealed): Sharpe >= 0.5, max drawdown <= 20%, positive alpha to the S&P 500. Also reported: months won against the 65% wish, worst day/month,
Contamination: the short-vol premium and its 2018/2020 crashes are famous, and Aug 2024 / Apr 2025 spikes are general knowledge to the author.
