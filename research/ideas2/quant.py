"""Price-only signals: trend and cross-sectional families. Pure functions fn(ret, cls) -> DataFrame, causal, textbook parameters."""
import numpy as np, pandas as pd

def _lr(ret):
    """Log returns; holidays count as 0, dates before a market's first quote stay NaN."""
    r = np.log1p(ret.clip(lower=-.5, upper=1.)); return r.fillna(0).where(ret.notna().cummax())
def _vol(r): return r.ewm(span=60, min_periods=60).std().clip(lower=2e-4)
def _z(r, n, skip=0):
    """n-day return ending `skip` days ago, in units of its own expected size (about -2..2)."""
    return (r.rolling(n).sum() / (_vol(r) * n ** .5)).shift(skip).clip(-2, 2)
def _avg(xs):
    """Average of the speeds available so far; NaN when none is."""
    n = sum(x.notna().astype(float) for x in xs); return sum(x.fillna(0) for x in xs) / n.where(n > 0)
def _xs(f, cls, k=3):
    """Compare each market with its class average; needs at least k live markets in the class."""
    g = f.T.groupby(cls.reindex(f.columns)); m = g.transform("mean").T; n = g.transform("count").T
    return (f - m).where(n >= k)

def tsmom(ret, cls):
    r = _lr(ret); return _avg([np.sign(r.rolling(n).sum()) for n in (21, 63, 126, 252)])
def ewmac(ret, cls):
    """Trend: average of four fast-minus-slow EWMA crossovers (8/32, 16/64, 32/128, 64/256 days), in vol units."""
    r = _lr(ret); p = r.fillna(0).cumsum().where(r.notna()); v = _vol(r); out = []
    for f in (8, 16, 32, 64):
        x = (p.ewm(span=f, min_periods=4 * f).mean() - p.ewm(span=4 * f, min_periods=4 * f).mean()) / v
        out.append((x / f ** .5 / .85).clip(-2, 2))   # x/sqrt(f) has std ~0.85 for a random walk
    return _avg(out)
def breakout(ret, cls):
    r = _lr(ret); p = r.fillna(0).cumsum().where(r.notna()); out = []
    for n in (20, 40, 80, 160, 320):
        hi, lo = p.rolling(n).max(), p.rolling(n).min(); out.append(4 * (p - (hi + lo) / 2) / (hi - lo).where(hi > lo))
    return _avg(out) / 1.2
def trend(ret, cls): return _avg([tsmom(ret, cls), ewmac(ret, cls), breakout(ret, cls)])
def xsmom(ret, cls):
    r = _lr(ret); return _xs(_avg([_z(r, n) for n in (63, 126, 252)]), cls)
def value(ret, cls):
    r = _lr(ret); return -_xs(_avg([_z(r, 252 * y - 252, 252) for y in (3, 4, 5)]), cls)
def tsvalue(ret, cls):
    r = _lr(ret); return -_avg([_z(r, 252 * y) for y in (3, 4, 5)])
def skew(ret, cls):
    return -_xs(_lr(ret).rolling(252).skew().clip(-2, 2), cls)
def accel(ret, cls):
    e = ewmac(ret, cls); return ((e - e.shift(21)) * 1.5).clip(-2, 2)
def trend_volregime(ret, cls):
    """Trend, cut from 1.5x to 0.5x as a market's own vol climbs its 5-year range."""
    v = _vol(_lr(ret)); return trend(ret, cls) * (1.5 - v.rolling(1260, min_periods=252).rank(pct=True)).fillna(1)
def ewmac_volregime(ret, cls):
    """EWMA-crossover trend, cut from 1.5x to 0.5x as own vol climbs its 5-year range."""
    v = _vol(_lr(ret)); return ewmac(ret, cls) * (1.5 - v.rolling(1260, min_periods=252).rank(pct=True)).fillna(1)
def xstrend(ret, cls):
    """EWMA-crossover trend strength minus the class average (relative momentum)."""
    return _xs(ewmac(ret, cls), cls)
def xstrend_skew(ret, cls):
    """Relative trend plus relative skewness, equal scale."""
    return _avg([xstrend(ret, cls) / .5, skew(ret, cls) / .4])
def ewmac_div(ret, cls):
    """Correlation-aware trend: (half identity + half 1-year correlation)^-1 times the trend signal, refreshed every 21 days."""
    f = ewmac(ret, cls); r = _lr(ret).rolling(3).sum(); M = np.full(f.shape, np.nan); F = f.fillna(0).values; C = np.eye(f.shape[1])
    for t in range(len(f)):
        if t % 21 == 0 and t >= 252:
            C = r.iloc[t-251:t+1].corr(min_periods=126).fillna(0).values.copy(); np.fill_diagonal(C, 1)
            C = np.linalg.inv(.5 * np.eye(len(C)) + .5 * C)
        M[t] = C @ F[t]
    return pd.DataFrame(M, f.index, f.columns).where(f.notna())
# One submission only: the other trend variants are ~0.9+ correlated copies, and relative trend/skew would dilute it.
SUBMIT = {"quant_ewmac": ewmac}
