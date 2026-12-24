"""Swarm 4 family D: CFTC positioning ranked across commodities (long/short). Specs fixed before any return was seen."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../s3")
import lab

def xs(score, P):
    """Demeaned cross-sectional rank (in [-.5,.5]) over live markets, inverse-vol weighted. Needs >=8 names."""
    s = score.where(lab.live(P, "out") & score.notna())
    k = s.rank(axis=1, pct=True)
    w = k.sub(k.mean(axis=1), axis=0).where(s.count(axis=1) >= 8, axis=0)
    return (w / lab.mvol(P, "out")).replace([np.inf, -np.inf], np.nan).fillna(0)

def avg_mean(x, days):
    return sum(x.rolling(n, min_periods=n // 2).mean() for n in days) / len(days)

def hedging_pressure(P):
    """Basu-Miffre: long where commercials are most net short (26/52/104-week mean)."""
    return xs(avg_mean(P["hp"], (130, 260, 520)), P)

def fade_nc_change(P):
    """Kang-Rouwenhorst-Tang: short recent non-commercial buying (1-4 week change)."""
    return xs(-sum(P["nc"].diff(n) for n in (5, 10, 15, 20)) / 4, P)

def crowding(P):
    """Short markets where non-commercials are long relative to own 1y/3y history."""
    x = P["nc"]
    z = sum((x - x.rolling(n, min_periods=n // 2).mean()) / x.rolling(n, min_periods=n // 2).std() for n in (260, 780)) / 2
    return xs(-z.replace([np.inf, -np.inf], np.nan), P)

def position_momentum(P):
    """Long where non-commercial net/OI rose over 13/26/52 weeks."""
    return xs(sum(P["nc"].diff(n) for n in (65, 130, 260)) / 3, P)

def hp_own_history(P):
    """Hedging pressure relative to own 3y mean (removes permanent cross-market level differences)."""
    x = P["hp"]
    return xs(avg_mean(x, (20, 65)) - x.rolling(780, min_periods=260).mean(), P)

ALL = dict(d_hp=hedging_pressure, d_fade=fade_nc_change, d_crowd=crowding, d_posmom=position_momentum, d_hp_own=hp_own_history)
SIGNALS = {}
