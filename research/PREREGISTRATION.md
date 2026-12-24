# Holdout test, written before opening 2019-01-01 to 2024-03-28
Strategy: research/strategy.py signal(), unchanged. One run. No re-tuning afterwards.
- DESK-GRADE: net Sharpe >= 0.5 AND max drawdown no worse than -25%
- CONSISTENT BUT UNPROVEN: 0 < Sharpe < 0.5
- FAIL: Sharpe <= 0
5.2 years gives a Sharpe standard error of about 0.44, so a pass can't prove the edge.
Contamination: rules are textbook (known to work historically), and the project handoff
already reported WTI-only carry results that include 2019-2024.
