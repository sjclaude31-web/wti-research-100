# Tanker-flow tests, written before computing any return
Data: IMF PortWatch 2019-01 to 2026-12. Returns: WTI front futures to 2024-03, then WTI SPOT % change (proxy: not tradable, no roll yield).
Timing: week ending Sunday is usable from Wednesday's close; filled Thursday's close. History may have been revised since; no vintages exist.
Signals use 28-day average tanker capacity vs the same dates a year earlier (removes seasonality), scaled by its own past volatility, clipped to +/-1. 10% vol target, max 1.5x.
- H1 Hormuz flow down -> LONG crude (lost supply)
- H2 Red Sea (Bab el-Mandeb + Suez) flow down -> LONG crude
- H3 Malacca flow up -> LONG crude (Asian demand)
- H4 Cape of Good Hope share up -> LONG crude (longer voyages, oil tied up at sea)
- H5 Event rule: Hormuz 7-day capacity below 60% of a year earlier -> LONG; exit above 80%
Pass: net Sharpe >= 0.5, |HAC t| > 2.6 (five tests), beats >= 95% of random-timing nulls, AND still positive with 2026 removed.
