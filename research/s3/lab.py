"""Shared evaluator for swarm 3. A signal is f(P) -> W (date x market), using data up to close t only.
Two instruments: kind="out" trades the front contract; kind="spread" trades long front / short next (W is the front leg).
Fill at close t+1, so W[t] earns from t+2. Every evaluate() call is logged to trials.jsonl."""
import os, json, numpy as np, pandas as pd
H=os.path.dirname(os.path.abspath(__file__))
def load(): return pd.read_pickle(H+"/dev.pkl")
def rets(P,kind): return (P["ret"] if kind=="out" else P["ret"]-P["ret2"]).astype(float)
def live(P,kind):
    r=rets(P,kind); stale=(r==0).where(r.notna()).rolling(90,min_periods=40).mean()>.30
    return (r.notna().rolling(20,min_periods=1).sum()>=10)&~stale.fillna(False).astype(bool)&(r.notna().cumsum()>250)
def mvol(P,kind): return rets(P,kind).ewm(span=60,min_periods=60).std()*252**.5
def book(W,P,kind="out",target=0.10,cap=None):
    """Scale raw weights to ~10% ex-ante annual vol using trailing 125-day realised book risk; gross capped."""
    cap=cap or (6.0 if kind=="out" else 20.0)
    R=rets(P,kind); W=W.reindex(index=R.index,columns=R.columns).where(live(P,kind)).fillna(0)
    w,r=W.values,R.fillna(0).values; sc=np.zeros(len(W)); lam=np.exp(-np.arange(125)[::-1]/30)
    for t in range(125,len(W)):
        x=r[t-124:t+1]@w[t]; v=np.sqrt((lam*x*x).sum()/lam.sum()*252); sc[t]=target/v if v>1e-9 else 0
    out=W.mul(sc,axis=0); g=out.abs().sum(axis=1); out=out.mul((cap/g.where(g>cap)).fillna(1),axis=0)
    return out.ewm(span=3).mean()
def pnl(w,P,kind="out",cost_mult=1.0,lag=2):
    R=rets(P,kind).fillna(0); h=w.shift(lag).fillna(0); c=P["cost"].fillna(.01)*(1 if kind=="out" else 2)*cost_mult
    turn=h.diff().abs().fillna(0)+2*h.abs()*P["roll"].fillna(0)
    return (h*R).sum(axis=1)-(turn*c).sum(axis=1)
def sr(x): s=x.std(); return float(x.mean()/s*252**.5) if s>0 else 0.0
def maxdd(x): e=(1+x).cumprod(); return float((e/e.cummax()-1).min())
def null_pct(w,P,kind,a,b,n=500,seed=0):
    """Random-timing null: rotate the position book in time (>=60 days). Percent of rotations beaten (gross of costs)."""
    h=w.shift(2).fillna(0)[a:b].values; r=rets(P,kind).fillna(0)[a:b].values; rng=np.random.default_rng(seed)
    f=lambda x:x.mean()/(x.std()+1e-12); base=f((h*r).sum(1))
    return float(np.mean([f((np.roll(h,int(rng.integers(60,len(h)-60)),0)*r).sum(1))<base for _ in range(n)]))
START="1990-01-01"
def evaluate(fn,P,name,kind="out",author="?",log=True,null=True):
    w=book(fn(P),P,kind); x=pnl(w,P,kind); a=max(pd.Timestamp(START),x[x!=0].index[0]); x=x[a:]
    mid=x.index[len(x)//2]
    m=dict(start=str(a.date()),sharpe=sr(x),first_half=sr(x[:mid]),second_half=sr(x[mid:]),ret=float(x.mean()*252),vol=float(x.std()*252**.5),
        maxdd=maxdd(x),cost2=sr(pnl(w,P,kind,2)[a:]),lag1=sr(pnl(w,P,kind,1,3)[a:]),gross=sr(pnl(w,P,kind,0)[a:]),
        beta_oil=float(x.corr(P["ret"]["CRUDE_W"].reindex(x.index).fillna(0))) if "CRUDE_W" in P["ret"] else 0.0)
    if null: m["null_pct"]=null_pct(w,P,kind,a,x.index[-1])
    if log:
        with open(H+"/trials.jsonl","a") as f: f.write(json.dumps(dict(name=name,author=author,kind=kind,**m))+"\n")
    print(name,{k:(round(v,3) if isinstance(v,float) else v) for k,v in m.items()})
    return m
def leak_check(fn,P,cut="2012-06-29"):
    """Signal values up to `cut` must not change when later data is removed."""
    Q={k:(v.loc[:cut] if k!="cls" else v) for k,v in P.items()}; a=fn(P).loc[:cut]; b=fn(Q).reindex_like(a)
    return float(np.nanmax(np.abs((a.fillna(0)-b.fillna(0)).values)))<1e-8
