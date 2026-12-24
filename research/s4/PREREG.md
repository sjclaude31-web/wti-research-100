# Swarm 4: positioning and energy fundamentals. Written before any swarm 4 return was computed.
Markets: commodities with both CFTC data and a Yahoo front-month feed (data4.py). Returns: pysystemtrade to 2024-03-28, then Yahoo (roll-cleaned).
Periods: development 1990-2018 | HOLDOUT 2019-01-01 to 2026-12, opened ONCE, after the model is frozen in git.
Returns in the holdout were seen by trend/carry tests here; no positioning or fundamental signal has been computed on them
(except the five WTI signals in s3/ALT_PREREG.md, which failed and are spent).
Families: (D) CFTC positioning ranked across commodities, (E) EIA fundamentals on the energy complex. At most 20 logged trials and 2 submissions each.
Admission on development: net Sharpe >= 0.5; both halves > 0; 2x-cost and one-extra-day Sharpe > 0.25; beats >= 95% of random timings;
passes lab.leak_check; survives an independent red team. Final model: equal-risk average of admitted signals.
Holdout "edge found": Sharpe >= 0.5 AND beats >= 95% of random timings AND max drawdown <= 20%. "Weak": Sharpe > 0. Else "failed".
Cumulative trials in this repo before this file: about 140. Any pass must be read with that in mind.
