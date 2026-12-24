"""The frozen model: equal average of the two signals that passed the entry rules in research/SWARM2_PREREG.md.
Do not tune this file. A changed model needs a new, unseen test period."""
import numpy as np, pandas as pd
import model_trend, model_learned
from feed import Y, EXCLUDE
LIVE_START = "2000-01-01"
MARKETS = [k for k in Y if k not in EXCLUDE]
MODELS = {"trend": model_trend.ewmac, "learned": model_learned.ridge20}
SCALE = {"trend": .73, "learned": .80}                      # development-period spread of each signal
def combine(fs): return sum(f.fillna(0) / SCALE[k] for k, f in fs.items()) / len(fs)
_c = dict(zip("CL=F BZ=F HO=F RB=F NG=F GC=F SI=F HG=F PL=F PA=F ZC=F ZW=F ZS=F ZM=F ZL=F KE=F LE=F HE=F GF=F KC=F SB=F CT=F ES=F NQ=F YM=F RTY=F NKD=F ZT=F ZF=F ZN=F ZB=F 6E=F 6J=F 6B=F 6A=F 6C=F 6S=F 6N=F 6M=F".split(),
 [(3.2,7.9),(2.5,12.3),(2.3,11.8),(2.1,11.7),(8.7,10.6),(1.5,6),(2.7,4.9),(2.7,4.6),(3.4,4),(4,4),(3.4,3.7),(4.8,4.4),(3.5,5),(2.4,8.1),(3.5,8.1),(3,5.1),(2.6,4.4),(2.9,5.1),(3.2,8),(6.2,5),(3.6,4),(6,4),
  (1.3,4),(1.2,4),(1.4,3.9),(1.6,4),(2.2,10.8),(1.2,4),(1.4,4),(1.7,4),(2.2,4),(1.5,4),(2.6,3.9),(1.7,4),(1.9,4),(1.7,3.9),(2,3.9),(1.5,4),(2.1,4)]))
COST = pd.Series({k: v[0] / 1e4 for k, v in _c.items()}); ROLLS = pd.Series({k: float(v[1]) for k, v in _c.items()})
def why(model, ret, f):
    """Plain words for the app."""
    r = ret.fillna(0); m = lambda n: (1 + r.iloc[-n:]).prod() - 1; s = float(np.nan_to_num(f.iloc[-1])); way = "up" if s > 0 else "down"
    if abs(s) < .1: return "No clear trend." if model == "trend" else "The learned pattern is neutral."
    if model == "trend" and s * m(63) < 0: return f"The longer trend still points {way} ({m(252):+.1%} over a year), despite {m(63):+.1%} in 3 months."
    if model == "trend": return f"The trend points {way}: {m(63):+.1%} over 3 months, {m(252):+.1%} over a year."
    return f"In past data, setups like this one tended to go {way} over the next month."
