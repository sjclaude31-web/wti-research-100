import os,requests,pandas as pd
from concurrent.futures import ThreadPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); B="https://raw.githubusercontent.com/pst-group/pysystemtrade/master/data/futures/"
os.makedirs(H+"/cfg",exist_ok=True); os.makedirs(H+"/uni",exist_ok=True)
for f in ("instrumentconfig","spreadcosts"): open(f"{H}/cfg/{f}.csv","wb").write(requests.get(B+f"csvconfig/{f}.csv",timeout=60).content)
c=pd.read_csv(H+"/cfg/instrumentconfig.csv"); c=c[c.AssetClass.isin(["Equity","FX","Bond","Ags","Metals","OilGas","STIR","Vol","Sector"])]
def get(k):
    r=requests.get(B+f"multiple_prices_csv/{k}.csv",timeout=90)
    if r.status_code==200: open(f"{H}/uni/{k}.csv","wb").write(r.content); return 1
    return 0
with ThreadPoolExecutor(12) as ex: print("files",sum(ex.map(get,c.Instrument)),"of",len(c))
