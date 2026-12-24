# Swarm 3: curve-based commodity strategies. Written before any swarm 3 return was computed.
Data: pysystemtrade multiple-contract prices, Ags/Metals/OilGas, front and next contract. Harness: lab.py.
Periods: development 1990-2018 | HOLDOUT 2019-01-01 to 2024-03-28, opened ONCE after the model is frozen in git.
The holdout years were seen by earlier trend/carry tests in this repo, not by the families below.
Researchers may use dev.pkl only, log every trial, submit at most 2 signals each.
Families: (A) curve signals ranked across commodities, (B) calendar spreads and oil relative value, (C) WTI timing from curve and cross-market data.
Admission (all, on development): net Sharpe >= 0.5; both halves > 0; Sharpe at 2x costs > 0.25; with one extra day of lag > 0.25;
beats >= 95% of random timings; passes lab.leak_check; survives an independent red team.
Final model: equal-risk average of admitted signals, no fitted weights, re-scaled to 10% vol.
Holdout "edge found": Sharpe >= 0.7 AND max drawdown <= 20% AND beats >= 95% of random timings. "Weak": 0 < Sharpe < 0.7. "Failed": <= 0.
Sharpe standard error over 5.25 years is about 0.44. The user's "quant level" (>= 1.0, ideally 2.0) is reported against, never optimised for.
Sizing afterwards: Kelly fraction f = mu/sigma^2 on a shrunk Sharpe (half of the lower of dev and holdout), using at most quarter Kelly.
