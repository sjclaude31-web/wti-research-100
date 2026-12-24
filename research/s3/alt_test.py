"""One run of ALT_PREREG.md. Needs data/alt/{cot_wti.json,stocks.xls} and data/yahoo/daily.pkl."""
import sys, numpy as np, pandas as pd
import lab, data
sys.path.insert(0, lab.H + "/../../desk"); import feed
A = lab.H + "/../../data/alt"
# returns
P = data.build(None); old = P["ret"]["CRUDE_W"]
new = feed.clean_returns(pd.read_pickle(lab.H + "/../../data/yahoo/daily.pkl"))["CL=F"]
cut = pd.Timestamp("2024-03-28")
r = pd.concat([old[:cut], new[new.index > cut]]).dropna(); r = r[r.index >= "1986-07-01"]
roll = pd.concat([P["roll"]["CRUDE_W"][:cut], pd.Series((new.index.month != new.index.to_series().shift().dt.month).astype(float).values, new.index)[cut:].iloc[1:]]).reindex(r.index).fillna(0)
cost = pd.Series(np.select([r.index < "2000", r.index < "2006"], [4., 2.], 1.), r.index) * 2e-4
Q = {"ret": r.to_frame("CL"), "ret2": (r * 0).to_frame("CL"), "cost": cost.to_frame("CL"), "roll": roll.to_frame("CL")}
def on_days(s): s = s[~s.index.duplicated()].sort_index(); return s.reindex(s.index.union(r.index)).ffill(limit=25).reindex(r.index)
# inventories
s = pd.read_excel(A + "/stocks.xls", sheet_name="Data 1", skiprows=2); s = pd.Series(s.iloc[:, 1].values.astype(float), pd.to_datetime(s.iloc[:, 0]))
wk = s.index.isocalendar().week.astype(int).clip(upper=52).values
def prior5(x): return x.groupby(wk).transform(lambda g: g.shift().rolling(5).mean())
ch = s.diff(); sur = ch - prior5(ch); z1 = sur / sur.rolling(156, min_periods=52).std()
lev = s / prior5(s) - 1; z2 = lev / lev.rolling(520, min_periods=156).std()
lag = pd.Timedelta(days=6)
def stamp(x): x = x.copy(); x.index = x.index + lag; return on_days(x.dropna())
# positioning
d = pd.read_json(A + "/cot_wti.json"); d.index = pd.to_datetime(d.report_date_as_yyyy_mm_dd); d = d.sort_index()
oi = d.open_interest_all.astype(float); nc = (d.noncomm_positions_long_all - d.noncomm_positions_short_all) / oi
hp = (d.comm_positions_short_all - d.comm_positions_long_all) / oi
flow = nc.diff(); z3 = flow / flow.rolling(52, min_periods=26).std()
z4 = (nc - nc.rolling(156, min_periods=52).mean()) / nc.rolling(156, min_periods=52).std()
z5 = np.sign(hp.rolling(52, min_periods=26).mean())
late = pd.Series(False, d.index)
for a, b in (("2013-09-24", "2013-10-22"), ("2018-12-18", "2019-02-26"), ("2025-09-23", "2026-01-20")): late[a:b] = True
half = lambda z: -z.clip(-2, 2) / 2
sig = {"inv_surprise": stamp(half(z1)), "inv_level": stamp(half(z2)), "cot_flow": stamp(half(z3).mask(late, 0)),
       "cot_crowding": stamp(half(z4).mask(late, 0)), "hedge_pressure": stamp(z5.mask(late, 0))}
sig["COMPOSITE"] = sum(v.fillna(0) for v in sig.values()) / 5
sig["always long (ref)"] = pd.Series(1.0, r.index)
periods = [("dev 1990-2018", "1990-01-01", "2018-12-31"), ("A 2019-Mar24", "2019-01-01", "2024-03-28"), ("B Apr24-Dec26", "2024-03-29", "2026-12-31"), ("A+B", "2019-01-01", "2026-12-31")]
for name, f in sig.items():
    w = lab.book(f.to_frame("CL"), Q); x = lab.pnl(w, Q)
    print(f"{name:18s}", " | ".join(f"{p}: SR {lab.sr(x[a:b]):5.2f} DD {lab.maxdd(x[a:b]):4.0%}" for p, a, b in periods))
    if name == "COMPOSITE":
        a, b = "2019-01-01", "2026-12-31"; n = lab.null_pct(w, Q, "out", a, b, n=3000); S, D, S0 = lab.sr(x[a:b]), lab.maxdd(x[a:b]), lab.sr(x["1990":"2018"])
        verdict = (f"A+B beats random timing {n:.1%} | 2x cost SR {lab.sr(lab.pnl(w, Q, cost_mult=2)[a:b]):.2f} | extra day SR {lab.sr(lab.pnl(w, Q, lag=3)[a:b]):.2f} | $100 -> {100*(1+x[a:b]).prod():.0f}\n"
                   f"by year {(1+x[a:b]).groupby(x[a:b].index.year).prod().sub(1).round(3).to_dict()}\n"
                   f"PREREG VERDICT: {'PASS' if S >= .5 and n >= .95 and D >= -.20 and S0 > 0 else 'FAIL'}  (latest signal {f.iloc[-1]:+.2f} on {r.index[-1].date()})")
print(verdict)
