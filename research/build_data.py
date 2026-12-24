"""Raw contract prices -> clean daily panel. Splits dev (<=2018) from locked holdout (2019+)."""
import os, pandas as pd, numpy as np
H=os.path.dirname(os.path.abspath(__file__)); os.makedirs(os.path.join(H,"locked"),exist_ok=True); RAW=os.path.join(H,"..","data","pst")
SRC={"CL":"CRUDE_W_mini","CLD":"CRUDE_W","HO":"HEATOIL","RB":"GASOILINE","GO":"GASOIL","NG":"GAS_US_mini","SP":"SP500"}
def mdiff(a,b): # months from contract a to b (YYYYMM00)
    a=(a//100).astype(float); b=(b//100).astype(float)
    return (b//100-a//100)*12+(b%100-a%100)
def one(f):
    d=pd.read_csv(os.path.join(RAW,f+".csv"),parse_dates=["DATETIME"]).dropna(subset=["PRICE"])
    d=d[d.DATETIME.dt.dayofweek<5]; day=d.DATETIME.dt.normalize()
    # red-team fix 1: on days with intraday bars the 23:00 row is the PREVIOUS day's settle
    n=day.groupby(day).transform("size"); d=d[~((d.DATETIME.dt.hour==23)&(n>1))]; g=d.groupby(d.DATETIME.dt.normalize())
    # red-team fix 7: one coherent row per day; carry/forward fall back only to same-day same-contract values
    x=g.tail(1).set_index(g.tail(1).DATETIME.dt.normalize()); L=g.last()
    for a in ("CARRY","FORWARD"): x[a]=x[a].fillna(L[a].where(L[a+"_CONTRACT"]==x[a+"_CONTRACT"]))
    roll=x.PRICE_CONTRACT!=x.PRICE_CONTRACT.shift()
    ok=(x.FORWARD_CONTRACT.shift()==x.PRICE_CONTRACT)&x.FORWARD.shift().notna()
    prev=x.PRICE.shift().where(~roll, x.FORWARD.shift().where(ok))   # same-contract return, always
    ret=(x.PRICE/prev-1).fillna(0)
    m=mdiff(x.CARRY_CONTRACT,x.PRICE_CONTRACT)          # >0: carry contract is nearer
    near=x.CARRY.where(m>0,x.PRICE); far=x.PRICE.where(m>0,x.CARRY)
    carry=((near/far-1)/m.abs()*12).where(m!=0)          # annualised, + = backwardation
    return pd.DataFrame({"ret":ret,"price":x.PRICE,"carry":carry,"roll":roll.astype(int),"contract":x.PRICE_CONTRACT})
if __name__=="__main__":
  P={k:one(v) for k,v in SRC.items()}
  panel=pd.concat(P,axis=1).swaplevel(axis=1).sort_index(axis=1)
  panel=panel[panel.index>="1986-07-01"]
  panel[panel.index<="2018-12-31"].to_pickle(os.path.join(H,"dev.pkl"))
  panel.to_pickle(os.path.join(H,"locked","full.pkl"))
  for a,b in (("2013","2018"),("2019","2024")): print(a,b,"data-quality check, corr with CL:",panel["ret"].loc[a:b].corr()["CL"].round(2).to_dict())
