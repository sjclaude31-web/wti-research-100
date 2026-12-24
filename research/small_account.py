"""Carry+trend in WHOLE micro/mini contracts for a small account. See SMALL_PREREG.md.
  python small_account.py            backtest all account sizes, write small_trades.csv (12k blotter)"""
import os,sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,H+"/ideas"]; D=H+"/../data"
import build_data as BD, quant as q, strategy as S
U={"CAD_micro":"FX","AUD_micro":"FX","GBP_micro":"FX","EUR_micro":"FX","CHF_micro":"FX","JPY_mini":"FX","CORN_mini":"Ags","WHEAT_mini":"Ags","SOYBEAN_mini":"Ags",
   "COPPER-micro":"Metals","GOLD_micro":"Metals","CRUDE_W_micro":"Oil","GAS_US_mini":"Oil","SP500_micro":"Equity","US2":"Bond"}
K=list(U)
def load():
    P=pd.concat({k:BD.one("../uni/"+k) for k in K},axis=1).swaplevel(axis=1).sort_index(axis=1).sort_index()
    P=P[(P.index>="1986-07-01")&(P.index<="2024-03-28")]
    pt=pd.read_csv(D+"/cfg/instrumentconfig.csv").set_index("Instrument").Pointsize[K].astype(float); sp=pd.read_csv(D+"/cfg/spreadcosts.csv").set_index("Instrument").SpreadCost[K]
    return P,pt,sp
def prep(p,pt,sp,entry=.5):
    r=p["ret"][K].astype(float).fillna(0); px=p["price"][K].astype(float); live=px.ffill(limit=5).gt(0); V=q._vol(p.drop(columns="contract",level=0).astype(float),K)
    not_=px.ffill()*pt; side=sp*pt+1.0                       # $ per contract, $ cost per side
    stale=(r==0).where(px.notna()).rolling(90,min_periods=40).mean()>.30; live=live&~stale&(side/not_<.01*V)
    cls=pd.Series(U); mat=live.cumsum()>300; n=pd.DataFrame({k:mat[cls[cls==cls[k]].index].sum(axis=1) for k in K})
    f=S.forecast(p.drop(columns="contract",level=0).astype(float),K); s=S.states(f)
    w=(s*f.abs().clip(lower=.25)/V*(1/n).where(mat)).where(live).fillna(0)
    era=pd.Series(np.select([p.index<"2000",p.index<"2006"],[4.,2.],1.),p.index)
    return r,not_.values,side.values,w.values,era.values,p["roll"][K].fillna(0).astype(float).values
def lots(target,C,unit,cost,cap,cur):
    """Whole contracts closest in risk to `target` weights. unit = weight of one contract. Small penalty for trading."""
    n=np.zeros(len(target)); pen=lambda n:(np.abs(n-cur)*cost).sum()/cap*4      # cost amortised over ~a quarter
    te=lambda n:np.sqrt(max((d:=n*unit-target)@C@d,0))+pen(n); best=te(n); sg=np.sign(target)
    while True:
        c=[(te(n+sg[i]*(np.arange(len(n))==i)),i) for i in np.nonzero((sg!=0)&(np.abs(n*unit)<np.abs(target)+unit))[0]]
        if not c or min(c)[0]>=best-1e-9: return n
        best,i=min(c); n[i]+=sg[i]
def run(a):
    cap,tv,ideal=a; p,pt,sp=load(); r,N,side,W,era,roll=prep(p,pt,sp); R=r.values; T=len(R); n=np.zeros((T,len(K))); cur=np.zeros(len(K)); lam=np.exp(-np.arange(125)[::-1]/30); lam/=lam.sum()
    eq=1.;hist=[];tgt=np.zeros((T,len(K)))
    for t in range(125,T):
        if (t%5==0):
            X=R[t-124:t+1]; C=(X*lam[:,None]).T@X*252+np.eye(len(K))*1e-6; v=np.sqrt(W[t]@C@W[t]); w=W[t]*(tv/v) if v>1e-6 and W[t].any() else W[t]*0
            e=pd.Series(hist[-504:]).add(1).cumprod() if hist else None; dd=1-e.iloc[-1]/max(1,e.max()) if hist else 0
            w=w*np.clip(1-.7*dd/.20,.3,1); unit=np.nan_to_num(N[t]/cap,nan=9e9)
            cur=w/unit if ideal else lots(w,C,unit,side*era[t],cap,cur)
        n[t]=cur
        hist.append(float(np.nansum(n[t-2]*np.nan_to_num(N[t-1])/cap*R[t])))       # own P&L up to today only
    h=np.vstack([np.zeros((2,len(K))),n[:-2]]); Np=np.nan_to_num(np.vstack([N[:1],N[:-1]])); trn=np.abs(np.diff(h,axis=0,prepend=0))+2*np.abs(h)*roll
    pn=h*Np*R-trn*np.nan_to_num(side)*era[:,None]                                   # $ P&L by market
    return a,pd.DataFrame(pn/cap,p.index,K),pd.DataFrame(h,p.index,K),pd.DataFrame(np.abs(h)*Np/cap,p.index,K),(trn*np.nan_to_num(side)*era[:,None]).sum(1)/cap,p["price"][K]
def trades(pn,h,px):
    o=[]
    for k in K:
        g=np.sign(h[k])
        for _,i in g.groupby((g!=g.shift()).cumsum()).groups.items():
            if g[i[0]]: o.append((k,"LONG" if g[i[0]]>0 else "SHORT",i[0].date(),px[k].ffill()[i[0]],i[-1].date() if i[-1]<h.index[-1] else "OPEN",px[k].ffill()[i[-1]],h.loc[i,k].abs().max(),len(i),pn.loc[i,k].sum()))
    return pd.DataFrame(o,columns="market side entry entry_px exit exit_px max_lots days pnl_frac".split())
if __name__=="__main__":
    J=[(12e3,.10,0),(12e3,.15,0),(25e3,.10,0),(50e3,.10,0),(100e3,.10,0),(100e3,.10,1)]
    with ProcessPoolExecutor(4) as ex: res=list(ex.map(run,J))
    sr=lambda x:x.mean()/x.std()*252**.5; mdd=lambda x:(x.cumsum()-np.maximum(x.cumsum().cummax(),0)).min()   # constant capital: drawdown as % of starting capital
    rows=[]
    for (c,tv,i),pn,h,g,cs,px in res:
        x=pn.sum(axis=1); t=trades(pn,h,px); 
        for lab,a,b in (("1987-2018","1987-07-01","2018-12-31"),("2019-24","2019-01-01","2024-03-28")):
            z=x[a:b]; u=t[(pd.to_datetime(t.entry)>=a)&(pd.to_datetime(t.entry)<=b)]; m=z.resample("ME").sum()
            rows.append(dict(account=("ideal" if i else f"${c/1e3:.0f}k")+f" {tv:.0%}",period=lab,sharpe=sr(z),ret=z.mean()*252,vol=z.std()*252**.5,maxdd=mdd(z),win=(u.pnl_frac>0).mean(),trades=len(u),mkts=(h[a:b]!=0).sum(axis=1).mean(),flat=(h[a:b]==0).all(axis=1).mean(),cost_yr=pd.Series(cs,x.index)[a:b].mean()*252,gross_max=g[a:b].sum(axis=1).max(),worst_day=z.min(),months_up=(m>0).mean()))
        if (c,tv,i)==(12e3,.10,0): t["pnl_$"]=(t.pnl_frac*c).round(0); t.to_csv(H+"/small_trades.csv",index=False)
        if c in(12e3,50e3) and not i: print(c,tv,"yearly 2019+",x["2019":].groupby(x["2019":].index.year).sum().round(3).to_dict(),"| held days",(h["2019":]!=0).mean().round(2)[lambda s:s>.05].to_dict())
    print(pd.DataFrame(rows).round(3).to_string(index=False))
