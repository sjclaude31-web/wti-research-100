"""Analyst candidate: expanding-window RB-CL crack seasonal (long RB / short CL when the average
same-calendar-month crack return over ALL PAST years is positive). Vol target 10%, cap 3x gross.
Economic basis: refiners' gasoline yield and build ahead of US driving season (see analyst_hypotheses.md H1/H5).
Uses only data up to t-1 in the signal; harness applies a further 2-day lag. Works on any panel length."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np, pandas as pd
import harness as h

MIN_OBS = 252   # same-calendar-month trading days required before the estimate is used (~12 yrs)

def signal(panel):
    idx = panel.index; ret = panel["ret"]
    crack = (ret["RB"] - ret["CL"]).fillna(0)
    m = pd.Series(idx.month, idx)
    g = crack.groupby(m)
    cs = g.cumsum() - crack            # strictly-past same-month sum
    n = g.cumcount()                   # strictly-past same-month count
    mean = cs / n.replace(0, np.nan)
    f = ((mean > 0) & (n >= MIN_OBS)).astype(float)
    W = pd.DataFrame(0.0, idx, ["RB", "CL"])
    W["RB"] = f; W["CL"] = -f
    return h.vol_target(W, panel["ret"], 0.10)
