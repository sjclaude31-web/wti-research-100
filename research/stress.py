"""Stress suite. Usage: run(panel, label)"""
import numpy as np, pandas as pd, json, os
from scipy.stats import norm
from harness import *
import strategy as S
sr=lambda r:r.mean()/r.std()*np.sqrt(252)
mdd=lambda r:((1+r).cumprod()/(1+r).cumprod().cummax()-1).min()
def dsr(r,n_trials,trial_sr_sd):
    """Deflated Sharpe (Bailey & Lopez de Prado): P(true SR>0) after picking the best of n_trials."""
    s=r.mean()/r.std(); T=len(r); g=0.5772
    s0=trial_sr_sd/np.sqrt(252)*((1-g)*norm.ppf(1-1/n_trials)+g*norm.ppf(1-1/(n_trials*np.e)))
    return norm.cdf((s-s0)*np.sqrt(T-1)/np.sqrt(1-r.skew()*s+(r.kurt()+2)/4*s*s)), s0*np.sqrt(252)
def boot(r,years,n=5000,block=63,seed=0):
    rng=np.random.default_rng(seed); x=r.values; L=int(years*252); k=L//block+1
    st=rng.integers(0,len(x)-block,(n,k)); I=(st[:,:,None]+np.arange(block)).reshape(n,-1)[:,:L]
    e=np.cumprod(1+x[I],axis=1); dd=(e/np.maximum.accumulate(np.maximum(e,1),axis=1)-1).min(axis=1); f=e[:,-1]
    return dict(years=years,median_end=100*np.median(f),p5_end=100*np.percentile(f,5),p95_end=100*np.percentile(f,95),p_loss=(f<1).mean(),median_dd=np.median(dd),p95_dd=np.percentile(dd,5),p_dd_gt_30=(dd<-.3).mean())
def run(p,start=None,end=None,W=None):
    W=S.signal(p) if W is None else W; cut=lambda r:r.loc[start:end]; o={}
    r=cut(pnl(W,p)[0]); o["base"]=metrics(r,p)
    for m in (0,2,3,5): x=cut(pnl(W,p,cost_mult=m)[0]); o[f"cost x{m}"]=dict(sharpe=sr(x),max_dd=mdd(x))
    for l in (3,4,7): x=cut(pnl(W,p,lag=l)[0]); o[f"fill {l-2}d late"]=dict(sharpe=sr(x),max_dd=mdd(x))
    x=r.drop(r.nlargest(10).index); o["remove 10 best days"]=dict(sharpe=sr(x),max_dd=mdd(x))
    for c in W.columns: x=cut(pnl(W.drop(columns=c),p)[0]); o[f"without {c}"]=dict(sharpe=sr(x),max_dd=mdd(x))
    # gap shocks: every petroleum market gaps 25% (NG 35%) AGAINST the held book on one day a year
    w=cut(W.shift(2).fillna(0)); sh=pd.Series({c:.35 if c=="NG" else .25 for c in W.columns})
    hit=(w.abs()*sh).sum(axis=1); o["one-day gap against every position"]=dict(avg_loss=-hit.mean(),p95_loss=-hit.quantile(.95),worst_loss=-hit.max())
    same=(w*sh).sum(axis=1).abs(); o["whole complex gaps 25% one way (bad way)"]=dict(avg_loss=-same.mean(),p95_loss=-same.quantile(.95),worst_loss=-same.max())
    return r,o
