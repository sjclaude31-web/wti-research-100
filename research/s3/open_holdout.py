"""Opens 2019-01-01..2024-03-28 ONCE for the frozen swarm 3 model (signals/c.py), then sizes it (Kelly, drawdown bootstrap)."""
import sys, numpy as np, pandas as pd
import lab, data
sys.path.insert(0, lab.H + "/signals"); import c
P = data.build(None); fn = c.curve_composite
w = lab.book(fn(P), P); x = lab.pnl(w, P)
def row(name, w, a, b):
    z = lab.pnl(w, P)[a:b]; e = (1 + z).cumprod(); h = w.shift(2)[a:b]["CRUDE_W"].fillna(0)
    print(f"{name:28s} SR {lab.sr(z):5.2f}  ret {z.mean()*252:6.1%}  vol {z.std()*252**.5:5.1%}  maxDD {lab.maxdd(z):6.1%}  $100->{100*e.iloc[-1]:5.0f}  months+ {((1+z).resample('ME').prod()>1).mean():.0%}  avg pos {h.mean():+.2f}")
    return z
dev = row("DEV 1991-2018", w, "1991-10-17", "2018-12-31")
ho = row("HOLDOUT 2019-Mar 2024", w, "2019-01-01", "2024-03-28")
null = lab.null_pct(w, P, "out", "2019-01-01", "2024-03-28", n=3000)
print("holdout: beats random timing", round(null, 3), "| 2x cost SR", round(lab.sr(lab.pnl(w, P, cost_mult=2)["2019":]), 2), "| extra day lag SR", round(lab.sr(lab.pnl(w, P, lag=3)["2019":]), 2))
print("by year", (1 + ho).groupby(ho.index.year).prod().sub(1).round(3).to_dict())
long = pd.DataFrame(np.nan, index=P["ret"].index, columns=P["ret"].columns); long["CRUDE_W"] = 1.0
row("reference: always long, holdout", lab.book(long, P), "2019-01-01", "2024-03-28")
s, dd = lab.sr(ho), lab.maxdd(ho)
print("PREREG VERDICT:", "EDGE FOUND" if s >= .7 and dd >= -.20 and null >= .95 else "WEAK" if s > 0 else "FAILED")
# sizing: Kelly on a shrunk Sharpe (half the lower of dev and holdout)
sh = max(0.0, 0.5 * min(lab.sr(dev), s)); vol = 0.10
print(f"shrunk Sharpe {sh:.2f}: full-Kelly vol target = {sh:.0%}, quarter-Kelly vol target = {sh/4:.1%}")
# 5-year drawdown distribution, stationary block bootstrap of daily returns re-centred to the shrunk Sharpe
allx = x["1991-10-17":"2024-03-28"]; z = (allx - allx.mean()) / allx.std()
rng = np.random.default_rng(0); n = len(z); zz = z.values
def path(T=1260, block=21):
    idx = np.empty(T, int); i = rng.integers(n)
    for t in range(T):
        i = rng.integers(n) if rng.random() < 1 / block else (i + 1) % n; idx[t] = i
    return zz[idx]
Z = [path() for _ in range(2000)]
for v in (0.025, 0.05, 0.10):
    d = np.array([lab.maxdd(pd.Series(sh * v / 252 + v / 252**.5 * q)) for q in Z])
    g = np.mean([np.prod(1 + sh * v / 252 + v / 252**.5 * q) - 1 for q in Z])
    print(f"vol {v:.1%}: 5y median maxDD {np.median(d):.1%}, 1-in-20 {np.quantile(d, .05):.1%}, P(DD worse than 20%) {np.mean(d < -.2):.0%}, mean 5y gain {g:.1%}")
