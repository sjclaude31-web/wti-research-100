"""Forward paper test of the frozen carry+trend rule. Simulated only: this file never places orders. See README.md."""
import os, sys, time, logging, warnings
from functools import lru_cache
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(H))
sys.path[:0] = [os.path.join(ROOT, "desk"), os.path.dirname(H), os.path.join(os.path.dirname(H), "ideas")]
import feed as F
import quant as q
import strategy as S

LEDGER, PERF, CACHE = os.path.join(H, "ledger.csv"), os.path.join(H, "performance.csv"), os.path.join(ROOT, "data", "forward")
ALL, QM, G = F.ALL, F.Q, F.G
CODE = "FGHJKMNQUVXZ"
# root: (suffix, class, liquid months, cost bp per side ex 0.5bp [dataset spread / price], seasonal, expiry rule or None=feed's)
M = {
 "CL":("NYM","OilGas",ALL,2.27,0,None), "BZ":("NYM","OilGas",ALL,1.81,0,None), "NG":("NYM","OilGas",ALL,3.73,1,None),
 "HO":("NYM","OilGas",ALL,2.05,1,None), "RB":("NYM","OilGas",ALL,1.67,1,None),
 "GC":("CMX","Metals",(2,4,6,8,10,12),.76,0,None), "SI":("CMX","Metals",G,2.40,0,None), "HG":("CMX","Metals",G,2.61,0,None),
 "PL":("NYM","Metals",(1,4,7,10),2.44,0,None), "PA":("NYM","Metals",QM,6.50,0,None),
 "ZC":("CBT","Ags",G,3.84,1,None), "ZW":("CBT","Ags",G,6.13,1,None), "KE":("CBT","Ags",G,3.48,1,None),
 "ZO":("CBT","Ags",G,20.42,1,("pre15",0)), "ZR":("CBT","Ags",(1,3,5,7,9,11),10.94,1,("pre15",0)),
 "ZS":("CBT","Ags",(1,3,5,7,8,9,11),1.73,1,None), "ZM":("CBT","Ags",(1,3,5,7,8,9,10,12),1.79,1,None),
 "ZL":("CBT","Ags",(1,3,5,7,8,9,10,12),4.64,1,None), "LE":("CME","Ags",(2,4,6,8,10,12),2.08,1,None),
 "HE":("CME","Ags",(2,4,5,6,7,8,10,12),2.46,1,None), "GF":("CME","Ags",(1,3,4,5,8,9,10,11),2.74,1,None),
 "KC":("NYB","Ags",G,7.38,1,None), "SB":("NYB","Ags",(3,5,7,10),3.42,1,None), "CT":("NYB","Ags",(3,5,7,10,12),6.01,1,None),
 "CC":("NYB","Ags",G,17.22,1,("eom",11)), "DC":("CME","Ags",ALL,15.73,1,("eom",0)), "CSC":("CME","Ags",ALL,12.87,1,("eom",0)),
 "ES":("CME","Equity",QM,.53,0,None), "NQ":("CME","Equity",QM,.55,0,None), "YM":("CBT","Equity",QM,.35,0,None),
 "ZT":("CBT","Bond",QM,.18,0,None), "ZF":("CBT","Bond",QM,.33,0,None), "ZN":("CBT","Bond",QM,.64,0,None),
 "ZB":("CBT","Bond",QM,1.05,0,None), "UB":("CBT","Bond",QM,.98,0,("eom",7)), "ZQ":("CBT","Bond",ALL,.30,0,("eom",0)),
 "6A":("CME","FX",QM,.79,0,None), "6B":("CME","FX",QM,.71,0,None), "6C":("CME","FX",QM,.39,0,None),
 "6E":("CME","FX",QM,.54,0,None), "6J":("CME","FX",QM,1.33,0,None), "6S":("CME","FX",QM,.57,0,None),
 "6N":("CME","FX",QM,.41,0,None), "6M":("CME","FX",QM,1.04,0,None), "6L":("CME","FX",ALL,1.16,0,("eopm",0)),
 "6Z":("CME","FX",QM,1.93,0,("wed3",2)), "DX":("NYB","FX",QM,.28,0,("wed3",2)),
}
CONT = {k: f"{k}=F" for k in M}; CONT["DX"] = "DX-Y.NYB"
for k, v in M.items():
    if v[5]: F.ROLL[k] = (v[2], *v[5])
F.Y = {CONT[k]: M[k][1] for k in M}                       # fetch only this universe (in-process override)
LOWQ = {t[:-2] for t in F.EXCLUDE}
LCOLS = "run_utc asof market cls contract far price far_price carry_raw carry vol trend forecast state dd_scale weight status feed low_quality_feed".split()
PCOLS = "date gross cost net undelev equity drawdown n_positions n_missing ledger_asof".split()

def cost_rate(m): return min(M[m][3] / 1e4, .01) + .5e-4
def sym(m, y, mo): return f"{m}{CODE[mo-1]}{y%100:02d}.{M[m][0]}"
def order(s):  # (year, month) of a contract symbol
    c = s.split(".")[0]; return (2000 + int(c[-2:]), CODE.index(c[-3]) + 1)

@lru_cache(maxsize=None)
def candidates(m, asof):
    rule = M[m][5] or F.ROLL[m][1:]; limit = asof + pd.offsets.BDay(10); y = asof.year
    months = [(p.year, p.month) for p in pd.period_range(f"{y}-01", f"{y+2}-12", freq="M") if p.month in M[m][2]]
    expiry = F._expiry_dates(rule[0], rule[1], M[m][2], y, y + 1)      # one call covers January y .. December y+2
    return [c for c, e in zip(months, expiry) if c >= (asof.year, asof.month) and e >= limit][:5]

def download(symbols):
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    out, todo = {}, list(symbols)
    for attempt in range(2):
        for i in range(0, len(todo), 40):
            d = yf.download(todo[i:i+40], period="2y", auto_adjust=False, progress=False, threads=4, timeout=30)
            for s in todo[i:i+40]:
                if ("Close", s) in d.columns and d["Close"][s].notna().any():
                    x = d.xs(s, axis=1, level=1)[["Close", "Volume"]].dropna(subset=["Close"])
                    x.index = pd.DatetimeIndex(x.index).tz_localize(None).normalize(); out[s] = x
            time.sleep(1.5)
        todo = [s for s in todo if s not in out]
    return out

def cached(name, make):
    os.makedirs(CACHE, exist_ok=True); path = os.path.join(CACHE, name)
    if os.path.exists(path): return pd.read_pickle(path)
    v = make(); pd.to_pickle(v, path); return v

# ---------------- mark to market (pure, tested offline) ----------------
def mark(ledger, prices, perf, rate=cost_rate):
    """New performance rows. prices: {contract: close Series of completed days}. A ledger set dated `asof` is filled at the
    first close after asof (and not before the New York date it was written); it earns from the following close."""
    if ledger.empty or not prices: return perf.iloc[0:0].reindex(columns=PCOLS)
    sets = []
    for asof, g in ledger.groupby("asof", sort=True):
        written = pd.Timestamp(g.run_utc.iloc[0]).tz_convert("America/New_York").tz_localize(None).normalize()
        sets.append((max(pd.Timestamp(asof) + pd.Timedelta(days=1), written), asof, g.set_index("market")))
    held = sorted({c for c in ledger.contract[ledger.weight != 0] if c in prices} or set(prices))
    have = pd.DataFrame({c: prices[c] for c in held}).sort_index()
    cal = have.index[have.notna().mean(axis=1) >= .5]           # exclude holidays / half-posted days
    px = pd.DataFrame(prices).sort_index()
    pxf = px.reindex(px.index.union(cal)).ffill()
    last = pd.Timestamp(perf.date.iloc[-1]) if len(perf) else None
    equity = perf.equity.iloc[-1] if len(perf) else 1.0
    peak = max(1.0, perf.equity.max()) if len(perf) else 1.0
    fills = []                                                  # (fill date, asof, book)
    for earliest, asof, book in sets:
        later = cal[cal >= earliest]
        if len(later): fills.append((later[0], asof, book))
    if not fills: return perf.iloc[0:0].reindex(columns=PCOLS)
    book_on = lambda d: next(((a, b) for f, a, b in reversed(fills) if f <= d), (None, None))
    rows = []
    for i, d in enumerate(cal):
        if d < fills[0][0] or (last is not None and d <= last): continue
        a0, old = book_on(cal[i-1]) if i else (None, None)
        a1, new = book_on(d)
        gross = und = 0.0; missing = 0
        if old is not None:
            pos = old[old.weight != 0]
            for m, x in pos.iterrows():
                c = x.contract
                if c not in px or d not in px.index or pd.isna(px.at[d, c]): missing += 1
                if c in pxf and pd.notna(pxf.at[cal[i-1], c]) and pd.notna(pxf.at[d, c]):
                    r = x.weight * (pxf.at[d, c] / pxf.at[cal[i-1], c] - 1); gross += r; und += r / x.dd_scale
        if missing and (cal[-1] - d).days < 4: break             # wait for late bars before fixing the day
        cost = 0.0
        if a1 != a0:
            o = old if old is not None else new.iloc[0:0]
            for m in set(o.index) | set(new.index):
                w0, c0 = (o.at[m, "weight"], o.at[m, "contract"]) if m in o.index else (0.0, None)
                w1, c1 = (new.at[m, "weight"], new.at[m, "contract"]) if m in new.index else (0.0, None)
                cost += (abs(w1 - w0) if c0 == c1 else abs(w0) + abs(w1)) * rate(m)
        net = gross - cost; equity *= 1 + net; peak = max(peak, equity)
        rows.append(dict(date=d.strftime("%Y-%m-%d"), gross=gross, cost=cost, net=net, undelev=und, equity=equity,
                         drawdown=equity / peak - 1, n_positions=int((new.weight != 0).sum()), n_missing=missing, ledger_asof=a1))
    return pd.DataFrame(rows, columns=PCOLS)

def dd_scale(perf, floor=.3, lim=.20):
    if not len(perf): return 1.0
    eq = np.r_[1.0, np.cumprod(1 + perf.undelev.values)][-504:]
    return float(np.clip(1 - (1 - floor) * (1 - eq[-1] / eq.max()) / lim, floor, 1))

# ---------------- targets ----------------
def carry_value(m, near, far, asof, prev_ledger):
    """(latest, smoothed) annualised carry, + = backwardation. None if the pair is not trading."""
    a, b = near[near.Volume > 0].Close, far[far.Volume > 0].Close
    months = (order(far.name)[0] - order(near.name)[0]) * 12 + order(far.name)[1] - order(near.name)[1]
    c = ((a / b - 1) / months * 12).dropna()
    c = c[c.index <= asof].clip(-1, 1)
    if (c.index > asof - pd.Timedelta(days=30)).sum() < 5: return None
    raw = float(c.iloc[-5:].median())
    if len(prev_ledger):
        h = prev_ledger[(prev_ledger.market == m)].dropna(subset=["carry_raw"])
        if len(h): c = pd.Series(h.carry_raw.values, pd.DatetimeIndex(h["asof"])).combine_first(c)
    c = pd.concat([c[c.index < asof], pd.Series([raw], [asof])]).iloc[-252:]
    sm = c.mean() if m != "CL" else (c.iloc[-21:].mean() + c.iloc[-63:].mean() + c.mean()) / 3
    return raw, float(sm)

def targets(asof, cont, contracts, prev_ledger, dds, run_utc):
    """Today's rows. cont: completed continuous bars; contracts: {symbol: DataFrame(Close, Volume)}."""
    ret = F.clean_returns(cont); ret.columns = [next(k for k in M if CONT[k] == t) for t in ret.columns]
    raw_close = {k: cont["Close"][CONT[k]].dropna() if ("Close", CONT[k]) in cont.columns else pd.Series(dtype=float) for k in M}
    prev = prev_ledger[prev_ledger["asof"] == prev_ledger["asof"].max()].set_index("market") if len(prev_ledger) else pd.DataFrame()
    info, R, P = {}, {}, {}
    for m in M:
        cand = candidates(m, asof)
        have = [c for c in cand if sym(m, *c) in contracts]
        vols = {c: contracts[sym(m, *c)].Volume.loc[:asof].iloc[-10:].median() for c in have}
        liquid = [c for c in have if vols[c] >= .10 * max(vols.values()) and vols[c] > 0
                  and (asof - contracts[sym(m, *c)].loc[:asof].index.max()).days <= 5]
        near = liquid[0] if liquid else None
        if near and m in prev.index:                             # never roll backwards
            held = order(prev.at[m, "contract"]) if isinstance(prev.at[m, "contract"], str) else near
            if held in liquid and held > near: near = held
        far = None
        if near:
            # far leg: the next listed month that trades at all (deferred volume is thin outside roll weeks)
            far = (near[0] + 1, near[1]) if M[m][4] else next((c for c in have if c > near and vols[c] > 0), None)
            if far and (sym(m, *far) not in contracts or contracts[sym(m, *far)].loc[:asof].empty): far = None
        x = dict(contract=sym(m, *near) if near else None, far=sym(m, *far) if far else None, feed="continuous")
        r, px = ret[m].dropna() if m in ret else pd.Series(dtype=float), raw_close[m]
        if len(r) < 320 or (asof - r.index.max()).days > 5:       # fall back to the listed contract's own history
            if near:
                px = contracts[x["contract"]].Close.loc[:asof]; r = px.pct_change().dropna(); x["feed"] = "contract_history"
        if len(r) >= 300 and near and (asof - r.index.max()).days <= 5: R[m], P[m] = r, px
        else: x["status"] = "no_data"
        info[m] = x
    ms = list(R)
    r = pd.DataFrame(R).sort_index().loc[:asof]; started = r.notna().cummax()
    r = r.where(r.abs() <= .6, 0).where(r.notna(), 0).where(started)
    price = pd.DataFrame(P).reindex(r.index); p = {"ret": r, "price": price}
    V = q._vol(p, ms); trend = (q.f_ewmac(p, ms) + q.f_breakout(p, ms)) / 2
    live = price.ffill(limit=5).gt(0)
    mature = live.cumsum().iloc[-1] > 300
    stale = (r == 0).where(price.ffill(limit=5).notna()).rolling(90, min_periods=40).mean() > .30
    n = {}
    for m in ms:
        if mature[m]: n[M[m][1]] = n.get(M[m][1], 0) + 1
    w = {}
    for m in ms:
        x = info[m]; v = float(V[m].iloc[-1]); t = float(trend[m].iloc[-1])
        x.update(vol=v, trend=t, price=float(contracts[x["contract"]].Close.loc[:asof].iloc[-1]))
        cv = None
        if x["far"]:
            a, b = contracts[x["contract"]].loc[:asof], contracts[x["far"]].loc[:asof]
            a.name, b.name = x["contract"], x["far"]; x["far_price"] = float(b.Close.iloc[-1])
            cv = carry_value(m, a, b, asof, prev_ledger)
        state = float(prev.at[m, "state"]) if m in prev.index else 0.0
        if cv:
            x["carry_raw"], x["carry"] = cv
            f = .5 * t + .5 * float(np.clip(3 * cv[1] / v, -2, 2)); x["forecast"] = f
            if np.isfinite(f):                                   # same transitions as strategy.states
                if (state > 0 and f < S.EXIT) or (state < 0 and f > -S.EXIT): state = 0.0
                if f > S.ENTRY: state = 1.0
                if f < -S.ENTRY: state = -1.0
        x["state"] = state
        x["status"] = ("no_carry" if not cv or not np.isfinite(x["forecast"]) else "stale" if bool(stale[m].iloc[-1])
                       else "cost" if not cost_rate(m) < .01 * v else "short_history" if not mature[m] else "ok")
        w[m] = state * max(abs(x["forecast"]), .25) / v / n[M[m][1]] if x["status"] == "ok" else 0.0
    w = pd.Series(w)
    X = r[w.index].fillna(0).values[-125:] @ w.values; lam = np.exp(-np.arange(len(X))[::-1] / 30)
    vp = np.sqrt((lam * X * X).sum() / lam.sum() * 252)
    w = w * (.10 / vp if vp > 1e-9 else 0) * dds
    rows = []
    for m in M:
        x = info[m]; new = float(w.get(m, 0.0))
        cur = float(prev.at[m, "weight"]) if m in prev.index else 0.0
        if x["status"] == "no_data" and m in prev.index:          # data outage: hold, do not trade
            for k in ("contract", "far", "state"): x[k] = prev.at[m, k]
            new = cur
        elif not (abs(new - cur) > S.BUFFER * abs(new) or np.sign(new) != np.sign(cur)): new = cur
        x.update(run_utc=run_utc, asof=asof.strftime("%Y-%m-%d"), market=m, cls=M[m][1], weight=round(new, 6),
                 dd_scale=round(dds, 4), state=x.get("state", 0.0), low_quality_feed=int(m in LOWQ))
        rows.append(x)
    return pd.DataFrame(rows).reindex(columns=LCOLS)

def read(path, cols): return pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=cols)
def append(path, df): df.to_csv(path, mode="a", header=not os.path.exists(path), index=False, float_format="%.10g")

def main():
    now = pd.Timestamp.now(tz="America/New_York")
    cut = (now.tz_localize(None).normalize() + pd.Timedelta(days=int((now.hour, now.minute) >= (17, 30)))).strftime("%Y%m%d")
    ledger, perf = read(LEDGER, LCOLS), read(PERF, PCOLS)
    cont = cached(f"cont_{cut}.pkl", lambda: F.fetch("2018-01-01"))
    cont = F._completed(cont, now)
    counts = cont["Close"].notna().sum(axis=1); asof = counts[counts >= .8 * len(M)].index[-1]
    wanted = set()
    for m in M:
        for y, mo in candidates(m, asof):
            wanted.add(sym(m, y, mo))
            if M[m][4]: wanted.add(sym(m, y + 1, mo))
    wanted |= set(ledger.contract.dropna()) if len(ledger) else set()
    new = cached(f"contracts_{cut}.pkl", lambda: download(sorted(wanted)))
    # price store keeps history of contracts that later vanish from Yahoo
    store_path = os.path.join(CACHE, "store.pkl")
    store = pd.read_pickle(store_path) if os.path.exists(store_path) else {}
    for s, x in new.items():
        x = F._completed(x, now)
        store[s] = x.combine_first(store[s]) if s in store else x
    pd.to_pickle(store, store_path)
    contracts = {s: store[s] for s in wanted if s in store}

    held = set(ledger.contract.dropna()) if len(ledger) else set()
    rows = mark(ledger, {s: store[s].Close for s in held if s in store}, perf)
    if len(rows): append(PERF, rows); perf = read(PERF, PCOLS)
    print(f"marked {len(rows)} new day(s)" + (f", equity {perf.equity.iloc[-1]:.4f}" if len(perf) else " (nothing filled yet)"))

    a = asof.strftime("%Y-%m-%d")
    if len(ledger) and a <= ledger["asof"].max():
        print(f"ledger already has data date {ledger["asof"].max()}; nothing added")
    else:
        t = targets(asof, cont, contracts, ledger, dd_scale(perf), pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"))
        have = int((t.status != "no_data").sum())
        if have < 30: raise SystemExit(f"only {have} markets have data; ledger not written")
        append(LEDGER, t); ledger = read(LEDGER, LCOLS)
    t = ledger[ledger["asof"] == ledger["asof"].max()]
    print("asof", t["asof"].iloc[0], "status", t.status.value_counts().to_dict())
    pos = t[t.weight != 0]; print("positions", len(pos), "gross", round(pos.weight.abs().sum(), 2))
    cols = "market contract weight forecast trend carry vol price status".split()
    print(pos.reindex(pos.weight.abs().sort_values(ascending=False).index)[cols].head(15).to_string(index=False))
    print(t[t.market.isin(["CL", "BZ", "NG", "HO", "RB"])][cols + ["far", "carry_raw"]].to_string(index=False))
    print(t[t.status != "ok"][["market", "status", "contract", "feed"]].to_string(index=False))

if __name__ == "__main__": main()
