from stress import *; p=load()
evaluate(S.signal(p),p,"final_v2_datafix",author="lead",null=True)
evaluate(S.signal(p,dd=False),p,"final_v2_no_dd",author="lead")
r,o=run(p,start="1987-07-01")
for k,v in o.items(): print(f"{k:42s}"," ".join(f"{a}={b:.3f}" for a,b in v.items()))
print("PARAM GRID (perturbation, not selection)")
g=[]
for e in (.25,.5,.75,1.0):
    for wt in (.3,.5,.7):
        m=evaluate(S.signal(p,entry=e,wt=wt),p,f"perturb",author="lead",log=False,verbose=False); g.append((e,wt,m["sharpe"],m["max_dd"]))
print(pd.DataFrame(g,columns=["entry","trend_wt","sharpe","dd"]).round(2).to_string())
T=pd.read_json("trials.jsonl",lines=True); print("trials",len(T),"sd of trial SR",T.sharpe.std())
print("DSR",dsr(r,len(T),T.sharpe.std()))
print("boot5y",boot(r,5)); 
for n,(a,b) in {"Gulf War 90-91":("1990-08","1991-03"),"Asia/98 glut":("1997-10","1998-12"),"9/11":("2001-09","2001-12"),"2008 spike":("2008-01","2008-07"),"2008 crash":("2008-08","2009-02"),"Shale crash":("2014-07","2016-02"),"Q4 2018":("2018-10","2018-12")}.items():
    x=r[a:b]; b_=p["ret"]["CL"][a:b].fillna(0); print(f"{n:16s} strat {(1+x).prod()-1:+.1%} dd {mdd(x):.1%}  WTI {(1+b_).prod()-1:+.1%}")
t=S.trades(p); print(len(t),"trades","win",(t.pnl_pct_equity>0).mean(),"avgW",t.pnl_pct_equity[t.pnl_pct_equity>0].mean(),"avgL",t.pnl_pct_equity[t.pnl_pct_equity<0].mean(),"days",t.days.median()); print(t.tail(5).to_string())
# causality
W=S.signal(p); W2=S.signal(p.loc[:"2010-06-30"]); print("causal diff",(W.loc[:"2010-06-30"]-W2).abs().max().max())
