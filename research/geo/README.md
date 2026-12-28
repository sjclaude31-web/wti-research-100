# Geopolitics odds log (Polymarket)
`python research/geo/polymarket.py` appends today's market odds for oil-relevant questions to odds.csv. Read only; no trading.
The odds are the market's forecast, not ours, and are not an input to any model or to the frozen paper test.
`thin` = under $50k traded or a bid/ask gap over 5 points: treat as rough. The question list is hand-picked and will need replacing as markets close.
