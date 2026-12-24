# Diversified carry + trend, written before any backtest of the wide universe
Rule: the crude strategy's forecast (0.5 trend + 0.5 carry, research/ideas/quant.py), entry 0.5 / exit 0, unchanged parameters.
Universe, chosen on pre-2019 data only: >=5y history by end-2018, one contract per near-duplicate (corr > 0.97, keep longest),
cost per trade side < 1% of annual vol. Equal risk per asset class, then per instrument. 10% vol target, gross notional uncapped
(bonds/rates need notional), same drawdown control. Costs: dataset half-spread + 0.5bp per side, x4 pre-2000, x2 2000-05.
One run on 1987-2018 and 2019-Mar 2024. No retuning. Requested bar: Sharpe >= 2.0, >= 65% winning trades, max drawdown <= 20%.
Known contamination: crude legs were already seen on 2019-24; the instrument list is today's list (survivorship); rules are well-known.
