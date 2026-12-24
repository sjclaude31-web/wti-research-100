"""Researcher E: EIA fundamentals on the energy complex. All specs fixed from economics before any return was seen.
Weekly data are sampled Friday (after the usable-date stamp); seasonal norm = prior 5 years' same week (min 3).
Scores are in [-1,1], positive = long, divided by trailing market vol; NaN = no data (flat)."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../s3")
import lab
INV = {"CRUDE_W": "crude", "HEATOIL": "distillate", "GASOILINE": "gasoline", "GAS_US": "natgas"}

def _wk(P): return P["eia"].resample("W-FRI").last()
def _norm(s): return pd.concat([s.shift(52 * k) for k in range(1, 6)], axis=1).pipe(lambda x: x.mean(axis=1).where(x.count(axis=1) >= 3))
def _z(x): return (x / x.rolling(156, min_periods=52).std()).clip(-2, 2) / 2

def _level(E):     # theory of storage: stocks below seasonal norm -> scarcity, positive risk premium
    return {m: -_z(np.log(E[c]) - _norm(np.log(E[c]))) for m, c in INV.items()}
def _surprise(E):  # builds above the seasonal change over the last 4 weeks -> bearish
    out = {}
    for m, c in INV.items():
        d = np.log(E[c]).diff(); out[m] = -_z((d - _norm(d)).rolling(4).sum())
    return out
def _cushing(E):   # low stocks at the WTI delivery point -> long crude
    c = np.log(E["cushing"]); return {"CRUDE_W": -_z(c - c.rolling(156, min_periods=52).mean())}
def _util(E):      # high refinery runs vs season: more crude demand, more product supply
    u = _z(E["refinery_util"] - _norm(E["refinery_util"])); return {"CRUDE_W": u, "HEATOIL": -u, "GASOILINE": -u}
def _demand(E):    # year-on-year growth in total product supplied -> long oil complex
    d = _z(np.log(E["product_supplied"].rolling(4).mean()).diff(52)); return {m: d for m in ("CRUDE_W", "HEATOIL", "GASOILINE")}
def _prod(E):      # year-on-year crude production growth -> short crude
    return {"CRUDE_W": -_z(np.log(E["production"].rolling(4).mean()).diff(52))}

def _weights(P, parts, relative=False):
    E = _wk(P); R = P["ret"]; fs = [f(E) for f in parts]
    S = pd.DataFrame({m: pd.concat([f[m] for f in fs if m in f], axis=1).mean(axis=1) for m in INV if any(m in f for f in fs)}, index=E.index).reindex(columns=list(INV))
    if relative: S = S.sub(S.mean(axis=1), axis=0).where(S.count(axis=1) >= 2)
    S = S.reindex(S.index.union(R.index)).ffill(limit=10).reindex(R.index)
    return (S / lab.mvol(P, "out")[list(INV)]).reindex(columns=R.columns).fillna(0)

def level(P): return _weights(P, [_level])
def surprise(P): return _weights(P, [_surprise])
def storage(P): return _weights(P, [_level, _surprise])
def relative(P): return _weights(P, [_level], relative=True)
def cushing(P): return _weights(P, [_cushing])
def util(P): return _weights(P, [_util])
def demand(P): return _weights(P, [_demand])
def production(P): return _weights(P, [_prod])
def balance(P): return _weights(P, [_level, _surprise, _cushing, _util, _demand, _prod])

SIGNALS = {}
