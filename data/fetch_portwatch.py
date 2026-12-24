import requests,pandas as pd,sys,os
U="https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0"
s=requests.Session(); m=s.get(U,params={"f":"json"},timeout=60).json()
print([(f["name"],f["type"][13:]) for f in m["fields"]],m.get("maxRecordCount"))
rows=[];o=0
while True:
    j=s.get(U+"/query",params=dict(where="1=1",outFields="*",f="json",orderByFields="ObjectId",resultOffset=o,resultRecordCount=1000,returnGeometry="false"),timeout=90).json()
    if "error" in j: sys.exit(j)
    f=j["features"]; rows+=[x["attributes"] for x in f]; o+=len(f)
    if not f or (len(f)<1000 and not j.get("exceededTransferLimit")): break
os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)),"portwatch"),exist_ok=True); d=pd.DataFrame(rows); d.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)),"portwatch/chokepoints.csv"),index=False); print(d.shape)
