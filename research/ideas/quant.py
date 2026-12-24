"""Carry + time-series momentum on petroleum futures. All parameters are textbook values fixed ex ante."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from harness import vol_target, ewvol
PET = ["CL", "CLD", "HO", "RB", "GO"]; ALLI = PET + ["NG"]
IW = pd.Series({"CL": .5, "CLD": .5, "HO": 1., "RB": 1., "GO": 1., "NG": 1.})  # CL/CLD are one market
SPEEDS = [(8, 32, 5.3), (16, 64, 3.75), (32, 128, 2.65), (64, 256, 1.87)]     # Carver EWMAC scalars

def _vol(p, c):
    v = ewvol(p["ret"][c]).ffill()
    return v.clip(lower=v.expanding(252).quantile(.05), axis=0).fillna(v)   # floor: no leverage into dead vol
def _live(p, c): return p["price"][c].ffill(limit=5).notna()
def f_ewmac(p, c):
    lp = np.log1p(p["ret"][c].fillna(0).clip(lower=-.9)).cumsum(); dv = _vol(p, c) / np.sqrt(252)
    return sum(((lp.ewm(span=a).mean() - lp.ewm(span=b).mean()) / dv * k / 10).clip(-2, 2) for a, b, k in SPEEDS) / len(SPEEDS)
def f_breakout(p, c):
    lp = np.log1p(p["ret"][c].fillna(0).clip(lower=-.9)).cumsum(); o = 0
    for n in (20, 40, 80, 160, 320):
        hi, lo = lp.rolling(n).max(), lp.rolling(n).min()
        o = o + (4 * (lp - (hi + lo) / 2) / (hi - lo)).ewm(span=n // 4).mean() / 5
    return o
def carry_sm(p, c):
    """Seasonal products: 1y mean only. Crude (non-seasonal): average of 1m, 3m, 1y means."""
    x = p["carry"][c].ffill(limit=5).clip(-1, 1); y = x.rolling(252, min_periods=200).mean()
    for k in c:
        if k in ("CL", "CLD"):
            y[k] = (x[k].rolling(21, min_periods=15).mean() + x[k].rolling(63, min_periods=45).mean() + y[k]) / 3
    return y
def f_carry(p, c): return (3 * carry_sm(p, c) / _vol(p, c)).clip(-2, 2)     # carry Sharpe x30, /10
def f_xs(p, c):
    """Cross-sectional carry: rank-demeaned smoothed risk-adjusted carry, crude counted once."""
    z = carry_sm(p, c) / _vol(p, c); z = z.where(_live(p, c))
    r = z.rank(axis=1); return r.sub(r.mean(axis=1), axis=0).div(r.std(axis=1), axis=0)
def book(f, p):
    c = list(f.columns); inv = 1 / _vol(p, c)
    w = f.where(_live(p, c)) * inv * IW[c]
    return vol_target(w.fillna(0), p["ret"], target=.10)
def dd_control(W, p, floor=.3, lim=.20):
    """Cut risk linearly to `floor` as the strategy's own (undelevered, lagged) 2y drawdown reaches `lim`."""
    r = (W.shift(2) * p["ret"][W.columns].fillna(0)).sum(axis=1); eq = (1 + r).cumprod()
    dd = 1 - eq / eq.rolling(504, min_periods=1).max()
    return W.mul((1 - (1 - floor) * dd / lim).clip(floor, 1), axis=0)
def components(p):
    t = lambda c: (f_ewmac(p, c) + f_breakout(p, c)) / 2
    return {"ts_carry_pet": book(f_carry(p, PET), p), "ts_carry_all": book(f_carry(p, ALLI), p),
            "xs_carry_all": book(f_xs(p, ALLI), p),
            "ewmac_pet": book(f_ewmac(p, PET), p), "breakout_pet": book(f_breakout(p, PET), p),
            "trend_all": book(t(ALLI), p),
            "combo_pet": book(.5 * t(PET) + .5 * f_carry(p, PET), p),
            "combo_all": book(.5 * t(ALLI) + .5 * f_carry(p, ALLI), p)}
def signal(p):
    return components(p)["combo_all"]
