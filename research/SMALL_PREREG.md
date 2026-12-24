# Small-account version, written before its backtest
Same carry + trend rule and stale/cost filter. Whole contracts only, real contract sizes.
Markets (USD micro/mini contracts with history before 2009, <$5k annual risk per contract, cost < 0.5% of vol, one S&P/Dow contract,
no VIX because of gap risk): CAD AUD GBP EUR CHF micros, JPY mini, corn/wheat/soybean minis, copper/gold/WTI micros, nat gas mini, S&P micro, US 2y.
Lots: greedy whole-contract fit to the ideal book, minimising tracking error, reviewed every 5 trading days.
Costs: dataset half-spread + $1 commission per contract per side (x4 pre-2000, x2 2000-05), rolls charged. Capital held constant.
Accounts $12k, $25k, $50k, $100k at 10% vol target; $12k also at 15%. Pass: 2019-24 net Sharpe >= 0.5 and max drawdown <= 20%.
Contamination: 2019-24 already seen for this rule on wider universes; micros did not exist for most of the history.
