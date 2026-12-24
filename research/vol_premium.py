"""One-shot test of VOL_PREREG.md."""
import os, sys, numpy as np, pandas as pd, yfinance as yf, statsmodels.api as sm
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, H + "/../desk"]
import build_data as BD, feed, lab
d = yf.download(["^VIX", "^VIX3M", "^OVX", "VIXY", "SPY"], start="2004-01-01", auto_adjust=True, progress=False)["Close"]; d.index = pd.DatetimeIndex(d.index).tz_localize(None)
d = d[(d.index.dayofweek < 5) & (d.index <= "2026-12-23")]; print("coverage", {k: (str(d[k].first_valid_index().date()), str(d[k].last_valid_index().date())) for k in d})
idx = d["SPY"].dropna().index; d = d.reindex(idx); spy = d["SPY"].pct_change()
fut = BD.one("../uni/VIX_mini").ret.astype(float).reindex(idx); etf = d["VIXY"].pct_change(fill_method=None); cut = "2024-03-28"
o = pd.concat([fut, etf], axis=1)["2011-06":cut].dropna(); print("VIX future vs VIXY daily corr %.3f, days %d, future missing days since 2006 %d" % (o.corr().iloc[0, 1], len(o), fut["2006-06":cut].isna().sum()))
v = pd.concat([fut[:cut], etf[pd.Timestamp(cut) + pd.Timedelta(days=1):]]).fillna(0)
# V1
con = (d["^VIX"] < d["^VIX3M"]).where(d["^VIX"].notna() & d["^VIX3M"].notna()); vv = v.rolling(60, min_periods=40).std() * 252**.5
w1 = -1. * (con == 1).astype(float) * np.minimum(.10 / vv, .15).fillna(0); h1 = w1.shift(2).fillna(0); assert (w1 <= 0).all() and (w1[con != 1] == 0).all(); e = idx > cut
x1 = h1 * v - h1.diff().abs().fillna(0) * .002 - h1.abs() * (24 * .002 / 252) - h1.abs() * e * .03 / 252
# V2: one 21-day variance sale at a time, marked daily by accrual
cl = feed.clean_returns(pd.read_pickle(H + "/../data/yahoo/daily.pkl"), now=pd.Timestamp("2026-12-24 12:00", tz="America/New_York"))["CL=F"].reindex(idx).fillna(0); ovx = d["^OVX"]; rv = (cl**2).rolling(21).mean()**.5 * 252**.5 * 100
x2 = pd.Series(0., idx); s = idx.get_loc(ovx.first_valid_index()) + 1; past = []; sales = []
for t in range(max(s, 25), len(idx) - 1, 21):
    K, last = ovx.iloc[t-1], rv.iloc[t-1]
    if not (K > last): continue                              # signal at close t-1, sold at close t at that day's OVX
    K = ovx.iloc[t]; r2 = (cl.iloc[t+1:t+22] * 100)**2 * 252; n = len(r2)
    if not K > 0 or n < 5: continue
    acc = ((K**2 - r2) / (2 * K) / 21); tot = acc.cumsum().clip(lower=(K**2 - (2.5 * K)**2) / (2 * K)); u = tot.diff().fillna(tot.iloc[0]); u.iloc[0] -= 2
    q = min(.0025, .10 / (np.std(past[-12:]) * 12**.5)) if len(past) >= 12 else .0025 / 2
    x2.iloc[t+1:t+1+n] += q * u.values; past.append(u.sum()); sales.append((idx[t], K, float(u.sum())))
s1, s2 = (x.rolling(252, min_periods=120).std().shift(2) * 252**.5 for x in (x1, x2)); x3 = .5 * x1 * (.10 / s1).clip(upper=1.5).fillna(1) + .5 * x2 * (.10 / s2).clip(upper=1.5).fillna(1)
sales = pd.DataFrame(sales, columns=["d", "K", "pnl"]).set_index("d")
for nm, x, a0 in (("V1 stock vol", x1, "2006-09-01"), ("V2 crude vol", x2, "2007-07-01"), ("V3 both", x3, "2008-01-01")):
    print("\n" + nm)
    for lab_, a, b in (("to 2018", a0, "2018-12-31"), ("2019-Mar24", "2019-01-01", cut), ("SEALED", "2024-04-01", "2026-12-23")):
        z = x[a:b]; m = (1 + z).resample("ME").prod() - 1; f = sm.OLS(z, sm.add_constant(spy[a:b].fillna(0))).fit(cov_type="HAC", cov_kwds={"maxlags": 21}); act = m[m != 0]
        print(f"  {lab_:11s} SR {lab.sharpe(z):5.2f} ret {z.mean()*252:6.1%} vol {z.std()*252**.5:5.1%} maxdd {lab.maxdd(z):6.1%} months won {(act>0).mean():4.0%} worst day {z.min():6.1%} month {m.min():6.1%} end100 {100*(1+z).prod():5.0f} | alpha {f.params.iloc[0]*252:5.1%} t {f.tvalues.iloc[0]:4.1f} beta {f.params.iloc[1]:.2f}" + (f" | sales {len(sales[a:b])} won {(sales[a:b].pnl>0).mean():.0%}" if nm[1] == "2" else ""))
print("V1 days short %.0f%%, average size %.1f%%" % (100*(h1<0).mean(), -100*h1[h1<0].mean())); [print(k, "V1 %.1f%% V2 %.1f%%" % tuple(100*((1+x[k]).prod()-1) for x in (x1,x2))) for k in ("2008-09","2018-02","2020-03","2020-04","2024-08","2025-04","2026-03")]
print("\nby year V3", ((1 + x3["2019":]).groupby(x3["2019":].index.year).prod() - 1).round(3).to_dict()); pd.DataFrame(dict(V1=x1, V2=x2, V3=x3, spy=spy)).to_csv(H + "/vol_returns.csv")
