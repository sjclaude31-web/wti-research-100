"""Shared harness for swarm 2. Usage (from research/):
    import lab; P = lab.dev(); f = my_signal(P["ret"], P["cls"]); lab.report("name", f, note="...")
P: dict(ret=daily simple returns of the held future (NaN = no data), cls=Series market->class, cost=Series one-way cost as fraction of price).
A signal is a DataFrame (dates x markets), roughly unit scale, + long / - short, using data up to and including that row's close.
The book: inverse-vol, equal risk per class then market, 10% vol target, 20% buffer, trades the NEXT close, costs and 4-12 rolls a year charged."""
import os, json, numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
H = os.path.dirname(os.path.abspath(__file__))
def dev(): return pd.read_pickle(H + "/lab_dev.pkl")
def vol(ret): return (ret.ewm(span=40, min_periods=40).std() * 252**.5).clip(lower=.005)
def book(f, P, target=.10, buffer=.2, gross_cap=8.):
    ret, cls = P["ret"], P["cls"]; live = ret.notna().rolling(5, min_periods=1).sum().gt(0) & (ret.notna().cumsum() > 260)
    stale = ret.eq(0).where(ret.notna()).rolling(90, min_periods=40).mean() > .30
    live = live & ~stale; n = pd.DataFrame({k: live[cls.index[cls == cls[k]]].sum(axis=1) for k in ret}); nc = pd.DataFrame({c: live[cls.index[cls == c]].any(axis=1) for c in cls.unique()}).sum(axis=1)
    w = (f.reindex_like(ret).clip(-2, 2) / vol(ret) / n).where(live).div(nc.replace(0, np.nan), axis=0).fillna(0)
    R = ret.fillna(0).values; W = w.values; lam = .5 ** (np.arange(125)[::-1] / 40); lam /= lam.sum(); sc = np.zeros(len(W))
    for t in range(125, len(W)):
        x = R[t-124:t+1] @ W[t]; v = (lam @ (x*x) * 252) ** .5; sc[t] = target / v if v > 1e-6 else 0
    W = W * pd.Series(sc).ewm(span=10).mean().values[:, None]; g = np.abs(W).sum(1); W = W * np.minimum(1, gross_cap / np.maximum(g, 1e-9))[:, None]
    H_, cur = np.zeros_like(W), np.zeros(W.shape[1]); band = buffer * pd.DataFrame(np.abs(W)).ewm(span=60).mean().values
    for t in range(len(W)):
        d = W[t] - cur; cur = np.where(W[t] == 0, 0, np.where(np.abs(d) > band[t], W[t] - np.sign(d) * band[t], cur)); H_[t] = cur
    return pd.DataFrame(H_, w.index, w.columns)
def pnl(w, P, mult=1., lag=2):
    """Weights decided at close t, traded at close t+1, earn from t+2."""
    h = w.shift(lag).fillna(0); era = np.select([w.index < "2000", w.index < "2006"], [3., 1.5], 1.) * mult
    c = (h.diff().abs().fillna(0) + h.abs() * 2 * P["rolls"] / 252).mul(P["cost"], axis=1).mul(era, axis=0)
    return (h * P["ret"].fillna(0) - c)
def sharpe(x): return float(x.mean() / x.std() * 252**.5) if x.std() > 0 else 0.
def maxdd(x): e = (1 + x).cumprod(); return float((e / e.cummax() - 1).min())
def null(w, P, n=300, seed=0):
    """Share of random time-shifts of the same positions that do worse (gross)."""
    rng = np.random.default_rng(seed); h = w.shift(2).fillna(0).values.astype(np.float32); r = P["ret"].fillna(0).values.astype(np.float32); s = lambda a: a.mean() / a.std()
    b = s((h * r).sum(1)); return float(np.mean([s((np.roll(h, int(rng.integers(120, len(h) - 120)), 0) * r).sum(1)) < b for _ in range(n)]))
def report(name, f, note="", P=None, log=True):
    P = P or dev(); w = book(f, P); x = pnl(w, P).sum(axis=1); a = x.ne(0).idxmax(); x = x[a:]
    o = dict(name=name, sharpe=sharpe(x), early=sharpe(x[:"2004"]), late=sharpe(x["2005":]), cost2x=sharpe(pnl(w, P, 2).sum(axis=1)[a:]), day_late=sharpe(pnl(w, P, 1, 3).sum(axis=1)[a:]),
             ret=float(x.mean() * 252), maxdd=maxdd(x), null=null(w[a:], {**P, "ret": P["ret"][a:]}), turnover=float(w.diff().abs().sum(axis=1).mean() * 252), months_up=float(((1 + x).resample("ME").prod() > 1).mean()), note=note)
    o = {k: round(v, 3) if isinstance(v, float) else v for k, v in o.items()}
    if log: open(H + "/trials2.jsonl", "a").write(json.dumps(o) + "\n")
    print(json.dumps(o)); return x
def causal(fn, P=None, cut="2010-06-30"):
    """0.0 = the signal does not change when the future is deleted."""
    P = P or dev(); a = fn(P["ret"], P["cls"]).loc[:cut].tail(250); b = fn(P["ret"][:cut], P["cls"]).tail(250); return float((a - b).abs().max().max())
