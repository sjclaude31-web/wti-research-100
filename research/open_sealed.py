"""Opens the sealed Apr 2024 - Dec 2026 period ONCE for the frozen model, and builds the track record bundled with the app."""
import os, sys, json, hashlib, numpy as np, pandas as pd
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, H + "/../desk"]
import lab, feed, frozen
def run(P):
    P = {**P, "ret": P["ret"][[k for k in P["ret"] if k in frozen.MARKETS]]}; P["cls"] = P["cls"][P["ret"].columns]; P["cost"] = frozen.COST[P["ret"].columns]; P["rolls"] = frozen.ROLLS[P["ret"].columns]
    fs = {k: fn(P["ret"], P["cls"]).reindex_like(P["ret"]) for k, fn in frozen.MODELS.items()}; w = lab.book(frozen.combine(fs), P)
    return P, w, lab.pnl(w, P), {k: lab.pnl(lab.book(f, P), P).sum(axis=1) for k, f in fs.items()}
def won(w, pn, a, b):
    g = np.sign(w.shift(2).fillna(0)); o = []
    for k in g:
        q = (g[k] != g[k].shift()).cumsum(); t = pn[k].groupby(q).sum()[g[k].groupby(q).first() != 0]; s = g.index.to_series().groupby(q).first(); o += list(t[(s[t.index] >= a) & (s[t.index] <= b)])
    return float(np.mean(np.array(o) > 0)), len(o)
def null(w, P, a, b, n=1000):
    """Random entry timing: positions from a random other date, applied to this window. Shifts of at least 60 days."""
    h = w.shift(2).fillna(0)[a:b].values; r = P["ret"].fillna(0)[a:b].values; s = lambda x: x.mean() / x.std(); rng = np.random.default_rng(0); base = s((h * r).sum(1))
    return float(np.mean([s((np.roll(h, int(rng.integers(60, len(h) - 60)), 0) * r).sum(1)) < base for _ in range(n)]))
if __name__ == "__main__":
    adj = run(pd.read_pickle(H + "/locked/lab_full.pkl")); raw = pd.read_pickle(H + "/../data/yahoo/daily.pkl"); r = feed.clean_returns(raw); live = run(dict(ret=r[[k for k in r if k in frozen.MARKETS]], cls=pd.Series(feed.Y)))
    W = [("1990-2018", "Built on", adj, "1990-06-01", "2018-12-31"), ("2019-Mar 2024", "Check", adj, "2019-01-01", "2024-03-28"), ("Apr 2024-Dec 2026", "Unseen", live, "2024-04-01", "2026-12-23")]
    tests, eq, ms = [], [], {k: [] for k in frozen.MODELS}
    for per, lab_, (P, w, pn, mp), a, b in W:
        x = pn.sum(axis=1)[a:b]; wr, n = won(w, pn, a, b)
        tests.append(dict(period=per, label=lab_, sharpe=lab.sharpe(x), ret=float(x.mean() * 252), vol=float(x.std() * 252**.5), maxdd=lab.maxdd(x), months_up=float(((1 + x).resample("ME").prod() > 1).mean()), trades_won=wr, trades=n, end100=float(100 * (1 + x).prod()), null=null(w, P, a, b)))
        eq.append(x); [ms[k].append(mp[k][a:b]) for k in ms]; print(json.dumps(tests[-1])); print("   by model", {k: round(lab.sharpe(mp[k][a:b]), 2) for k in ms}, "by year", (1 + x).groupby(x.index.year).prod().sub(1).round(3).to_dict() if lab_ != "Built on" else "", "| WTI alone", round(lab.sharpe(pn["CL=F"][a:b]), 2))
    o = adj[2].sum(axis=1)["2012":"2024-03-28"]; l = live[2].sum(axis=1)["2012":"2024-03-28"]; j = pd.concat([o, l], axis=1).fillna(0); print("feed agreement 2012-Mar 2024: corr %.2f, Sharpe adjusted %.2f vs Yahoo %.2f" % (j.corr().iloc[0, 1], lab.sharpe(o), lab.sharpe(l)))
    t = tests[2]; ok = t["sharpe"] >= .5 and t["null"] >= .95 and t["maxdd"] >= -.20
    wk = lambda L: (lambda e: dict(d=[str(d.date()) for d in e.index], v=[round(float(v), 2) for v in e]))((100 * (1 + pd.concat(L)).cumprod()).resample("W-FRI").last().dropna())
    v = dict(status="confirmed" if ok else "not_proven" if t["sharpe"] > 0 else "failed", tests=tests)
    TXT = {"trend": ("Trend", "Buys what has been rising and shorts what has been falling, at four speeds from weeks to a year."), "learned": ("Learned patterns", "A model retrained every year on past prices to forecast each market's next month.")}
    json.dump(dict(verdict=v, equity={**wk(eq), "sections": [{"from": a, "label": l_} for _, l_, _, a, _ in W]}, models=[dict(id=k, name=TXT[k][0], text=TXT[k][1], sharpe=round(tests and lab.sharpe(ms[k][0]), 2), **wk(ms[k])) for k in ms]), open(H + "/../desk/track.json", "w")); print("STATUS", v["status"])
