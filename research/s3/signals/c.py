"""Researcher C: WTI (CRUDE_W) timing from the oil curve. f(P) -> raw weights, data up to close t only.
curve_composite = equal-weight average of (1) sign of CRUDE_W carry, 5/21/63d means, (2) sign of 21/63/126d change
in that carry, (3) Brent front-minus-next momentum, vol-normalised, 21/63/126/252d."""
import numpy as np, pandas as pd

def _avg(l): return sum(l) / len(l)

def curve_composite(P):
    c = P["carry"]["CRUDE_W"].ffill(limit=5)
    level = _avg([np.sign(c.rolling(w, min_periods=1).mean()).fillna(0) for w in (5, 21, 63)])
    s = c.rolling(5, min_periods=1).mean()
    change = _avg([np.sign(s - s.shift(w)).fillna(0) for w in (21, 63, 126)])
    r = (P["ret"]["BRENT_W"] - P["ret2"]["BRENT_W"]).fillna(0)
    v = r.ewm(span=60, min_periods=60).std()
    basis = _avg([(r.rolling(w).sum() / (v * w ** .5)).clip(-2, 2) / 2 for w in (21, 63, 126, 252)])
    out = pd.DataFrame(np.nan, index=P["ret"].index, columns=P["ret"].columns)
    out["CRUDE_W"] = _avg([level.clip(-1, 1), change.clip(-1, 1), basis.clip(-1, 1)]).clip(-1, 1)
    return out

SIGNALS = {"wti_curve_composite": (curve_composite, "out")}
