"""Frozen carry+trend rule on the wide futures universe. See DIVERSIFIED_PREREG.md."""
import os,sys,glob,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H,H+"/ideas"]; D=H+"/../data"
import build_data as BD, quant as q, strategy as S
from stress import boot
import statsmodels.api as sm
FIX="--raw" not in sys.argv
def rd(k):
    try: x=BD.one("../uni/"+k); return k,x.replace([np.inf,-np.inf],np.nan) if len(x) else None
    except Exception as e: return k,None
def main():
    cfg=pd.read_csv(D+"/cfg/instrumentconfig.csv").set_index("Instrument"); spr=pd.read_csv(D+"/cfg/spreadcosts.csv").set_index("Instrument").SpreadCost
    ks=[os.path.basename(f)[:-4] for f in glob.glob(D+"/uni/*.csv")]
    with ProcessPoolExecutor(4) as ex: P={k:x for k,x in ex.map(rd,ks,chunksize=8) if x is not None and k in spr.index}
    keep={}; drop={"short":0,"badprice":0,"cost":0,"dup":0}
    for k,x in P.items():
        d=x[x.index<="2018-12-31"]
        if len(d)<1260: drop["short"]+=1; continue
        if (d.price<=0).any() or d.ret.abs().max()>.6: drop["badprice"]+=1; continue
        vol=d.ret.std()*16; c=spr[k]/d.price.iloc[-756:].median()+.5e-4
        if not (vol>0 and c/vol<.01): drop["cost"]+=1; continue
        keep[k]=x
    R=pd.DataFrame({k:keep[k].ret for k in keep}).loc["1986-07":]
    C=R.loc["2009":"2018"].rolling(3).sum().corr(min_periods=250); ok=[]
    for k in sorted(keep,key=lambda k:-len(keep[k])):
        if any(C.loc[k,j]>.97 for j in ok): drop["dup"]+=1
        else: ok.append(k)
    keep={k:keep[k] for k in ok}; print("used",len(ok),"dropped",drop); print(cfg.AssetClass[ok].value_counts().to_dict())
    p=pd.concat(keep,axis=1).swaplevel(axis=1).sort_index(axis=1).sort_index(); p=p[(p.index>="1986-07-01")&(p.index<="2024-03-28")]
    bad=p["ret"].abs()>.6; print("implausible returns after 2018, zeroed:",int(bad.sum().sum())); r=p["ret"].astype(float).where(~bad).fillna(0)
    price=p["price"].astype(float); live=price.ffill(limit=5).gt(0); V=q._vol(p.astype(float),ok)
    ac=cfg.AssetClass[ok]; mat=live.cumsum()>300
    n=pd.DataFrame({k:mat.loc[:,ac[ac==ac[k]].index].sum(axis=1) for k in ok}); iw=(1/n).where(mat)
    cost=(pd.DataFrame({k:spr[k]/price[k].ffill() for k in ok}).clip(upper=.01).fillna(0)+.5e-4).mul(np.select([p.index<"2000",p.index<"2006"],[4.,2.],1.),axis=0)
    # Post-hoc data fix (after first run): a market is untradeable while >30% of its last 60 days are unchanged,
    # or while cost per side > 1% of its CURRENT annual vol (the preregistered cost rule, applied through time).
    if FIX:
        stale=(r==0).where(price.notna()).rolling(90,min_periods=40).mean()>.30
        live=live&~stale&(cost/np.select([p.index<"2000",p.index<"2006"],[4.,2.],1.)[:,None]<.01*V)
    roll=p["roll"].fillna(0).astype(float)
    def book(f,dd=True):
        s=S.states(f); w=(s*f.abs().clip(lower=.25)/V*iw).where(live).fillna(0)[ok]; W,Rv=w.values,r[ok].values; sc=np.zeros(len(W)); lam=np.exp(-np.arange(125)[::-1]/30)
        for t in range(125,len(W)):
            x=Rv[t-124:t+1]@W[t]; v=np.sqrt((lam*x*x).sum()/lam.sum()*252); sc[t]=.10/v if v>1e-9 else 0
        w=w.mul(sc,axis=0)
        if dd: w=q.dd_control(w,{"ret":r})
        return S.buffered(w.fillna(0))
    def pnl(w,m=1,lag=2):
        h=w.shift(lag).fillna(0); return (h*r).sum(axis=1)-((h.diff().abs().fillna(0)+2*h.abs()*roll)*cost*m).sum(axis=1)
    sr=lambda x:x.mean()/x.std()*252**.5; mdd=lambda x:((1+x).cumprod()/(1+x).cumprod().cummax()-1).min()
    pf=p.copy(); f=S.forecast(p,ok).astype(float); w=book(f); base=pnl(w)
    def trades(w,a,b):
        h=w.shift(2).fillna(0); net=h*r-(h.diff().abs().fillna(0)+2*h.abs()*roll)*cost; o=[]
        for k in ok:
            g=np.sign(h[k]); t=net[k].groupby((g!=g.shift()).cumsum()).agg(["sum",lambda s:s.index[0]]); t["g"]=g.groupby((g!=g.shift()).cumsum()).first(); o.append(t[t.g!=0])
        t=pd.concat(o); t.columns=["pnl","start","g"]; t=t[(t.start>=a)&(t.start<=b)]; return len(t),(t.pnl>0).mean(),t.pnl[t.pnl>0].mean()/-t.pnl[t.pnl<=0].mean()
    for lab,a,b in (("1987-2018","1987-07-01","2018-12-31"),("2019-2024","2019-01-01","2024-03-28")):
        x=base[a:b]; m=(1+x).resample("ME").prod()-1; y=(1+x).groupby(x.index.year).prod()-1; n_,wr,po=trades(w,a,b)
        X=sm.add_constant(r[["SP500"]].loc[a:b]) if "SP500" in r else sm.add_constant(r[["SP500_micro"]].loc[a:b]); o=sm.OLS(x,X).fit(cov_type="HAC",cov_kwds={"maxlags":10})
        print(f"\n== {lab} SR {sr(x):.2f} ret {x.mean()*252:.1%} vol {x.std()*252**.5:.1%} mdd {mdd(x):.1%} end100 {100*(1+x).prod():.0f} | trades {n_} win {wr:.1%} payoff {po:.1f} | months+ {(m>0).mean():.0%} years+ {(y>0).mean():.0%} worst yr {y.min():.1%} | alpha {o.params.iloc[0]*252:.1%} t {o.tvalues.iloc[0]:.2f} beta {o.params.iloc[1]:.2f}")
        print("  cost x2 %.2f x3 %.2f | 1d later %.2f 5d later %.2f"%tuple(sr(z[a:b]) for z in (pnl(w,2),pnl(w,3),pnl(w,1,3),pnl(w,1,7))))
        h=w.shift(2)[a:b]; print("  by class",{c:round(sr((h*r[a:b])[ac[ac==c].index].sum(axis=1)),2) for c in ac.unique()},"cost/yr %.1f%%"%(100*(pnl(w,0)-base)[a:b].mean()*252),"max single %.1fx"%h.abs().max().max(),"avg gross %.1fx"%h.abs().sum(axis=1).mean())
        if lab[0]=="2": print("  years",y.round(3).to_dict())
    rng=np.random.default_rng(0); xs=[]
    h=w.loc["2019":].values; rr=r[w.columns].loc["2019":].values; live_=sr(pd.Series((np.roll(h,2,0)*rr).sum(1)))
    for _ in range(500): xs.append(sr(pd.Series((np.roll(h,int(rng.integers(60,len(h)-60)),0)*rr).sum(1))))
    print("2019+ beats random timing",(np.array(xs)<live_).mean())
    for nme,g in (("trend only",S.forecast(p,ok,1.).astype(float)),("carry only",S.forecast(p,ok,0.).astype(float))):
        x=pnl(book(g)); print(nme,"SR 87-18 %.2f  19-24 %.2f"%(sr(x["1987-07":"2018"]),sr(x["2019":])))
    print("boot5y",{k:round(float(v),2) for k,v in boot(base["1987-07":],5).items()}); base.to_frame("ret").to_csv(H+"/diversified_returns.csv")
if __name__=="__main__": main()
