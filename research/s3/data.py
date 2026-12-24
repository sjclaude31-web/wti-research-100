"""Commodity futures panel with BOTH curve points: front (held) and next contract. Writes dev.pkl (<=2018) only.
`python data.py --full` writes locked/full.pkl, used once by open_holdout.py."""
import os, sys, glob, numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
H=os.path.dirname(os.path.abspath(__file__)); D=H+"/../../data"; DEV_END="2018-12-31"
def months(c): c=c//100; return (c//100)*12+c%100
def one(path):
    d=pd.read_csv(path,parse_dates=["DATETIME"]).dropna(subset=["PRICE"]); d=d[d.DATETIME.dt.dayofweek<5]
    day=d.DATETIME.dt.normalize(); n=day.groupby(day).transform("size"); d=d[~((d.DATETIME.dt.hour==23)&(n>1))]
    g=d.groupby(d.DATETIME.dt.normalize()); x=g.tail(1); x.index=x.DATETIME.dt.normalize(); L=g.last()
    for a in ("CARRY","FORWARD"): x[a]=x[a].fillna(L[a].where(L[a+"_CONTRACT"]==x[a+"_CONTRACT"]))
    roll=x.PRICE_CONTRACT!=x.PRICE_CONTRACT.shift()
    ok=(x.FORWARD_CONTRACT.shift()==x.PRICE_CONTRACT)&x.FORWARD.shift().notna()
    prev=x.PRICE.shift().where(~roll, x.FORWARD.shift().where(ok)); ret=x.PRICE/prev-1
    # next-contract return, same contract on both days (held or carry column may supply yesterday's price)
    fp=x.FORWARD.shift().where(x.FORWARD_CONTRACT==x.FORWARD_CONTRACT.shift())
    fp=fp.fillna(x.CARRY.shift().where(x.FORWARD_CONTRACT==x.CARRY_CONTRACT.shift()))
    ret2=x.FORWARD/fp-1
    m=months(x.PRICE_CONTRACT.astype(float))-months(x.CARRY_CONTRACT.astype(float))
    near=x.CARRY.where(m>0,x.PRICE); far=x.PRICE.where(m>0,x.CARRY)
    carry=((near/far-1)/m.abs()*12).where(m!=0)
    gap=months(x.FORWARD_CONTRACT.astype(float))-months(x.PRICE_CONTRACT.astype(float))
    return pd.DataFrame({"ret":ret,"ret2":ret2,"price":x.PRICE,"price2":x.FORWARD,"carry":carry,"gap":gap,"roll":roll.astype(int)})
def build(end):
    cfg=pd.read_csv(D+"/cfg/instrumentconfig.csv").set_index("Instrument"); spr=pd.read_csv(D+"/cfg/spreadcosts.csv").set_index("Instrument").SpreadCost
    P={}
    for f in sorted(glob.glob(D+"/uni/*.csv")):
        k=os.path.basename(f)[:-4]
        if k not in cfg.index or cfg.AssetClass[k] not in ("Ags","Metals","OilGas") or k not in spr.index or "mini" in k or "micro" in k or k in ("BBCOMM","GICS","COTTON","CRUDE_ICE"): continue
        try: x=one(f).replace([np.inf,-np.inf],np.nan)
        except Exception as e: print("skip",k,e); continue
        P[k]=x[x.index>="1986-07-01"]
    # universe filter uses <=2018 only, so the holdout cannot change which markets are in
    keep=[]
    for k,x in P.items():
        d=x[x.index<=DEV_END]
        if len(d)<1260 or (d.price<=0).any() or d.ret.abs().max()>.6: continue
        if (spr[k]/d.price.iloc[-756:].median()+.5e-4)/(d.ret.std()*16)>=.01: continue
        keep.append(k)
    R=pd.DataFrame({k:P[k].ret for k in keep}); C=R.loc["2009":DEV_END].rolling(3,min_periods=1).sum().corr(min_periods=250); ok=[]
    for k in sorted(keep,key=lambda k:-len(P[k].loc[:DEV_END])):
        if not any(C.loc[k,j]>.97 for j in ok): ok.append(k)
    p=pd.concat({k:P[k] for k in ok},axis=1).swaplevel(axis=1).sort_index(axis=1).sort_index().loc[:end]
    out={f:p[f].astype(float) for f in ("ret","ret2","price","price2","carry","gap","roll")}
    for f in ("ret","ret2"): out[f]=out[f].where(out[f].abs()<=.6)
    out["cost"]=(pd.DataFrame({k:spr[k]/out["price"][k].ffill().abs() for k in ok}).clip(upper=.01)+.5e-4).mul(np.select([p.index<"2000",p.index<"2006"],[4.,2.],1.),axis=0)
    out["cls"]=cfg.AssetClass[ok]
    return out
if __name__=="__main__":
    full="--full" in sys.argv; os.makedirs(H+"/locked",exist_ok=True)
    P=build(None if full else DEV_END); pd.to_pickle(P,H+("/locked/full.pkl" if full else "/dev.pkl"))
    print(len(P["ret"].columns),"markets",str(P["ret"].index[0].date()),str(P["ret"].index[-1].date()),P["cls"].value_counts().to_dict())
    print(list(P["ret"].columns)); print("oil:",list(P["cls"][P["cls"]=="OilGas"].index))
