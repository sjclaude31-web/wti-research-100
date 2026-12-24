"""Relative-value candidate: cross-sectional carry across CL, HO, RB, GO (theory of storage).
Result on dev data: NO EDGE (Sharpe ~0 net). Kept for the record, not for trading."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pandas as pd
import harness as h

def signal(panel):
    C = ["CL", "HO", "RB", "GO"]
    c = panel["carry"][C].ffill(limit=5).rolling(252, min_periods=126).mean()  # 1y mean removes seasonality
    rk = c.rank(axis=1)
    s = rk.sub(rk.mean(axis=1), axis=0).fillna(0)               # long high carry, short low
    u = (s / panel["ret"][C].apply(lambda x: h.ewvol(x, 60))).fillna(0)
    u = u.sub(u.mean(axis=1), axis=0).where(c.notna(), 0)        # net notional zero
    return h.vol_target(u, panel["ret"], 0.10, 60, 3.0)
