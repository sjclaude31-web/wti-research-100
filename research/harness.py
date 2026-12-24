"""Shared evaluator. Every evaluate() call is logged to trials.jsonl (multiple-testing count).
Weights W[t] = notional/equity decided with data up to close t. They earn returns from t+2 on
(fill at close t+1): W.shift(2)*ret. Futures returns are excess returns; cash interest is ignored."""
import os, json, numpy as np, pandas as pd
H=os.path.dirname(os.path.abspath(__file__))
COST={"CL":2.0,"CLD":4.0,"HO":3.0,"RB":3.0,"GO":4.0,"NG":6.0,"SP":1.0}  # bp of notional per side
ALL=["CL","CLD","HO","RB","GO","NG"]
def load(path=None):
    return pd.read_pickle(path or os.path.join(H,"dev.pkl"))
def ewvol(r,span=40): return r.ewm(span=span,min_periods=40).std()*np.sqrt(252)
def vol_target(W,ret,target=0.10,span=60,cap=3.0):
    """Scale weights so ex-ante portfolio vol ~ target, using only past data. cap = max gross leverage."""
    R=ret[W.columns].fillna(0); W=W.fillna(0)
    C=R.ewm(span=span,min_periods=60).cov()
    v=np.full(len(W),np.nan); a=C.values.reshape(len(R),len(W.columns),len(W.columns)); w=W.values
    v=np.sqrt(np.einsum("ti,tij,tj->t",w,np.nan_to_num(a),w)*252)
    s=pd.Series(np.where(v>1e-6,target/np.maximum(v,1e-6),0),W.index)
    out=W.mul(s,axis=0); g=out.abs().sum(axis=1)
    return out.mul((cap/g.where(g>cap)).fillna(1),axis=0)
def pnl(W,panel,cost_mult=1.0,lag=2):
    cols=list(W.columns); R=panel["ret"][cols].fillna(0); w=W.fillna(0).reindex(R.index).fillna(0).shift(lag).fillna(0)
    roll=panel["roll"][cols].fillna(0); c=pd.Series({k:COST[k] for k in cols})/1e4*cost_mult
    turn=w.diff().abs().fillna(0)+2*w.abs()*roll
    era=pd.Series(np.select([R.index<"2000",R.index<"2006"],[4.,2.],1.),R.index)   # red-team fix 3: pit-era costs
    return (w*R).sum(axis=1)-(turn*c).sum(axis=1)*era, turn.sum(axis=1), w
def metrics(r,panel=None,ann=252):
    r=r.dropna(); eq=(1+r).cumprod(); dd=eq/eq.cummax()-1; s=r.std()
    m=dict(years=len(r)/ann,ann_ret=r.mean()*ann,vol=s*np.sqrt(ann),sharpe=r.mean()/s*np.sqrt(ann) if s>0 else 0,
      max_dd=dd.min(),end_100=100*eq.iloc[-1],worst_day=r.min(),skew=r.skew(),kurt=r.kurt())
    y=(1+r).groupby(r.index.year).prod()-1; m["pos_years"]=(y>0).mean(); m["worst_year"]=y.min()
    if panel is not None:
        for b in ("SP","CL"):
            x=panel["ret"][b].reindex(r.index).fillna(0); beta=np.cov(r,x)[0,1]/x.var()
            m[f"beta_{b}"]=beta; m[f"alpha_{b}"]=(r.mean()-beta*x.mean())*ann; m[f"treynor_{b}"]=r.mean()*ann/beta
    return m
def null_pct(W,panel,runs=300,seed=0):
    """Random-timing null: rotate the whole position book in time by a random offset (>=1y).
    Keeps exposure, turnover and autocorrelation; destroys timing. Returns % of nulls beaten."""
    rng=np.random.default_rng(seed); live=pnl(W,panel)[0]; f=lambda r:r.mean()/r.std()
    base=f(live); n=len(W); z=[]
    for _ in range(runs):
        k=int(rng.integers(252,n-252)); z.append(f(pnl(pd.DataFrame(np.roll(W.fillna(0).values,k,axis=0),W.index,W.columns),panel)[0]))
    return float((np.array(z)<base).mean())
SUB=[("1987","1996"),("1997","2004"),("2005","2011"),("2012","2018")]
def evaluate(W,panel,name,author="?",null=False,log=True,verbose=True):
    r,t,w=pnl(W,panel); m=metrics(r,panel); m["turnover_yr"]=t.mean()*252
    for a,b in SUB:
        x=r[a:b]; m[f"SR_{a}-{b}"]=x.mean()/x.std()*np.sqrt(252) if len(x)>100 and x.std()>0 else np.nan
    if null: m["null_pct"]=null_pct(W,panel)
    if log:
        with open(os.path.join(H,"trials.jsonl"),"a") as f: f.write(json.dumps(dict(name=name,author=author,**{k:float(v) for k,v in m.items()}))+"\n")
    if verbose: print(name," ".join(f"{k}={v:.3f}" for k,v in m.items()))
    return m
