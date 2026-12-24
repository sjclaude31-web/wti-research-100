"""Shared swarm 4 panel. Writes dev.pkl (<=2018); `--full` writes locked/full.pkl (only open4.py uses it).
P keys (date x market): ret, ret2 (zeros), cost, roll, cls (Series); COT: nc (non-commercial net/OI), hp (commercial net SHORT/OI), oi;
eia: DataFrame (date x series) of weekly levels. All CFTC/EIA values are stamped at the date they are usable (as-of + 6 days)."""
import os, sys, io, time, requests, numpy as np, pandas as pd
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H+"/../s3", H+"/../../desk"]
import data as D3, feed
A=H+"/../../data/alt"; os.makedirs(A,exist_ok=True); os.makedirs(H+"/locked",exist_ok=True)
# pysystemtrade name: (Yahoo ticker, CFTC contract codes)
M={"CRUDE_W":("CL=F",["067651"]),"HEATOIL":("HO=F",["022651"]),"GASOILINE":("RB=F",["111659","111651"]),"GAS_US":("NG=F",["023651"]),
   "GOLD":("GC=F",["088691"]),"SILVER":("SI=F",["084691"]),"COPPER":("HG=F",["085692"]),"PLAT":("PL=F",["076651"]),"PALLAD":("PA=F",["075651"]),
   "CORN":("ZC=F",["002602"]),"WHEAT":("ZW=F",["001602"]),"SOYBEAN":("ZS=F",["005602"]),"SOYMEAL":("ZM=F",["026603"]),"SOYOIL":("ZL=F",["007601"]),
   "REDWHEAT":("KE=F",["001612"]),"LIVECOW":("LE=F",["057642"]),"LEANHOG":("HE=F",["054642"]),"FEEDCOW":("GF=F",["061641"]),
   "COFFEE":("KC=F",["083731"]),"SUGAR11":("SB=F",["080732"]),"COTTON2":("CT=F",["033661"])}
EIA={"crude":"pet/hist_xls/WCESTUS1w","gasoline":"pet/hist_xls/WGTSTUS1w","distillate":"pet/hist_xls/WDISTUS1w",
     "cushing":"pet/hist_xls/W_EPC0_SAX_YCUOK_MBBLw","refinery_util":"pet/hist_xls/WPULEUS3w","production":"pet/hist_xls/WCRFPUS2w",
     "product_supplied":"pet/hist_xls/WRPUPUS2w","natgas":"ng/hist_xls/NW2_EPG0_SWO_R48_BCFw"}
def get(url,path,**kw):
    if not os.path.exists(path):
        r=requests.get(url,timeout=90,**kw); r.raise_for_status(); open(path,"wb").write(r.content); time.sleep(.3)
    return path
def cot(codes):
    q="cftc_contract_market_code in("+",".join(f"'{c}'" for c in codes)+")"
    f=get("https://publicreporting.cftc.gov/resource/6dca-aqww.json",f"{A}/cot_{codes[0]}.json",params={"$where":q,"$limit":50000,"$order":"report_date_as_yyyy_mm_dd"})
    d=pd.read_json(f); d.index=pd.to_datetime(d.report_date_as_yyyy_mm_dd)
    d=d.sort_values("open_interest_all"); d=d[~d.index.duplicated(keep="last")].sort_index()
    oi=d.open_interest_all.astype(float)
    o=pd.DataFrame({"nc":(d.noncomm_positions_long_all-d.noncomm_positions_short_all)/oi,"hp":(d.comm_positions_short_all-d.comm_positions_long_all)/oi,"oi":oi})
    for a,b in (("2013-09-24","2013-10-22"),("2018-12-18","2019-02-26"),("2025-09-23","2026-01-20")): o.loc[a:b]=np.nan   # shutdowns: published late
    o.index=o.index+pd.Timedelta(days=6); return o
def build(full):
    cfgP={k:D3.one(f"{D3.D}/uni/{k}.csv") for k in M}
    new=feed.clean_returns(pd.read_pickle(H+"/../../data/yahoo/daily.pkl")); cut=pd.Timestamp("2024-03-28")
    R={}; roll={}
    for k,(y,_) in M.items():
        o=cfgP[k].ret.replace([np.inf,-np.inf],np.nan); o=o.where(o.abs()<=.6); n=new[y]
        R[k]=pd.concat([o[:cut],n[n.index>cut]]); r2=pd.Series((n.index.month!=n.index.to_series().shift().dt.month).astype(float).values,n.index)
        roll[k]=pd.concat([cfgP[k].roll.astype(float)[:cut],r2[r2.index>cut]])
    R=pd.DataFrame(R).sort_index(); R=R[(R.index>="1986-07-01")&(R.index.dayofweek<5)]
    if not full: R=R[:"2018-12-31"]
    roll=pd.DataFrame(roll).reindex(R.index).fillna(0)
    spr=pd.read_csv(D3.D+"/cfg/spreadcosts.csv").set_index("Instrument").SpreadCost
    c=pd.Series({k:spr[k]/cfgP[k].price.loc["2016":"2018"].median() for k in M}).clip(upper=.01)+.5e-4
    cost=pd.DataFrame({k:c[k] for k in M},index=R.index).mul(np.select([R.index<"2000",R.index<"2006"],[4.,2.],1.),axis=0)
    def on(s): s=s[~s.index.duplicated()].sort_index(); return s.reindex(s.index.union(R.index)).ffill(limit=30).reindex(R.index)
    C={k:on(cot(v[1])) for k,v in M.items()}
    E={}
    for n,p in EIA.items():
        x=pd.read_excel(get(f"https://www.eia.gov/dnav/{p}.xls",f"{A}/eia_{n}.xls"),sheet_name="Data 1",skiprows=2)
        s=pd.Series(x.iloc[:,1].values.astype(float),pd.to_datetime(x.iloc[:,0])); s.index=s.index+pd.Timedelta(days=6); E[n]=s
    eia=pd.DataFrame({n:on(s) for n,s in E.items()})
    cls=pd.Series({k:("OilGas" if M[k][0] in ("CL=F","HO=F","RB=F","NG=F") else "Metals" if M[k][0] in ("GC=F","SI=F","HG=F","PL=F","PA=F") else "Ags") for k in M})
    return dict(ret=R,ret2=R*0,cost=cost,roll=roll,cls=cls,eia=eia,**{f:pd.DataFrame({k:C[k][f] for k in M}) for f in ("nc","hp","oi")})
if __name__=="__main__":
    full="--full" in sys.argv; P=build(full); pd.to_pickle(P,H+("/locked/full.pkl" if full else "/dev.pkl"))
    print(len(M),"markets",str(P["ret"].index[0].date()),str(P["ret"].index[-1].date()))
    print("first COT date",P["nc"].apply(lambda s:str(s.first_valid_index().date())).to_dict())
    print("first EIA date",P["eia"].apply(lambda s:str(s.first_valid_index())[:10]).to_dict())
