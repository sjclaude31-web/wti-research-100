from stress import *; import json
p=load("locked/full.pkl"); a="2019-01-01"; r,o=run(p,start=a)
for k,v in o.items(): print(f"{k:42s}"," ".join(f"{x}={y:.3f}" for x,y in v.items()))
W=S.signal(p); print("null holdout", null_pct(W.loc[a:],p.loc[a:],500))
import statsmodels.api as sm
X=sm.add_constant(p["ret"][["SP","CL"]].loc[a:].fillna(0)); f=sm.OLS(r.loc[X.index],X).fit(cov_type="HAC",cov_kwds={"maxlags":10}); print("alpha ann %.3f t %.2f"%(f.params["const"]*252,f.tvalues["const"]))
print(((1+r).groupby(r.index.year).prod()-1).round(3).to_dict())
for c in ("CL","SP"): x=p["ret"][c].loc[a:].fillna(0); print("buyhold",c,"SR %.2f dd %.1f%% end %.0f"%(sr(x),100*mdd(x),100*(1+x).prod()))
for n,(s,e) in {"COVID crash":("2020-02-15","2020-04-30"),"Neg price Apr20":("2020-04-13","2020-04-30"),"Ukraine":("2022-02-15","2022-06-10"),"H2 22 unwind":("2022-06-10","2022-12-31"),"2023-24":("2023-01-01","2024-03-28")}.items():
    x=r[s:e]; b=p["ret"]["CL"][s:e].fillna(0); print(f"{n:16s} strat {(1+x).prod()-1:+.1%} dd {mdd(x):.1%} WTI {(1+b).prod()-1:+.1%}")
R=pnl(W,p)[0]["1987-07-01":]; m=metrics(R,p); print("FULL",{k:round(v,3) for k,v in m.items()})
X=sm.add_constant(p["ret"][["SP","CL"]].loc[R.index].fillna(0)); f=sm.OLS(R,X).fit(cov_type="HAC",cov_kwds={"maxlags":10}); print("full alpha ann %.3f t %.2f"%(f.params["const"]*252,f.tvalues["const"]))
print("boot 5y full",boot(R,5)); t=S.trades(p,W); t.to_csv("trades.csv",index=False)
h=t[pd.to_datetime(t.entry_date)>=a]; pd.set_option("display.width",250); print(len(t),len(h),"holdout win",(h.pnl_pct_equity>0).mean(),"sum",h.pnl_pct_equity.sum(),"avgW",h.pnl_pct_equity[h.pnl_pct_equity>0].mean(),"avgL",h.pnl_pct_equity[h.pnl_pct_equity<=0].mean())
print(h.sort_values("pnl_pct_equity").iloc[[0,1,2,-3,-2,-1]][["market","side","entry_date","entry_px","exit_date","exit_px","days","pnl_pct_equity"]].to_string())
c=pd.DataFrame({k:pnl(W[[k]],p)[0].loc[a:].sum() for k in W},index=["contrib"]); print(c.round(3).to_string())
pd.DataFrame({"strategy":(1+R).cumprod()*100,"wti":(1+p["ret"]["CL"].loc[R.index].fillna(0)).cumprod()*100}).to_csv("equity.csv")
print("OPEN BOOK",W.iloc[-1].round(3).to_dict())
