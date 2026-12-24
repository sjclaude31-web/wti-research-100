"""Offline test of the mark-to-market accounting. No network."""
import pandas as pd, numpy as np
import paper as P

days = pd.DatetimeIndex(["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08", "2027-01-11"])
px = {"A1": pd.Series([100, 100, 110, 121, 121, 133.1], days), "A2": pd.Series([50, 50, 50, 50, 55, 55.0], days),
      "B1": pd.Series([10, 10, 9, 9, 9, 9.0], days)}
def led(asof, rows, dd=1.0, written=None):
    return pd.DataFrame([dict(run_utc=written or asof + "T23:00:00+00:00", asof=asof, market=m, contract=c, weight=w, dd_scale=dd)
                         for m, c, w in rows])
L = pd.concat([led("2027-01-04", [("A", "A1", 1.0), ("B", "B1", -0.5)]),
               led("2027-01-07", [("A", "A2", 0.8), ("B", "B1", -0.5)], dd=0.5)])     # roll A, B unchanged
rate = lambda m: 0.001
empty = pd.DataFrame(columns=P.PCOLS)
r = P.mark(L, px, empty, rate).set_index("date")

# first set: signal 01-04, filled at the 01-05 close (cost only, no P&L)
assert r.index[0] == "2027-01-05" and r.gross.iloc[0] == 0 and np.isclose(r.cost.iloc[0], 1.5e-3)
assert np.isclose(r.at["2027-01-06", "gross"], 1.0 * .10 + (-0.5) * -.10) and r.at["2027-01-06", "cost"] == 0
assert np.isclose(r.at["2027-01-07", "gross"], .10)
# second set: signal 01-07, filled 01-08. 01-08 P&L still on the old book (A1 flat); roll charges both legs, B nothing
assert np.isclose(r.at["2027-01-08", "gross"], 0) and np.isclose(r.at["2027-01-08", "cost"], (1.0 + 0.8) * .001)
# 01-11: new book, A2 unchanged that day; old contract's +10% must not be earned
assert np.isclose(r.at["2027-01-11", "gross"], 0)
assert np.allclose(r.equity, np.cumprod(1 + r.net)) and r.drawdown.min() <= 0

# incremental marking equals one-shot, and re-running adds nothing
first = P.mark(L, {k: v.iloc[:3] for k, v in px.items()}, empty, rate)
both = pd.concat([first, P.mark(L, px, first, rate)])
assert np.allclose(both.equity, r.equity) and list(both.date) == list(r.index)
assert len(P.mark(L, px, both, rate)) == 0

# a set written on a later New York day cannot be filled earlier than that day
late = led("2027-01-04", [("A", "A1", 1.0)], written="2027-01-07T15:00:00+00:00")
assert P.mark(late, px, empty, rate).date.iloc[0] == "2027-01-07"
# undelevered return divides out the drawdown scale; dd_scale stays in [0.3, 1]
h = P.mark(led("2027-01-04", [("A", "A1", 0.5)], dd=0.5), px, empty, rate).set_index("date")
assert np.isclose(h.at["2027-01-06", "undelev"], 0.10)
assert P.dd_scale(empty) == 1.0 and np.isclose(P.dd_scale(pd.DataFrame({"undelev": [-0.10]})), 0.65)
assert np.isclose(P.dd_scale(pd.DataFrame({"undelev": [-0.5]})), 0.3)
# targets(): synthetic data, first run and a second run with a previous ledger (no network)
idx = pd.bdate_range("2024-06-03", "2026-12-23"); rng = np.random.default_rng(1)
def walk(): return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .015, len(idx)))), idx)
cont, con = {}, {}
for m in P.M:
    x = walk()
    for f in ("Close", "Open"): cont[(f, P.CONT[m])] = x
    for y, mo in P.candidates(m, idx[-1]):
        for yy, k in ((y, 1.0), (y + 1, .9)):
            con[P.sym(m, yy, mo)] = pd.DataFrame({"Close": x * k * (1 - .002 * mo), "Volume": 1000.0})
cont = pd.DataFrame(cont)
t1 = P.targets(idx[-2], cont.loc[:idx[-2]], con, pd.DataFrame(columns=P.LCOLS), 1.0, "2026-12-23T00:00:00+00:00")
t2 = P.targets(idx[-1], cont, con, t1, 1.0, "2026-12-24T00:00:00+00:00")
assert len(t1) == len(t2) == len(P.M) and (t1.status == "ok").sum() > 30 and t2.weight.notna().all()
print("mark-to-market and target tests passed")
