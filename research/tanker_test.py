import numpy as np,pandas as pd,statsmodels.api as sm,os
H=os.path.dirname(os.path.abspath(__file__)); D=os.path.join(H,"..","data")
d=pd.read_csv(D+"/portwatch/chokepoints.csv",parse_dates=["date"])
cap=d.pivot(index="date",columns="portname",values="capacity_tanker").asfreq("D"); n=d.pivot(index="date",columns="portname",values="n_tanker").asfreq("D")
fut=pd.read_pickle(H+"/locked/full.pkl")["ret"]["CL"].loc["2018-10-01":].dropna()
sp=pd.read_csv(D+"/wti_spot.csv",parse_dates=["Date"]).set_index("Date").Price
s=sp.pct_change().loc["2024-03-29":]; s=s[s.index>fut.index[-1]]; r=pd.concat([fut,s]); r=r[r.index.dayofweek<5]
print("splice",fut.index[-1].date(),"->",s.index[0].date(),r.index[-1].date(),"overlap corr fut/spot 2021-23",round(fut["2021":"2023"].corr(sp.pct_change()["2021":"2023"]),2))
def release(x):
    """value for week ending Sunday S becomes known at Wednesday S+3 close; ffilled to trading days"""
    w=x[x.index.dayofweek==6]; w.index=w.index+pd.Timedelta(days=3)
    return w.reindex(w.index.union(r.index)).ffill(limit=9).reindex(r.index)
def yoy(x,k=28):
    m=x.rolling(k).mean(); g=np.log((m+1)/(m.shift(364)+1)); w=g[g.index.dayofweek==6]
    sd=w.shift(1).expanding(26).std(); return (w/sd).clip(-1,1).reindex(x.index)
H_=cap["Strait of Hormuz"]; red=cap["Bab el-Mandeb Strait"]+cap["Suez Canal"]; mal=cap["Malacca Strait"]; cape=cap["Cape of Good Hope"]
share=(cape.rolling(28).mean()/(cape+red).rolling(28).mean()); ds=share-share.shift(364); ds=ds[ds.index.dayofweek==6]
sig={"H1 Hormuz":-yoy(H_),"H2 Red Sea":-yoy(red),"H3 Malacca":yoy(mal),"H4 Cape share":(ds/ds.shift(1).expanding(26).std()).clip(-1,1).reindex(cap.index)}
q=H_.rolling(7).mean(); q=q/q.shift(364); st=[];c=0.
for v in release(q).values:
    if v==v: c=1. if v<.6 else (0. if v>.8 else c)
    st.append(c if v==v else np.nan)
S={k:release(v) for k,v in sig.items()}; S["H5 Hormuz event"]=pd.Series(st,r.index)
S["(ref) always long"]=pd.Series(1.,r.index).where(S["H1 Hormuz"].notna())
vol=r.ewm(span=40,min_periods=40).std()*np.sqrt(252)
def pnl(x):
    w=(x*(.10/vol).clip(upper=1.5)).fillna(0).shift(2).fillna(0); return w*r-w.diff().abs().fillna(0)*2/1e4-w.abs()*4/1e4/21,w
sr=lambda x:x.mean()/x.std()*np.sqrt(252) if x.std()>0 else np.nan
mdd=lambda x:((1+x).cumprod()/(1+x).cumprod().cummax()-1).min()
rng=np.random.default_rng(0); out=[]
for k,x in S.items():
    a=x.first_valid_index(); p,w=pnl(x); p=p[a:]; b=x[a:].fillna(0)
    t=sm.OLS(p,np.ones(len(p))).fit(cov_type="HAC",cov_kwds={"maxlags":20}).tvalues.iloc[0]
    rr=r[a:];ww=w[a:].values; nul=[]
    for _ in range(1000):
        z=np.roll(ww,int(rng.integers(60,len(ww)-60))); nul.append(sr(pd.Series(z*rr.values)))
    nul=np.array(nul); f=lambda y:sr(p[y[0]:y[1]])
    out.append(dict(test=k,start=a.date(),sharpe=sr(p),t=t,ret=p.mean()*252,maxdd=mdd(p),end100=100*(1+p).prod(),null=np.nanmean(nul<sr(pd.Series(ww*rr.values))),ex2026=sr(p[:"2025"]),to_mar24=f(("2020","2024-03-28")),y2026=100*((1+p["2026":]).prod()-1),avg_pos=w[a:].mean()))
print(pd.DataFrame(out).round(2).to_string(index=False))
print("\nWeekly predictive check: corr(signal at Wed, next 1w/4w return)")
for k in list(S)[:4]:
    lr=np.log1p(r); 
    for h in (5,20):
        fw=lr.rolling(h).sum().shift(-h-1); m=pd.concat([S[k],fw],axis=1).dropna(); m=m[m.index.dayofweek==2]; o=sm.OLS(m.iloc[:,1],sm.add_constant(m.iloc[:,0])).fit(cov_type="HAC",cov_kwds={"maxlags":max(1,h//5)}); print(f"  {k:12s} {h}d slope {100*o.params.iloc[1]:+.2f}% t={o.tvalues.iloc[1]:+.2f} n={len(m)}",end=";")
    print()
e=S["H5 Hormuz event"]; g=(e!=e.shift()).cumsum(); print("\nEVENTS (Hormuz <60%):")
for _,i in e.groupby(g).groups.items():
    if e[i[0]]==1:
        z=i[-1]; px=lambda t:sp.asof(t); en=r.index[min(r.index.get_loc(i[0])+1,len(r)-1)]; print(" enter",en.date(),round(px(en),2),"exit",z.date(),round(px(z),2))
print("\n2026 timeline: tankers/day, 7d avg vs year ago, spot, first usable date")
hn=n["Strait of Hormuz"]
for t in pd.date_range("2026-02-08","2026-04-26",freq="7D"): print(t.date(),"7d tankers",round(hn[:t].tail(7).mean(),1),"cap vs LY %.0f%%"%(100*q[t]),"usable",(t+pd.Timedelta(days=3)).date(),"WTI that close",sp.asof(t+pd.Timedelta(days=3)))
print("daily",hn["2026-02-24":"2026-03-10"].tolist())
print("latest",hn.tail(14).tolist(),"red sea 28d vs LY %.0f%%"%(100*red.tail(28).mean()/red.shift(364).tail(28).mean()),"cape %.0f%%"%(100*cape.tail(28).mean()/cape.shift(364).tail(28).mean()))
