"""Pooled walk-forward models on price-only features (numpy/pandas only).
All settings were fixed before any backtest: yearly refit on an expanding window, label = vol-scaled return over
t+2..t+1+h (matches the lab's trade lag), only labels finished before 1 January are used, first signal after 5 years,
each asset class gets equal total weight in the fit, average level of the forecast is removed (timing only)."""
import numpy as np, pandas as pd

NAMES = ["r5", "r21", "r63", "r126", "r252", "volratio", "disthigh", "skew", "cls63", "cls252", "msin", "mcos"]

def _features(ret, cls):
    r = ret.astype(float); c = cls.reindex(r.columns).fillna("other")
    v = (r.ewm(span=40, min_periods=40).std() * 252**.5).clip(lower=.005); vd = v / 252**.5
    lp = np.log1p(r.fillna(0).clip(lower=-.9)).cumsum()
    seen = r.notna().cumsum()
    F = {}
    for h in (5, 21, 63, 126, 252):
        F["r%d" % h] = ((lp - lp.shift(h)) / (vd * h**.5)).where(seen > h).clip(-3, 3)
    F["volratio"] = np.log(r.rolling(20, min_periods=15).std().clip(lower=1e-4) / r.rolling(250, min_periods=150).std().clip(lower=1e-4)).clip(-1.5, 1.5)
    F["disthigh"] = ((lp - lp.rolling(252, min_periods=200).max()) / v).where(seen > 252).clip(-5, 0)
    F["skew"] = r.rolling(60, min_periods=45).skew().clip(-3, 3)
    for h, k in ((63, "cls63"), (252, "cls252")):
        x = F["r%d" % h]
        F[k] = pd.DataFrame({m: x[c.index[c == c[m]]].mean(axis=1) for m in r.columns}, index=r.index)
    m = 2 * np.pi * (r.index.month.values - 1) / 12
    for k, s in (("msin", np.sin(m)), ("mcos", np.cos(m))):
        F[k] = pd.DataFrame(np.repeat(s[:, None], r.shape[1], 1), index=r.index, columns=r.columns)
    X = np.stack([F[k].values for k in NAMES], axis=2)
    ok = np.isfinite(X).all(axis=2) & r.notna().values & v.notna().values
    return X, ok, vd, c

def _label(ret, vd, h):
    lp = np.log1p(ret.fillna(0).clip(lower=-.9)).cumsum()
    y = ((lp.shift(-(h + 1)) - lp.shift(-1)) / (vd * h**.5)).clip(-3, 3)
    n = ret.notna().astype(float).rolling(h, min_periods=1).sum().shift(-(h + 1))
    return y.where(n >= .7 * h).values

def _ridge(X, y, w, penalty=.1):
    """Weights sum to 1. Features standardised; penalty is in units of one feature's variance."""
    mu = w @ X; sd = np.sqrt(w @ (X - mu)**2); sd[sd < 1e-8] = 1.; Z = (X - mu) / sd
    b = np.linalg.solve((Z * w[:, None]).T @ Z + penalty * np.eye(X.shape[1]), (Z * w[:, None]).T @ (y - w @ y))
    return lambda A: ((A - mu) / sd) @ b

def _boost(X, y, w, trees=60, lr=.05, nbin=16, minleaf=.02, lam=.02):
    """Least-squares gradient boosting with depth-2 trees on quantile bins. No random sampling."""
    n, p = X.shape
    edges = [np.unique(np.quantile(X[:, j], np.arange(1, nbin) / nbin)) for j in range(p)]
    binned = lambda A: np.stack([np.searchsorted(edges[j], A[:, j]) for j in range(p)], axis=1)
    B = binned(X); flat = (B + nbin * np.arange(p)).ravel(); res = y - w @ y; model = []
    def split(node, nodes):
        k = flat + nbin * p * np.repeat(node, p); size = nodes * p * nbin
        G = np.bincount(k, np.repeat(w * res, p), size).reshape(nodes, p, nbin).cumsum(2)
        H = np.bincount(k, np.repeat(w, p), size).reshape(nodes, p, nbin).cumsum(2)
        Gt, Ht = G[:, :, -1:], H[:, :, -1:]
        gain = G**2 / (H + lam) + (Gt - G)**2 / (Ht - H + lam)
        gain[(H < minleaf) | (Ht - H < minleaf)] = -1.
        best = gain.reshape(nodes, -1).argmax(1)
        return best // nbin, best % nbin
    for _ in range(trees):
        node = np.zeros(n, dtype=np.int64); splits = []
        for depth in range(2):
            feat, cut = split(node, 2**depth); splits.append((feat, cut))
            node = 2 * node + (B[np.arange(n), feat[node]] > cut[node])
        H = np.bincount(node, w, 4); leaf = lr * np.bincount(node, w * res, 4) / (H + lam)
        res = res - leaf[node]; model.append((splits, leaf))
    def predict(A):
        Q = binned(A); out = np.zeros(len(A)); i = np.arange(len(A))
        for splits, leaf in model:
            node = np.zeros(len(A), dtype=np.int64)
            for feat, cut in splits:
                node = 2 * node + (Q[i, feat[node]] > cut[node])
            out += leaf[node]
        return out
    return predict

def walk_forward(ret, cls, fit, h=20, stride=5, smooth=5, warm_years=5):
    X, ok, vd, c = _features(ret, cls); y = _label(ret, vd, h)
    cid = pd.factorize(c)[0]; years = ret.index.year.values; T, M = ok.shape
    out = np.full((T, M), np.nan)
    have = ret.notna().values.any(axis=1)
    start = years[have.argmax()] + warm_years if have.any() else 9999
    for yr in range(start, years[-1] + 1):
        first = int(np.searchsorted(years, yr))            # first row of the prediction year
        pred = np.where(years == yr)[0]
        if len(pred) == 0:
            continue
        last = first - h - 2                               # label of row s ends at row s+1+h < first
        if last < 500:
            continue
        rows = np.arange(0, last + 1, stride)
        use = ok[rows] & np.isfinite(y[rows])
        ti, mi = np.nonzero(use)
        if len(ti) < 2000:
            continue
        Xt = X[rows][use]; yt = y[rows][use]
        k = cid[mi]; w = 1. / np.bincount(k)[k]; w /= w.sum()
        f = fit(Xt, yt, w)
        pt = f(Xt); mean = w @ pt; scale = np.sqrt(w @ (pt - mean)**2)
        if not scale > 1e-9:
            continue
        o = ok[pred]; block = np.full(o.shape, np.nan)
        if o.any():
            block[o] = (f(X[pred][o]) - mean) / scale
        out[pred] = block
    s = pd.DataFrame(out, ret.index, ret.columns).clip(-2, 2)
    return s.ewm(span=smooth).mean().where(s.notna().rolling(5, min_periods=1).sum() > 0).fillna(0.)

def ridge20(ret, cls): return walk_forward(ret, cls, _ridge, h=20, stride=5)
def ridge5(ret, cls): return walk_forward(ret, cls, _ridge, h=5, stride=5)
def boost20(ret, cls): return walk_forward(ret, cls, _boost, h=20, stride=10)
def boost5(ret, cls): return walk_forward(ret, cls, _boost, h=5, stride=10)

SUBMIT = {"ml_ridge20": ridge20}
