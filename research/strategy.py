"""PETROLEUM CARRY + TREND: final candidate, frozen before the 2019+ holdout was opened.

Markets  WTI front, WTI Dec, heating oil, gasoline, gasoil, nat gas (futures, long/short).
Forecast f = half trend (EWMAC + breakout ensemble) + half carry (smoothed roll yield / vol), in ideas/quant.py.
ENTRY    long when f > +0.5, short when f < -0.5 (signal at close t, filled at close t+1).
EXIT     when f crosses back through zero. A direct jump to the other side reverses.
SIZE     |f| / volatility; resized only when >20% away from target. Portfolio vol target 10%, gross cap 3x.
DRAWDOWN risk is cut linearly, down to 30%, as the undelevered book's 2y drawdown nears 20%.
"""
import os, sys, numpy as np, pandas as pd
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,os.path.join(H,"ideas")]
from harness import vol_target, pnl, COST
import quant as q
ENTRY,EXIT,BUFFER=0.5,0.0,0.20
def forecast(p,c=q.ALLI,wt=.5):
    return wt*(q.f_ewmac(p,c)+q.f_breakout(p,c))/2+(1-wt)*q.f_carry(p,c)
def states(f,entry=ENTRY,exit=EXIT):
    a=f.values; s=np.zeros_like(a); cur=np.zeros(a.shape[1])
    for t in range(len(a)):
        x=a[t]; ok=~np.isnan(x)
        cur=np.where(ok&(cur>0)&(x<exit),0,cur); cur=np.where(ok&(cur<0)&(x>-exit),0,cur)
        cur=np.where(ok&(x>entry),1,cur); cur=np.where(ok&(x<-entry),-1,cur); s[t]=cur
    return pd.DataFrame(s,f.index,f.columns)
def buffered(W,b=BUFFER):
    a=W.values; o=np.zeros_like(a); cur=np.zeros(a.shape[1])
    for t in range(len(a)):
        x=a[t]; ch=(np.abs(x-cur)>b*np.abs(x))|(np.sign(x)!=np.sign(cur)); cur=np.where(ch,x,cur); o[t]=cur
    return pd.DataFrame(o,W.index,W.columns)
def signal(p,entry=ENTRY,exit=EXIT,dd=True,c=q.ALLI,wt=.5):
    f=forecast(p,c,wt); s=states(f,entry,exit)
    w=s*f.abs().clip(lower=.25)/q._vol(p,c)*q.IW[c]
    W=vol_target(w.where(q._live(p,c)).fillna(0),p["ret"],target=.10)
    if dd: W=q.dd_control(W,p)
    return buffered(W.fillna(0))
def trades(p,W=None):
    """Entry/exit blotter. P&L is contribution to equity (%), net of costs, fills one day after signal."""
    W=signal(p) if W is None else W; out=[]
    for c in W.columns:
        w=W[c].shift(2).fillna(0); w1=W[c].shift(1).fillna(0); R=p["ret"][c].fillna(0)
        era=pd.Series(np.select([w.index<"2000",w.index<"2006"],[4.,2.],1.),w.index)
        cost=(w.diff().abs().fillna(0)+2*w.abs()*p["roll"][c].fillna(0))*COST[c]/1e4*era; net=w*R-cost; ct=p["contract"][c].ffill()
        sg=np.sign(w); g=(sg!=sg.shift()).cumsum()
        for _,i in sg.groupby(g).groups.items():
            if sg[i[0]]==0: continue
            k=p.index.get_loc(i[0]); e=p.index.get_loc(i[-1]); px=p["price"][c].ffill()
            out.append(dict(market=c,side="LONG" if sg[i[0]]>0 else "SHORT",entry_date=p.index[max(k-1,0)].date(),entry_px=px.iloc[max(k-1,0)],
              exit_date=i[-1].date() if e<len(p)-1 else "OPEN",exit_px=px.iloc[e],entry_contract=int(ct.iloc[max(k-1,0)]),exit_contract=int(ct.iloc[e]),move_pct_roll_adj=100*((1+R[i]).prod()-1),days=len(i),avg_weight=w[i].abs().mean(),pnl_pct_equity=100*(net[i].sum()-(cost.iloc[e+1] if e+1<len(p) and sg.iloc[e+1]==0 else 0))))
    return pd.DataFrame(out).sort_values("entry_date",key=lambda s:pd.to_datetime(s)).reset_index(drop=True)
