"""Researcher A: cross-sectional (long/short) curve signals, kind="out". All use data up to close t only."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lab

def _xs(score, P, sector=False):
    """Demeaned cross-sectional rank among live markets, divided by each market's vol (equal-risk legs)."""
    s = score.where(lab.live(P, "out"))
    def rk(x):
        n = x.notna().sum(axis=1)
        r = x.rank(axis=1, pct=True)
        return r.sub(r.mean(axis=1), axis=0).where(n >= (4 if sector else 8))
    if sector:
        w = pd.concat([rk(s[list(P["cls"].index[P["cls"] == c])]) for c in P["cls"].unique()], axis=1)[s.columns]
    else:
        w = rk(s)
    return (w / lab.mvol(P, "out").clip(lower=.05)).fillna(0)

def _carry(P, n): return P["carry"].rolling(n, min_periods=n // 2).mean()
def _bm(P, n):
    d = P["ret"] - P["ret2"]                       # NaN unless both legs observed
    return d.rolling(n, min_periods=int(.8 * n)).mean() * 252
def _avg(ws): return sum(ws) / len(ws)

def carry(P): return _xs(_carry(P, 21), P)
def carry_12m(P): return _xs(_carry(P, 252), P)     # seasonally adjusted (Koijen et al. carry1-12)
def carry_12m_sector(P): return _xs(_carry(P, 252), P, True)
def basis_mom(P): return _xs(_bm(P, 252), P)        # Boons & Prado 2019
def basis_mom_avg(P): return _avg([_xs(_bm(P, n), P) for n in (126, 189, 252)])
def basis_mom_sector(P): return _xs(_bm(P, 252), P, True)
def slope_change(P):
    c = _carry(P, 21)
    return _avg([_xs(c - c.shift(n), P) for n in (63, 126, 252)])
def skew(P): return _xs(-P["ret"].rolling(252, min_periods=200).skew(), P)
def carry_bm(P): return _avg([carry_12m(P), basis_mom(P)])

# Slow-trading versions: 21-day overlapping ("monthly rebalanced") book; liq = drop markets whose one-way cost
# exceeds 1% of annual vol at the time (same threshold data.py uses for the universe).
def _liq(w, P):
    ok = (P["cost"].rolling(63, min_periods=20).median() / lab.mvol(P, "out")) <= .01
    s = w.where(ok & (w != 0))
    return s.sub(s.mean(axis=1), axis=0).where(s.notna().sum(axis=1) >= 8, axis=0).fillna(0)
def _slow(w): return w.rolling(21, min_periods=1).mean()

def carry_12m_slow(P): return _slow(carry_12m(P))
def basis_mom_slow(P): return _slow(basis_mom_avg(P))
def carry_bm_slow(P): return _slow(carry_bm(P))
def carry_12m_liq(P): return _slow(_liq(carry_12m(P), P))
def basis_mom_liq(P): return _slow(_liq(basis_mom_avg(P), P))
def carry_bm_liq(P): return _slow(_liq(carry_bm(P), P))

SIGNALS = {}
