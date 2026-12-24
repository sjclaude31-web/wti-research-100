"""Statistical-model research on petroleum futures. signal() = no-fit rules + drawdown overlay.
Also holds the walk-forward pooled ridge and other overlays that were tested and rejected.
Causal: rebalance on the first trading day of each month using data up to that close; the training target
is the return between consecutive rebalance dates, so it is fully realised when the model is refit."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import harness as h

INST = ["CL", "HO", "RB", "GO"]
FEATS = ["carry", "dcarry", "mom", "vol", "spmom"]
LAM = 400.0        # fixed a priori: prior coefficient sd ~0.05 on vol-normalised monthly returns
MIN_TRAIN = 60     # months

def features(panel, inst):
    ret, car = panel["ret"], panel["carry"]
    spr = ret["SP"].fillna(0)
    spm = spr.rolling(63).sum() / (h.ewvol(spr) * np.sqrt(63 / 252))
    out, vols = {}, {}
    for i in inst:
        r = ret[i]
        v = h.ewvol(r).clip(lower=0.10)
        r0 = r.fillna(0).where(r.first_valid_index() <= r.index) if r.first_valid_index() is not None else r
        mom = sum(r0.rolling(n, min_periods=n).sum() / (v * np.sqrt(n / 252)) for n in (21, 63, 252)) / 3
        c = car[i].ffill(limit=10).rolling(21, min_periods=10).mean()
        X = pd.DataFrame({
            "carry": (c / v).clip(-4, 4),
            "dcarry": ((c - c.shift(252)) / v).clip(-4, 4),   # year-on-year: strips product seasonality
            "mom": mom.clip(-3, 3),
            "vol": np.log(v / v.rolling(756, min_periods=252).median()).clip(-1.5, 1.5),
            "spmom": spm.clip(-3, 3)})
        out[i], vols[i] = X, v
    return out, pd.DataFrame(vols)

def ridge_forecast(panel, inst=INST, feats=FEATS, lam=LAM):
    X, V = features(panel, inst)
    idx = panel.index
    m = idx.to_period("M")
    reb = np.flatnonzero(np.r_[False, m[1:] != m[:-1]])     # first trading day of each month
    A = np.stack([X[i][feats].values[reb] for i in inst], axis=1)      # month x inst x feat
    cum = panel["ret"][inst].fillna(0).cumsum().values[reb]
    sd = V.values[reb] * np.sqrt(21 / 252)
    y = np.full((len(reb), len(inst)), np.nan)
    y[:-1] = np.clip((cum[1:] - cum[:-1]) / sd[:-1], -4, 4)
    F = np.full((len(reb), len(inst)), np.nan)
    for k in range(len(reb)):
        xa, ya = A[:k].reshape(-1, len(feats)), y[:k].ravel()          # targets of months < k only
        ok = np.isfinite(xa).all(1) & np.isfinite(ya)
        if np.isfinite(y[:k]).any(1)[np.isfinite(A[:k]).all(2).any(1)].sum() < MIN_TRAIN:
            continue
        xa, ya = xa[ok], ya[ok]
        s = np.sqrt((xa ** 2).mean(0)); s[s == 0] = 1          # scale only, no intercept (no drift prior)
        z = xa / s
        b = np.linalg.solve(z.T @ z + lam * np.eye(len(feats)), z.T @ ya)
        F[k] = (A[k] / s) @ b
    out = pd.DataFrame(np.nan, index=idx, columns=inst)
    out.iloc[reb] = F
    mark = pd.Series(np.nan, idx); mark.iloc[reb] = np.arange(len(reb))
    grp = mark.ffill()
    return out.groupby(grp).ffill(), V

def base_weights(panel, **kw):
    F, V = ridge_forecast(panel, **kw)
    W = (F / V[F.columns]).fillna(0)
    return h.vol_target(W, panel["ret"], 0.10)

def rules_weights(panel, inst=INST):
    """No-fit comparator: equal weight of carry sign and momentum, inverse vol."""
    X, V = features(panel, inst)
    F = pd.DataFrame({i: (np.sign(X[i]["carry"]) + np.sign(X[i]["mom"])) / 2 for i in inst})
    return h.vol_target((F / V).fillna(0), panel["ret"], 0.10)

def vol_regime(W, panel):
    v = h.ewvol(panel["ret"][list(W.columns)].mean(axis=1), 20)
    s = (v.expanding(504).median() / v).clip(upper=1).fillna(1)
    return W.mul(s.rolling(5, min_periods=1).mean(), axis=0)

def hmm_filter(panel, inst=INST):
    """2-state zero-mean Gaussian switching-variance filter; parameters refit yearly on past data only."""
    r = panel["ret"][inst].mean(axis=1).fillna(0).values
    idx = panel.index; yr = idx.year.values
    P = np.full(len(r), np.nan)
    def filt(x, s, stay):
        T = np.array([[stay[0], 1 - stay[0]], [1 - stay[1], stay[1]]])
        lik = np.exp(-0.5 * (x[:, None] / s) ** 2) / s + 1e-300
        a = np.empty((len(x), 2)); c = np.empty(len(x)); p = np.array([.5, .5])
        for t in range(len(x)):
            q = (p @ T) * lik[t]; c[t] = q.sum(); p = q / c[t]; a[t] = p
        return a, c, T, lik
    for Y in np.unique(yr):
        n = np.searchsorted(yr, Y)
        if n < 1260: continue
        x = r[:n]; s = np.array([.7, 1.8]) * x.std(); stay = np.array([.98, .95])
        for _ in range(25):                      # Baum-Welch on history strictly before year Y
            a, c, T, lik = filt(x, s, stay)
            bk = np.ones((n, 2))
            for t in range(n - 2, -1, -1):
                bk[t] = T @ (lik[t + 1] * bk[t + 1]) / c[t + 1]
            g = a * bk; g /= g.sum(1, keepdims=True)
            xi = (a[:-1, :, None] * T[None] * (lik[1:] * bk[1:])[:, None, :] / c[1:, None, None]).sum(0)
            stay = np.diag(xi) / xi.sum(1)
            s = np.sqrt((g * x[:, None] ** 2).sum(0) / g.sum(0))
        end = np.searchsorted(yr, Y + 1)
        a = filt(r[:end], s, stay)[0]
        P[n:end] = a[n:, int(np.argmax(s))]      # filtered (not smoothed) probability
    return pd.Series(P, idx)

def hmm_overlay(W, panel):
    return W.mul(1 - 0.5 * hmm_filter(panel, list(W.columns)).fillna(0), axis=0)

def dd_overlay(W, panel, start=0.05, width=0.10, floor=0.25):
    """Cut size as the un-overlaid shadow book draws down (known at close t, so no lock-out)."""
    r = h.pnl(W, panel)[0]
    eq = (1 + r).cumprod(); dd = 1 - eq / eq.cummax()
    s = (1 - (dd - start).clip(lower=0) / width).clip(lower=floor)
    s = ((s * 4).round() / 4)                    # coarse steps to limit turnover
    return W.mul(s, axis=0)

def signal(panel):
    """Final: no-fit carry-sign + momentum-sign on CL/HO/RB/GO, inverse-vol, 10% vol target, drawdown overlay.
    (The walk-forward ridge above did not beat this and is kept only for reference.)"""
    return dd_overlay(rules_weights(panel), panel)
