"""Do Polymarket odds lead oil? Odds sampled at 19:00 UTC (before the CME settlement); oil = the CLG27 contract (no roll jumps).
Same day: change in odds vs oil return over the same day. Next day: change in odds vs the FOLLOWING day's return."""
import os, time, requests, numpy as np, pandas as pd, yfinance as yf
H = os.path.dirname(os.path.abspath(__file__))
def history(token):
    """Hourly odds since June 2026, in the 15-day windows the API allows."""
    out={}; lo=int(pd.Timestamp("2026-06-01",tz="UTC").timestamp()); now=int(time.time())
    while lo<now:
        hi=min(lo+86400*15,now)
        r=requests.get("https://data-api.polymarket.com/v2/prices-history",params=dict(token_id=token,start=lo,end=hi,bucket_seconds=3600,limit=10000),timeout=90)
        r.raise_for_status()
        for x in r.json().get("data") or []: out[pd.Timestamp(x["timestamp"],unit="s")]=x["price"]
        lo=hi; time.sleep(.15)
    return pd.Series(out,dtype=float).sort_index()
def daily(s):  # last price at or before 19:00 UTC
    if s.empty: return s
    x = s.copy(); x.index = x.index - pd.Timedelta(hours=19, seconds=1)
    d = x.resample("D").last(); d.index = d.index + pd.Timedelta(days=1); return d
if __name__ == "__main__":
    q = pd.read_csv(H + "/odds.csv", dtype={"token": str}); q = q[q.date == q.date.max()]
    oil = yf.Ticker("CLG27.NYM").history(period="1y", auto_adjust=False).Close; oil.index = oil.index.tz_localize(None).normalize()
    ret = oil.pct_change().dropna(); ret = ret[ret.index < pd.Timestamp.now().normalize()]
    rows, signed = [], {}
    for r in q.itertuples():
        h = history(r.token); raw = daily(h).dropna(); d = raw.reindex(ret.index, method="ffill"); ch = d.diff()
        print(r.question, "| history", str(h.index.min())[:10], str(h.index.max())[:10], "days with a price", len(raw), flush=True)
        j = pd.DataFrame({"ch": ch, "now": ret, "next": ret.shift(-1), "prev": ret.shift(1)}).dropna()
        if len(j) < 30 or j.ch.std() == 0: rows.append(dict(question=r.question, days=len(j))); continue
        rows.append(dict(question=r.question, days=len(j), same_day=j.ch.corr(j.now), next_day=j.ch.corr(j["next"]), oil_first=j.ch.corr(j.prev),
                         noise_band=2 / len(j) ** .5))
        if r.effect in ("raises", "lowers"): signed[r.question] = (ch / ch.std()) * (1 if r.effect == "raises" else -1)
    out = pd.DataFrame(rows); print(out.round(2).to_string(index=False))
    idx = pd.DataFrame(signed).mean(axis=1); j = pd.DataFrame({"i": idx, "now": ret, "next": ret.shift(-1), "prev": ret.shift(1)}).dropna()
    j = j[pd.DataFrame(signed).reindex(j.index).notna().sum(axis=1) >= 3]
    if len(j) > 20: print(f"COMBINED supply-risk change: days {len(j)} same day {j.i.corr(j.now):.2f} next day {j.i.corr(j['next']):.2f} oil first {j.i.corr(j.prev):.2f} noise band {2/len(j)**.5:.2f}")
    out.to_csv(H + "/leadlag.csv", index=False)
