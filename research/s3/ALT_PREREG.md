# Positioning + inventory test for WTI. Written before any return was computed with CFTC or EIA data.
One primary hypothesis: the equal-weight COMPOSITE of five textbook signals. Components are reported, never selected.
1 inventory surprise: short when the weekly crude stock change (ex-SPR) exceeds the prior-5-year same-week average change.
2 inventory level: short when stocks are above the prior-5-year same-week average.
3 flow (Kang-Rouwenhorst-Tang): fade the weekly change in non-commercial net position / open interest.
4 crowding: fade non-commercial net / OI when extreme against its trailing 3 years.
5 hedging pressure (Keynes): long when the 52-week average commercial position is net short, short when net long.
Timing: each release is usable 6 calendar days after its as-of date (later than the real release); fill next close (lab lag).
COT reports dated during US government shutdowns are blanked, because they were published weeks late.
Returns: pysystemtrade December WTI to 2024-03-28, then Yahoo front month (desk/feed.py roll cleaning). 10% vol target, lab.py costs.
Periods: development 1990-2018 | holdout A 2019-Mar 2024 | holdout B Apr 2024-Dec 2026. A and B are opened in the same single run.
PASS: net Sharpe over A+B >= 0.5, AND beats >= 95% of random timings on A+B, AND max drawdown on A+B <= 20%, AND development Sharpe > 0.
Known limits: EIA history is as currently published (revisions not reconstructed); oil's 2020-2026 history is general knowledge to the author.
