"""Researcher B (calendar spreads, oil relative value): NO signal met the PREREG bar, so SIGNALS is empty.
The two functions below are the closest near-misses, kept for reproduction only; they are NOT submitted."""
import numpy as np, pandas as pd
import lab

def wti_brent_mom250(P):
    """kind="out": 250d momentum of WTI (CRUDE_W, December contract) minus Brent (front). Net Sharpe 0.07."""
    r = P["ret"]; s = r["CRUDE_W"] - r["BRENT_W"]
    z = s.rolling(250, min_periods=125).sum() / (s.rolling(250, min_periods=120).std() * 250**.5)
    z = z.clip(-2, 2).where(r[["CRUDE_W", "BRENT_W"]].notna().all(axis=1)).ffill(limit=3)
    W = pd.DataFrame(0.0, index=r.index, columns=r.columns); W["CRUDE_W"] = z; W["BRENT_W"] = -z
    return W

def wti_spread_carry(P):
    """kind="spread": sign of the WTI curve carry applied to the CRUDE_W calendar spread. Net Sharpe -0.03."""
    W = np.sign(P["carry"].rolling(5, min_periods=1).mean()) / lab.mvol(P, "spread").clip(lower=.03)
    W.loc[:, W.columns != "CRUDE_W"] = 0.0
    return W

SIGNALS = {}
