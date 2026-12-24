"""Build the panel for the Yahoo-tradeable markets from the pysystemtrade futures data. dev.pkl stops at 2018."""
import os, sys, numpy as np, pandas as pd; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, H + "/../data"]
import build_data as BD; from fetch_yahoo import Y
M = {"CL=F":"CRUDE_W_micro","BZ=F":"BRENT-LAST","HO=F":"HEATOIL","RB=F":"GASOILINE","NG=F":"GAS_US_mini","GC=F":"GOLD_micro","SI=F":"SILVER","HG=F":"COPPER-micro","PL=F":"PLAT","PA=F":"PALLAD",
 "ZC=F":"CORN_mini","ZW=F":"WHEAT_mini","ZS=F":"SOYBEAN_mini","ZM=F":"SOYMEAL","ZL=F":"SOYOIL","KE=F":"REDWHEAT","LE=F":"LIVECOW","HE=F":"LEANHOG","GF=F":"FEEDCOW","KC=F":"COFFEE","SB=F":"SUGAR11","CT=F":"COTTON2",
 "ES=F":"SP500_micro","NQ=F":"NASDAQ_micro","YM=F":"DOW","RTY=F":"RUSSELL","NKD=F":"NIKKEI","ZT=F":"US2","ZF=F":"US5","ZN=F":"US10","ZB=F":"US20",
 "6E=F":"EUR_micro","6J=F":"JPY_mini","6B=F":"GBP_micro","6A=F":"AUD_micro","6C=F":"CAD_micro","6S=F":"CHF_micro","6N=F":"NZD","6M=F":"MXP"}
def main():
    sp = pd.read_csv(H + "/../data/cfg/spreadcosts.csv").set_index("Instrument").SpreadCost; R, C, N = {}, {}, {}
    for y, k in M.items():
        if not os.path.exists(f"{H}/../data/uni/{k}.csv"): print("missing", y, k); continue
        x = BD.one("../uni/" + k); r = x.ret.astype(float).replace([np.inf, -np.inf], np.nan); bad = r.abs() > .5; r = r.mask(bad)
        R[y] = r[r.index >= "1989-01-01"]; C[y] = sp[k] / x.price.iloc[-756:].median() + 1e-4; N[y] = x.roll["2010":].sum() / max(1, len(x["2010":]) / 252); print(y, k, x.index[0].date(), f"cost {1e4*C[y]:.1f}bp rolls {N[y]:.1f} bad {int(bad.sum())}")
    ret = pd.DataFrame(R).sort_index(); ret = ret[(ret.index.dayofweek < 5) & (ret.notna().sum(axis=1) > 3)]; P = lambda r: dict(ret=r, cls=pd.Series({k: Y[k] for k in R}), cost=pd.Series(C), rolls=pd.Series(N))
    pd.to_pickle(P(ret[:"2018-12-31"]), H + "/lab_dev.pkl"); os.makedirs(H + "/locked", exist_ok=True); pd.to_pickle(P(ret), H + "/locked/lab_full.pkl"); print(ret[:"2018"].shape)
if __name__ == "__main__": main()
