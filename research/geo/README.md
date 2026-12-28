# Geopolitics odds log (Polymarket)
`python research/geo/polymarket.py` appends today's market odds for oil-relevant questions to odds.csv. Read only; no trading.
The odds are the market's forecast, not ours, and are not an input to any model or to the frozen paper test.
`thin` = under $50k traded or a bid/ask gap over 5 points: treat as rough. The question list is hand-picked and will need replacing as markets close.

## Do the odds lead oil? Not shown (leadlag.py, run 28 Dec 2026)
Only two questions had 40+ trading days of history (most markets opened late November 2026).
- Iran blockade lifted by 31 Mar: odds vs next-day oil return -0.08 (noise band +/-0.26); same day -0.25.
- Russia-Ukraine ceasefire by end 2027: next day +0.02; oil moving FIRST then odds +0.37 (band 0.30), one hit among several looks.
Keep logging and re-test once there are several months. Until then the odds are context, not a signal.
