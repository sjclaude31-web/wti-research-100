"""Daily front-month futures from Yahoo. Prints coverage only, never performance: Apr 2024 onward is the sealed test period."""
import os, sys, pandas as pd, yfinance as yf
H = os.path.dirname(os.path.abspath(__file__)); os.makedirs(H + "/yahoo", exist_ok=True)
Y = {"CL=F":"Oil","BZ=F":"Oil","HO=F":"Oil","RB=F":"Oil","NG=F":"Oil","GC=F":"Metals","SI=F":"Metals","HG=F":"Metals","PL=F":"Metals","PA=F":"Metals",
     "ZC=F":"Ags","ZW=F":"Ags","ZS=F":"Ags","ZM=F":"Ags","ZL=F":"Ags","KE=F":"Ags","LE=F":"Ags","HE=F":"Ags","GF=F":"Ags","KC=F":"Ags","SB=F":"Ags","CT=F":"Ags",
     "ES=F":"Equity","NQ=F":"Equity","YM=F":"Equity","RTY=F":"Equity","NKD=F":"Equity","ZT=F":"Bond","ZF=F":"Bond","ZN=F":"Bond","ZB=F":"Bond",
     "6E=F":"FX","6J=F":"FX","6B=F":"FX","6A=F":"FX","6C=F":"FX","6S=F":"FX","6N=F":"FX","6M=F":"FX"}
if __name__ == "__main__":
    d = yf.download(list(Y), start="2000-01-01", auto_adjust=False, progress=False, threads=8)
    d.to_pickle(H + "/yahoo/daily.pkl"); c = d["Close"]
    for k in Y:
        s = c[k].dropna() if k in c else pd.Series(dtype=float)
        print(k, len(s), *(str(x.date()) for x in (s.index[0], s.index[-1])) if len(s) else ("NONE", ""), "days since Apr-24:", len(s["2024-04":]))
