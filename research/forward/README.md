# Forward paper test: frozen carry+trend rule (simulated money only, places no orders)

## Preregistered pass bar (written 2026-12-24, before the first ledger entry; do not edit)
Judged on `performance.csv`, from the first fill:
- at least **12 months** of daily marks,
- **net Sharpe >= 0.5** (mean / std of daily net returns x sqrt(252), all days counted, no cash interest),
- **max drawdown <= 20%**.

All three must hold. No parameter, market-list or data-filter changes during the test; a change restarts the clock.
Passing is weak evidence (one year of Sharpe has a standard error of about 1); failing is not proof of no edge.

## Run
    python3 research/forward/paper.py        # once per weekday, ideally after 17:30 New York
    python3 research/forward/test_mtm.py     # offline accounting test
Needs `yfinance pandas numpy` and Yahoo access. Each run marks earlier positions, then appends one row set per data date
(`asof`). A second run on the same data date adds nothing. Run at least weekly: expired contracts vanish from Yahoo.

- `ledger.csv`: targets per market. `weight` = notional / equity (negative = short), held in `contract`.
- `performance.csv`: daily. Signal at close t, filled at the next close, P&L on that exact contract, costs on every
  trade and both legs of a roll.
- Price caches live in `data/forward/` (not committed). Keep `store.pkl`; delete that day's `cont_*`/`contracts_*`
  files to force a refetch after a bad download.

## How this differs from the backtest (`research/diversified.py`)
- **Fewer markets:** 47 Yahoo markets instead of 111 (36 tradable on the first date; the rest lack
  usable deferred-contract data or are stale, and stay flat). No European, Asian or sector futures, no VIX, gasoil or
  ethanol. One contract per product (no mini or duplicate WTI/natgas lines), so class weights differ.
- **Trend input:** Yahoo continuous front with rolls patched by `desk/feed.py`, from 2018. Feed flags several markets
  (`feed.EXCLUDE`: HO, RB, NG, GC, SI, corn, soy, cattle and others) as tracking adjusted futures poorly; they are kept,
  marked `low_quality_feed` in the ledger. Cocoa, Brazilian real and dollar index lack a usable continuous series:
  cocoa and real use the current listed contract's history, dollar index uses the spot index.
- **Carry is built differently.** Backtest: adjacent-contract carry averaged over 1 year (WTI: 1m/3m/1y mean).
  Here: today's two nearest liquid contracts for WTI, Brent, metals and financials; nearest vs the same month a year
  later for seasonal markets (natgas, products, ags). The far leg only has to trade at all, so it can be thin. The average runs over that pair's own past days (when the pair was
  further from expiry), replaced by ledger observations as they accumulate. Treat carry as approximate, above all
  in the first months.
- **Starting state:** the book starts flat. A position opens only when the forecast is beyond +/-0.5.
- **Portfolio vol and drawdown control:** same formulas; drawdown control sees only this test's own equity.
- **Costs:** the dataset half-spread (as of 2024) + 0.5bp per side. No commissions, margin, impact or cash interest.
- **Filters:** stale (>30% unchanged days in 90) and cost (>1% of annual vol). The backtest's history-length,
  bad-price and correlation screens are replaced by the hand-picked list.
- **Fills:** Yahoo daily close, not the official settlement; far contracts can be thin and non-synchronous.
- **Fractional contracts.** A real small account cannot hold these sizes (see the small-account result in RESULTS.md).
