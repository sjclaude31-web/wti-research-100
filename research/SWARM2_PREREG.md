# Swarm 2: automatic multi-market model. Written before any result.
Live feed is Yahoo front-month futures (no free history of second months), so models may use PRICES ONLY (no carry).
Periods: development 1990-2018 | check 2019-Mar 2024 (already seen by earlier carry/trend tests, reported but not trusted) |
SEALED Apr 2024-Dec 2026 (Yahoo; nobody has computed any return on it; opened ONCE, after the final model is frozen in git).
Researchers see development data only, use one shared harness (lab.py), log every trial, and submit at most 2 signals each.
Admission: development Sharpe > 0.3 net, beats >= 95% of random timings, positive in both 1990-2004 and 2005-2018, survives 2x costs,
then a red-team check for look-ahead. Final model = equal-risk average of admitted signals. No weights fitted, no tuning on later data.
"Edge confirmed" only if SEALED net Sharpe >= 0.5 AND beats >= 95% of random timings AND max drawdown <= 20%. Otherwise the app says "not proven".
Power warning: 2.7 years gives a standard error of about 0.6 on Sharpe, so one pass is encouraging, not proof.
User's wish (Sharpe 2.0, 65% wins) is reported against, not optimised for.

## Frozen before opening the sealed period
Admitted: quant_ewmac, ml_ridge20 (equal average, desk/frozen.py). Rejected: reversal, spreads, turn-of-month, seasonality, value, skew.
Markets: 23 of 39 (feed_validation.csv rule: daily corr >= 0.9 and bias <= 3%/yr). Sealed run: research/open_sealed.py, once.
