import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import harness as h
LEGS=["CL","CLD","HO","RB","GO"]
PAIRS=[("HO","CL"),("RB","CL"),("GO","HO")]
def spread_ret(p,a,b):
    R=p["ret"][[a,b]]; ok=R.notna().all(axis=1)
    return (R[a]-R[b]).where(ok,0.0), ok
def build(p,pos,pairs):
    """pos: list of spread signals in [-1,1]; risk-weight each spread by inverse ewma vol."""
    W=pd.DataFrame(0.0,p.index,LEGS)
    for s,(a,b) in zip(pos,pairs):
        sr,ok=spread_ret(p,a,b)
        u=(s*0.10/h.ewvol(sr.where(ok),60)).where(ok,0).fillna(0).clip(-5,5)/len(pairs)
        W[a]+=u; W[b]-=u
    return h.vol_target(W,p["ret"],0.10,60,3.0)
def mom(p,a,b):
    c=spread_ret(p,a,b)[0].cumsum()
    return sum(np.sign(c-c.shift(n)) for n in (21,63,126,252))/4
def rev(p,a,b):
    c=spread_ret(p,a,b)[0].cumsum()
    z=sum(((c-c.rolling(n).mean())/c.rolling(n).std()).clip(-2,2)/2 for n in (21,63,126))/3
    return -z
def carry(p,a,b):
    d=(p["carry"][a]-p["carry"][b]).ffill(limit=5)
    return np.sign(d).rolling(21,min_periods=1).mean()

def seasonal(p,a,b,min_years=5):
    """t-stat of the spread's return in this calendar month over PRIOR years only."""
    sr,ok=spread_ret(p,a,b); m=sr.where(ok).resample("MS").sum(min_count=10).dropna()
    t=pd.Series(np.nan,m.index)
    for mo in range(1,13):
        x=m[m.index.month==mo]
        t[x.index]=(x.expanding(min_years).mean()/x.expanding(min_years).std()*np.sqrt(x.expanding().count())).shift(1)
    ahead=p.index+pd.offsets.BDay(2)   # month in which the position earns (calendar only, no data)
    hist={}
    for d,v in t.items(): hist[(d.year,d.month)]=v
    def look(d):
        for y in range(d.year,d.year-3,-1):
            if (y,d.month) in hist and y==d.year: return hist[(y,d.month)]
        x=m[(m.index.month==d.month)&(m.index.year<d.year)]
        return x.mean()/x.std()*np.sqrt(len(x)) if len(x)>=min_years else 0.0
    cache={}
    vals=[]
    for d in ahead:
        k=(d.year,d.month)
        if k not in cache:
            x=m[(m.index.month==d.month)&(m.index<pd.Timestamp(d.year,d.month,1))]
            cache[k]=x.mean()/x.std()*np.sqrt(len(x)) if len(x)>=min_years and x.std()>0 else 0.0
        vals.append(cache[k])
    return pd.Series(vals,p.index).clip(-2,2)/2
def carry_deseas(p,a,b):
    d=(p["carry"][a]-p["carry"][b]).ffill(limit=5)
    norm=d.groupby(d.index.month).transform(lambda x:x.expanding(250).mean())
    return np.sign(d-norm).where(norm.notna(),0).rolling(21,min_periods=1).mean()
def xs_carry(p):
    C=["CL","HO","RB","GO"]
    c=p["carry"][C].ffill(limit=5).rolling(252,min_periods=126).mean()
    rk=c.rank(axis=1); s=rk.sub(rk.mean(axis=1),axis=0).fillna(0)
    vol=p["ret"][C].apply(lambda x:h.ewvol(x,60))
    u=(s/vol).fillna(0); u=u.sub(u.mean(axis=1),axis=0)
    u=u.where(c.notna(),0)
    W=pd.DataFrame(0.0,p.index,LEGS); W[C]=u
    return h.vol_target(W,p["ret"],0.10,60,3.0)
