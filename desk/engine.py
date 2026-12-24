"""Turns live prices + the frozen models into the state shown by the app (see CONTRACT.md)."""
import os, sys, json, datetime as dt, traceback
import numpy as np, pandas as pd
HERE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
import lab, feed, frozen
NAME = feed.NAMES; CLS = pd.Series(feed.Y)
#            symbol, $ per 1.0 of the quoted price, for the smallest listed contract
CON = {"CL=F":("MCL",100),"BZ=F":("BZ",1000),"HO=F":("MHO",4200),"RB=F":("MRB",4200),"NG=F":("MNG",1000),"GC=F":("MGC",10),"SI=F":("SIL",1000),"HG=F":("MHG",2500),"PL=F":("PL",50),"PA=F":("PA",100),
 "ZC=F":("MZC",5),"ZW=F":("MZW",5),"ZS=F":("MZS",5),"ZM=F":("MZM",10),"ZL=F":("MZL",60),"KE=F":("KE",50),"LE=F":("LE",400),"HE=F":("HE",400),"GF=F":("GF",500),"KC=F":("KC",375),"SB=F":("SB",1120),"CT=F":("CT",500),
 "ES=F":("MES",5),"NQ=F":("MNQ",2),"YM=F":("MYM",.5),"RTY=F":("M2K",5),"NKD=F":("NKD",5),"ZT=F":("ZT",2000),"ZF=F":("ZF",1000),"ZN=F":("ZN",1000),"ZB=F":("ZB",1000),
 "6E=F":("M6E",12500),"6J=F":("MJY",1250000),"6B=F":("M6B",6250),"6A=F":("M6A",10000),"6C=F":("MCD",10000),"6S=F":("MSF",12500),"6N=F":("6N",100000),"6M=F":("6M",500000)}

def home():
    u = os.path.expanduser("~"); d = os.environ.get("WTI_DESK_HOME") or os.path.join({"darwin": os.path.join(u, "Library", "Application Support"), "win32": os.environ.get("APPDATA") or u}.get(sys.platform, os.path.join(u, ".local", "share")), "WTI Desk")
    os.makedirs(d, exist_ok=True); return d
def _load(n, default):
    try: return json.load(open(os.path.join(home(), n)))
    except Exception: return default
def _save(n, o):
    p = os.path.join(home(), n); json.dump(o, open(p + ".tmp", "w")); os.replace(p + ".tmp", p)
def settings():
    s = {"account": 12000.0, "risk": 1.0}; s.update(_load("settings.json", {})); return s
def save_settings(n):
    s = settings()
    for k, lo, hi in (("account", 100, 1e8), ("risk", .25, 2)):
        try: s[k] = float(np.clip(float(n[k]), lo, hi))
        except (KeyError, TypeError, ValueError): pass
    if n.get("tour"): s["tour"] = True
    _save("settings.json", s)

def demo_prices():
    """Made-up random prices for the offline build check. Never shown to a user."""
    i = pd.bdate_range(end=pd.Timestamp.now().normalize() - pd.Timedelta(days=1), periods=2600); g = np.random.default_rng(0); d = {}
    for k in feed.Y: c = 100 * np.exp(np.cumsum(g.normal(0, .01, len(i)))); d["Close", k] = c; d["Open", k] = c * (1 + g.normal(0, .002, len(i)))
    return pd.DataFrame(d, index=i)

def prices(refresh, demo=False):
    """(raw prices, error). Falls back to the last download if the feed fails."""
    p = os.path.join(home(), "prices.pkl"); err = None
    if demo: return demo_prices(), None
    if refresh or not os.path.exists(p):
        try:
            r = feed.fetch(start=frozen.LIVE_START); assert r["Close"].notna().any().sum() >= 25, "too few markets came back"
            r.to_pickle(p + ".tmp"); os.replace(p + ".tmp", p)
        except Exception as e: err = f"Couldn't download prices ({type(e).__name__}: {str(e)[:120]})."
    return (pd.read_pickle(p) if os.path.exists(p) else None), err

_ships = {"at": None, "v": []}
def ships(refresh):
    if refresh or _ships["at"] is None:
        try:
            import requests, supply_news as sn
            c = sn.chokepoints(requests.Session()); _ships["v"] = [dict(name=r.chokepoint, per_day=float(r.iloc[2]), vs_normal=float(r["vs_2019_25"]), alert=bool(r["alert"]), data_to=str(r["data_to"])) for _, r in c.iterrows()]; _save("ships.json", _ships["v"])
        except Exception: _ships["v"] = _load("ships.json", [])
        _ships["at"] = 1
    return _ships["v"]

_cache = {}
def run_model(raw):
    """The model only depends on prices, so settings changes reuse the last run."""
    key = (raw.shape, str(raw.index[-1]), float(np.nansum(raw["Close"].iloc[-3:].values)), dt.date.today(), dt.datetime.now().hour)
    if _cache.get("key") != key: _cache.update(key=key, out=_run_model(raw))
    return _cache["out"]
def _run_model(raw):
    ret = feed.clean_returns(raw); ret = ret[[k for k in ret if k in frozen.MARKETS]]
    P = dict(ret=ret, cls=CLS[ret.columns], cost=frozen.COST[ret.columns], rolls=frozen.ROLLS[ret.columns])
    fs = {k: fn(ret, P["cls"]).reindex_like(ret) for k, fn in frozen.MODELS.items()}
    w = lab.book(frozen.combine(fs), P); return P, fs, w, lab.pnl(w, P)

def state(refresh=False, demo=False):
    st = settings(); base = json.load(open(os.path.join(HERE, "track.json"))); out = {**base, "generated": dt.datetime.now().isoformat(timespec="minutes"), "settings": st, "signals": [], "series": {}, "trades": [], "error": None, "stale": False, "ships": [] if demo else ships(refresh),
        "paper": {"start": None, "d": [], "v": [], "value": 100., "today": 0., "maxdd": 0.}, "risk": {"vol": .10 * st["risk"], "gross": 0, "worst_day": 0, "by_class": {}, "stress": []}, "data_to": None}
    raw, err = prices(refresh, demo); out["error"] = err
    if raw is None: out["error"] = err or "No prices yet. Press refresh."; return out
    try: P, fs, w, pn = run_model(raw)
    except Exception as e: traceback.print_exc(); out["error"] = f"The model couldn't run ({type(e).__name__}: {str(e)[:120]})."; return out
    ret, cls = P["ret"], P["cls"]; px = raw["Close"].reindex(ret.index)[ret.columns].ffill(); last = ret.index[-1]; out["data_to"] = str(last.date()); out["stale"] = (dt.date.today() - last.date()).days > 5
    r = st["risk"]; W = w * r; side = np.sign(W.where(W.abs() >= .002, 0)); held = W.where(W.abs() >= .002, 0).shift(2).fillna(0)   # under 0.2% of the account counts as flat
    for k in ret:
        s = side[k]; run = (s != s.shift()).cumsum(); start = s.index[run == run.iloc[-1]][0]; c = CON[k]; usd = float(px[k].iloc[-1] * c[1]); wt = float(W[k].iloc[-1])
        out["signals"].append(dict(id=k, name=NAME[k], cls=cls[k], side={1: "LONG", -1: "SHORT"}.get(int(s.iloc[-1]), "FLAT"), strength=float(min(1, abs(np.mean([fs[m][k].iloc[-1] if fs[m][k].iloc[-1] == fs[m][k].iloc[-1] else 0 for m in fs])))), weight=wt, since=str(start.date()), price=float(px[k].iloc[-1]), chg=float(np.nan_to_num(ret[k].iloc[-1])),
            changed=bool(s.iloc[-1] != s.iloc[-2]), pnl=float(pn[k][start:].iloc[2:].sum() * r), micro=c[0], contract_usd=usd, contracts=float(wt * st["account"] / usd), why=[dict(model=m, score=float(np.clip(np.nan_to_num(fs[m][k].iloc[-1]), -1, 1)), text=frozen.why(m, ret[k], fs[m][k])) for m in fs]))
        i = ret.index[-520:]; out["series"][k] = dict(d=[str(x.date()) for x in i], p=[round(float(x), 6) if x == x else None for x in px[k][i]], w=[round(float(x), 4) for x in W[k][i]], c=[round(float(x), 6) for x in (pn[k][i] * r).cumsum()])
        g = np.sign(held[k][i]); q = (g != g.shift()).cumsum()
        for _, j in g.groupby(q).groups.items():
            if g[j[0]] and j[0] != i[0]: e = i[max(0, i.get_loc(j[0]) - 1)]; out["trades"].append(dict(id=k, name=NAME[k], side="LONG" if g[j[0]] > 0 else "SHORT", **{"in": str(e.date())}, out=None if j[-1] == i[-1] else str(j[-1].date()), entry=float(px[k][e]), exit=float(px[k][j[-1]]), pnl=float(pn[k][j].sum() * r)))
    out["signals"].sort(key=lambda s: (s["id"] != "CL=F", -abs(s["weight"]))); out["trades"].sort(key=lambda t: t["in"], reverse=True)
    pf = _load("paper.json", None)
    if pf is None or demo: pf = {"start": str(last.date())}; demo or _save("paper.json", pf)
    x = (pn.sum(axis=1) * r)[pn.index > pf["start"]]; v = 100 * (1 + x).cumprod(); full = pd.concat([pd.Series([100.]), v])
    out["paper"] = dict(start=pf["start"], d=[pf["start"]] + [str(d.date()) for d in v.index], v=[100.] + [round(float(a), 3) for a in v], value=float(full.iloc[-1]), today=float(x.iloc[-1]) if len(x) else 0., maxdd=float((full / full.cummax() - 1).min()))
    cur = W.iloc[-1]; hist = (ret.fillna(0).iloc[-1500:] * cur).sum(axis=1); shock = lambda m: float(sum(cur.get(k, 0) * m(k) for k in cur.index)); oil = lambda s: (lambda k: s if cls[k] == "Oil" and k != "NG=F" else 0)
    out["risk"] = dict(vol=float(hist.iloc[-250:].std() * 252**.5), gross=float(cur.abs().sum()), worst_day=float(hist.min()), by_class={c: float(cur[cls.index[cls == c]].sum()) for c in cls.unique()},
        stress=[dict(name="Oil gaps down 25%", pnl=shock(oil(-.25))), dict(name="Oil gaps up 25%", pnl=shock(oil(.25))), dict(name="Stocks fall 10%, bonds rise 2%", pnl=shock(lambda k: -.10 if cls[k] == "Equity" else .02 if cls[k] == "Bond" else 0)), dict(name="Every position moves 3 bad days at once", pnl=float(-(cur.abs() * 3 * lab.vol(ret).iloc[-1] / 252**.5).sum()))])
    return out
