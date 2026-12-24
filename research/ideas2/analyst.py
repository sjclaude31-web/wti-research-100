"""Analyst candidate signals for swarm 2. Price-only, causal. Each fn(ret, cls) -> DataFrame (dates x markets), roughly unit scale."""
import numpy as np, pandas as pd

def _cls(ret, cls):
    """Class per market; markets missing from cls become their own class."""
    c = cls.reindex(ret.columns).astype(object)
    return c.where(c.notna(), pd.Series(list(ret.columns), index=ret.columns, dtype=object))

def _demean_by_class(x, c):
    out = x.copy()
    for g in pd.unique(c.values):
        cols = [k for k in x.columns if c[k] == g]
        out[cols] = x[cols].sub(x[cols].mean(axis=1), axis=0)
    return out

def _rev(ret, cls, lb, sm):
    if ret.empty or ret.shape[1] == 0: return pd.DataFrame(index=ret.index, columns=ret.columns, dtype=float)
    c = _cls(ret, cls); rl = ret.rolling(lb, min_periods=max(3, lb // 2)).sum()
    rel = _demean_by_class(rl, c); sd = ret.rolling(60, min_periods=20).std() * np.sqrt(lb)
    z = -(rel / sd.replace(0, np.nan))
    return z.clip(-2, 2).rolling(sm, min_periods=1).mean()

def rev5(ret, cls):
    """Short-term reversal: 5-day return relative to class average, z-scored by 60-day vol, clipped, smoothed 5 days."""
    return _rev(ret, cls, 5, 5)

def rev10(ret, cls):
    """Same reversal with a 10-day lookback and 10-day smoothing (slower, to cut turnover)."""
    return _rev(ret, cls, 10, 10)

def season(ret, cls):
    """Same-calendar-month seasonality: t-stat of this month's past returns, using only PAST years, needs >= 7 past years."""
    if ret.empty or ret.shape[1] == 0: return pd.DataFrame(index=ret.index, columns=ret.columns, dtype=float)
    m = ret.resample("ME").sum(min_count=1); sig = pd.DataFrame(np.nan, index=m.index, columns=m.columns)
    for mo in range(1, 13):
        rows = m.index[m.index.month == mo]
        if len(rows) == 0: continue
        past = m.loc[rows].shift(1); n = past.expanding(min_periods=7).count()
        mu = past.expanding(min_periods=7).mean(); sd = past.expanding(min_periods=7).std().replace(0, np.nan)
        sig.loc[rows] = (mu / (sd / np.sqrt(n))).clip(-2, 2).values / 2
    sig.index = sig.index.to_period("M")
    out = sig.reindex(ret.index.to_period("M")); out.index = ret.index; out.columns = ret.columns
    return out

def tom(ret, cls):
    """Turn-of-month calendar: long every market on the last weekday of the month and the first 3 weekdays. Calendar-only, no data look-ahead."""
    if ret.empty or ret.shape[1] == 0: return pd.DataFrame(index=ret.index, columns=ret.columns, dtype=float)
    d = ret.index.values.astype("datetime64[D]"); ms = ret.index.values.astype("datetime64[M]").astype("datetime64[D]")
    wk = np.is_busday(d); first3 = np.busday_count(ms, d + 1) <= 3
    last = np.busday_offset(d, 1, roll="forward").astype("datetime64[M]") != d.astype("datetime64[M]")
    sig = (wk & (first3 | last)).astype(float)
    return pd.DataFrame(np.repeat(sig[:, None], ret.shape[1], axis=1), index=ret.index, columns=ret.columns)

def _pair(ret, a, b, n=120, sm=5):
    out = pd.DataFrame(0.0, index=ret.index, columns=ret.columns)
    if a not in ret.columns or b not in ret.columns: return out
    cum = np.log1p(ret.fillna(0)).cumsum(); s = cum[a] - cum[b]
    z = (s - s.rolling(n, min_periods=n).mean()) / s.rolling(n, min_periods=n).std().replace(0, np.nan)
    ok = (ret[a].notna() & ret[b].notna()).astype(float).rolling(n, min_periods=n).mean() >= .8  # at least 80% of the window has both legs
    z = z.clip(-2, 2).where(ok).rolling(sm, min_periods=1).mean()
    out[a] = -z / 2; out[b] = z / 2
    return out

def pair_cl_ho(ret, cls):
    """WTI vs heating oil: 120-day z-score of log spread, short the rich leg, long the cheap leg, smoothed 5 days."""
    return _pair(ret, "CL=F", "HO=F")

def pair_cl_ho_slow(ret, cls):
    """WTI vs heating oil with a 250-day z-score window and 10-day smoothing (slower, to cut turnover)."""
    return _pair(ret, "CL=F", "HO=F", n=250, sm=10)

def pair_gc_si(ret, cls):
    """Gold vs silver: same rule as pair_cl_ho."""
    return _pair(ret, "GC=F", "SI=F")

# Nothing passed the admission rule on development data (see trials2.jsonl, analyst_* rows).
# season (Sharpe 0.45, but beats only 77% of random timings vs 95% required) is the closest; it is not submitted.
CANDIDATES = {"rev5": rev5, "season": season, "tom": tom, "pair_cl_ho": pair_cl_ho, "pair_gc_si": pair_gc_si, "rev10": rev10, "pair_cl_ho_slow": pair_cl_ho_slow}
SUBMIT = {}
