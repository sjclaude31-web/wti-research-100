"""
supply_news.py — free physical-supply + geopolitical scanner for crude.
No paid API needed. Replaces capiq_news.py (kept, in case you ever get API access).

FOUR SOURCES, ONE SCORER
  1. PortWatch (IMF)  Daily AIS-derived transit counts through chokepoints —
                      Hormuz, Bab el-Mandeb, Suez, Cape, Malacca. Tanker transits
                      vs their own 1-year baseline. This is the MarineTraffic signal,
                      already counted. Free, no key. Lags a few days.
  2. SEC EDGAR        8-K / 6-K filings from the physical-supply watchlist (tankers,
                      refiners, E&P, services, midstream). Outages, force majeure,
                      guidance cuts — material events must be filed. Free, no key,
                      but SEC requires a User-Agent with contact info (see SETUP).
  3. Google News RSS  Geopolitics + OPEC — the layer Cap IQ never covered. Links
                      go to the original outlet (Reuters, Bloomberg, Argus...).
  4. Cap IQ Pro CSV   Optional. Export news/key developments from the Pro web
                      platform or Excel plug-in, pass --capiq file.csv.

  Every item keeps its link, so a thesis carries its evidence. to_evidence()
  formats the top items for Checklist.macro(catalyst_evidence=[...]).

SPEED
  This is not a latency tool. PortWatch lags days, RSS lags minutes. It exists so
  you read the right ten things each morning, not so you read them first.

SETUP (work machine)
  pip install pandas requests
  set SEC_USER_AGENT=Your Name your.work@email.com        (Windows cmd)
  python supply_news.py                 # full scan, last 3 days
  python supply_news.py --days 7 --min-score 6 --capiq capiq_export.csv
  python supply_news.py --only chokepoints

  If something errors on first run, paste me the traceback — parts of this were
  written against documented formats without live access.
"""

import os
import re
import sys
import json
import time
import hashlib
import argparse
import datetime as dt
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import numpy as np
import pandas as pd
import requests

OUT_DIR = os.path.join(os.environ.get("WTI_DIR", "."), "news")
SEC_UA = os.environ.get("SEC_USER_AGENT", "")

# ---------------------------------------------------------------------------
# Watchlist: physical-supply proxies, grouped by where in the chain they sit
# ---------------------------------------------------------------------------
WATCHLIST = {
    "tankers_shipping": ["FRO", "STNG", "DHT", "TNK", "INSW", "TRMD"],
    "refiners": ["VLO", "MPC", "PSX", "DINO", "PBF", "DK"],
    "us_ep": ["XOM", "CVX", "COP", "OXY", "EOG", "DVN", "FANG"],
    "oilfield_services": ["SLB", "HAL", "BKR", "WFRD"],
    "midstream_storage": ["PAA", "ENB", "EPD", "KMI"],
}

# Google News queries. Edit freely — this list is your attention, made explicit.
NEWS_QUERIES = [
    "Strait of Hormuz tanker", "Hormuz shipping", "Iran oil exports",
    "Houthi Red Sea tanker", "Bab el-Mandeb shipping",
    "OPEC+ output", "OPEC quota", "Saudi Aramco OSP",
    "Russia oil exports sanctions", "Libya oil field shutdown",
    "refinery outage", "crude force majeure", "oil pipeline attack",
    "Cushing crude stocks", "EIA crude inventories",
]
PREFERRED_OUTLETS = ["reuters", "bloomberg", "financial times", "argus",
                     "s&p global", "platts", "wall street journal", "lloyd's list",
                     "tradewinds"]

CHOKEPOINTS = {               # PortWatch name pattern -> label
    "Hormuz": "Hormuz", "Mandeb": "Bab el-Mandeb", "Suez": "Suez",
    "Good Hope": "Cape of Good Hope", "Malacca": "Malacca",
}
PORTWATCH_URL = ("https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/"
                 "services/Daily_Chokepoints_Data/FeatureServer/0/query")

# ---------------------------------------------------------------------------
# Scorer. Word-boundary matching: "fire" must not fire on "ceasefire".
# Short words (<=4 chars) match exactly; longer ones also match plurals/tenses.
# ---------------------------------------------------------------------------
KEYWORDS = {
    # physical supply
    "outage": 3, "unplanned": 3, "shutdown": 3, "shut in": 3, "force majeure": 4,
    "turnaround": 2, "curtail": 3, "halt": 3, "disrupt": 3, "blockade": 5,
    "production guidance": 3, "output": 2, "capacity": 1,
    "pipeline": 2, "terminal": 2, "storage": 1, "inventor": 2, "draw": 2,
    "explosion": 4, "fire": 3, "fires": 3, "leak": 3,
    # shipping / chokepoints
    "hormuz": 5, "red sea": 4, "mandeb": 4, "suez": 3, "strait": 3,
    "war risk": 5, "insurance": 2, "reroute": 3, "rerouting": 3, "seized": 5,
    "tanker": 2, "freight": 2, "vlcc": 3,
    # geopolitics / policy
    "opec": 3, "quota": 3, "production cut": 4, "cuts": 2, "sanction": 4,
    "embargo": 4, "iran": 3, "houthi": 4, "israel": 2, "missile": 4,
    "drone": 4, "attack": 4, "strike": 2, "war": 3, "ceasefire": 4,
    "peace talks": 3, "escalat": 3, "spr": 3, "export ban": 4,
}
_PATTERNS = {k: re.compile(r"\b" + re.escape(k) + (r"\b" if len(k) <= 4 else ""),
                           re.I) for k in KEYWORDS}


def score_text(text):
    if not isinstance(text, str) or not text:
        return 0, []
    hits = [k for k, p in _PATTERNS.items() if p.search(text)]
    return sum(KEYWORDS[k] for k in hits), hits


def snippet(text, hits, width=160):
    """Text around the highest-weight keyword hit — what actually happened."""
    if not hits:
        return ""
    k = max(hits, key=lambda h: KEYWORDS[h])
    m = _PATTERNS[k].search(text)
    a = max(m.start() - width // 2, 0)
    return "…" + text[a:a + width].strip() + "…"


def _norm_key(title):
    t = re.sub(r"[^a-z0-9 ]", "", str(title).lower())
    return hashlib.md5(t[:90].encode()).hexdigest()


def _out_dir():
    return OUT_DIR if os.path.isdir(os.path.dirname(OUT_DIR)) else "news"


# ---------------------------------------------------------------------------
# 1. PortWatch chokepoint transits
# ---------------------------------------------------------------------------
def _arcgis_query(session, where, page=1000, max_pages=3):
    rows = []
    for i in range(max_pages):
        q = {"where": where, "outFields": "*", "f": "json",
             "orderByFields": "date DESC", "resultOffset": i * page,
             "resultRecordCount": page}
        try:
            r = session.get(PORTWATCH_URL, params=q, timeout=10)
        except requests.RequestException:              # slow server: one retry
            r = session.get(PORTWATCH_URL, params=q, timeout=10)
        r.raise_for_status()
        j = r.json()
        if "error" in j:
            raise RuntimeError(j["error"])
        feats = j.get("features", [])
        rows += [f["attributes"] for f in feats]
        if len(feats) < page:
            break
    return pd.DataFrame(rows)


def _parse_dates(s):
    if pd.api.types.is_numeric_dtype(s):               # esri epoch ms
        return pd.to_datetime(s, unit="ms", utc=True).dt.tz_localize(None)
    return pd.to_datetime(s, errors="coerce")


def chokepoints(session, lookback_days=7):
    """Tanker transits per chokepoint: last-N-day mean vs trailing-year baseline.
    Baseline excludes the most recent 30 days so a disruption doesn't hide itself."""
    out = []
    for pat, label in CHOKEPOINTS.items():
        try:
            df = _arcgis_query(session, f"portname LIKE '%{pat}%'")
        except Exception as e:
            print(f"  PortWatch {label}: failed ({e})")
            continue
        if df.empty:
            print(f"  PortWatch {label}: no rows (name pattern '{pat}' unmatched?)")
            continue
        tcol = next((c for c in df.columns if c.lower() == "n_tanker"), None) or \
            next((c for c in df.columns if "tanker" in c.lower()
                  and not c.lower().startswith("cap")), None)
        if tcol is None:
            print(f"  PortWatch {label}: no tanker column. Fields: {list(df.columns)}")
            continue
        df["date"] = _parse_dates(df["date"])
        s = df.groupby("date")[tcol].sum().sort_index()
        s = s.asfreq("D")
        last = s.index.max()
        recent = s[s.index > last - pd.Timedelta(days=lookback_days)]
        base = s[(s.index <= last - pd.Timedelta(days=30)) &
                 (s.index > last - pd.Timedelta(days=395))]
        roll = base.rolling(lookback_days).mean().dropna()
        if len(roll) < 60 or recent.isna().all():
            continue
        chg = recent.mean() / base.mean() - 1
        # A long closure becomes its own "normal" in a trailing-year baseline, so also
        # compare with the same calendar weeks in 2019-2025 (before the 2026 Hormuz closure).
        doy = (s.index.dayofyear - last.dayofyear) % 365
        near = s[(s.index.year <= 2025) & ((doy <= 14) | (doy >= 351))]
        vs_normal = recent.mean() / near.mean() - 1 if len(near) > 60 else np.nan
        z = (recent.mean() - roll.mean()) / roll.std()
        out.append({"chokepoint": label, "data_to": last.date(),
                    f"tankers_{lookback_days}d_avg": round(recent.mean(), 1),
                    "baseline_avg": round(base.mean(), 1),
                    "change": round(chg, 3), "z": round(z, 2),
                    "vs_2019_25": round(vs_normal, 3),
                    "alert": bool(abs(z) >= 2 or abs(vs_normal) >= 0.4)})
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# 2. SEC EDGAR filings
# ---------------------------------------------------------------------------
ITEMS_8K = {"1.01": "material agreement", "1.05": "cyber incident",
            "2.01": "acquisition/disposal", "2.02": "results",
            "2.05": "restructuring", "2.06": "impairment",
            "5.02": "officer change", "7.01": "Reg FD", "8.01": "other event"}


def _strip_html(html):
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = re.sub(r"&nbsp;|&#160;", " ", t)
    return re.sub(r"\s+", " ", t)


def edgar(session, days=3, groups=None):
    if not SEC_UA or "@" not in SEC_UA:
        print("  EDGAR skipped: set SEC_USER_AGENT='Your Name you@work.com' "
              "(SEC blocks requests without contact info).")
        return pd.DataFrame()
    h = {"User-Agent": SEC_UA}
    try:
        tick = session.get("https://www.sec.gov/files/company_tickers.json",
                           headers=h, timeout=30).json()
    except Exception as e:
        print(f"  EDGAR ticker map failed: {e}")
        return pd.DataFrame()
    cik = {v["ticker"].upper(): int(v["cik_str"]) for v in tick.values()}
    since = dt.date.today() - dt.timedelta(days=days)
    rows = []
    for g in groups or WATCHLIST:
        for t in WATCHLIST[g]:
            if t not in cik:
                print(f"  EDGAR: {t} not an SEC filer, skipped")
                continue
            c = cik[t]
            try:
                sub = session.get(f"https://data.sec.gov/submissions/CIK{c:010d}.json",
                                  headers=h, timeout=30).json()
            except Exception as e:
                print(f"  EDGAR {t}: {e}")
                continue
            time.sleep(0.15)                          # SEC limit: 10 req/s
            rec = pd.DataFrame(sub["filings"]["recent"])
            rec["filingDate"] = pd.to_datetime(rec["filingDate"]).dt.date
            rec = rec[rec["form"].isin(["8-K", "8-K/A", "6-K"]) &
                      (rec["filingDate"] >= since)]
            for _, f in rec.iterrows():
                acc = f["accessionNumber"].replace("-", "")
                base = f"https://www.sec.gov/Archives/edgar/data/{c}/{acc}"
                text = _filing_text(session, h, base, f["primaryDocument"])
                items = str(f.get("items", "") or "")
                desc = ", ".join(ITEMS_8K.get(i.strip(), i.strip())
                                 for i in items.split(",") if i.strip())
                sc, hits = score_text(text)
                if "2.02" in items:                   # earnings releases mention
                    sc = sc // 2                       # every keyword; halve them
                rows.append({
                    "source": "EDGAR", "group": g, "entity": t,
                    "date": f["filingDate"], "score": sc, "hits": ", ".join(hits),
                    "title": f"{t} {f['form']} ({desc or f.get('primaryDocDescription', '')}): "
                             f"{snippet(text, hits)}",
                    "link": f"{base}/{f['primaryDocument']}"})
    return pd.DataFrame(rows)


def _filing_text(session, h, base, primary):
    """Primary doc + up to two EX-99 exhibits (8-Ks often say 'see Exhibit 99.1'
    and put the actual press release there)."""
    docs = [primary]
    try:
        idx = session.get(f"{base}/index.json", headers=h, timeout=30).json()
        names = [i["name"] for i in idx["directory"]["item"]]
        docs += [n for n in names if re.search(r"ex-?99", n, re.I)
                 and n.lower().endswith((".htm", ".html", ".txt"))][:2]
    except Exception:
        pass
    parts = []
    for d in docs:
        try:
            r = session.get(f"{base}/{d}", headers=h, timeout=30)
            parts.append(_strip_html(r.text)[:40000])
            time.sleep(0.15)
        except Exception:
            continue
    return " ".join(parts)


# ---------------------------------------------------------------------------
# 3. Google News RSS
# ---------------------------------------------------------------------------
def google_news(session, days=3, queries=None):
    rows = []
    for q in queries or NEWS_QUERIES:
        url = ("https://news.google.com/rss/search?q=" + quote_plus(f"{q} when:{days}d")
               + "&hl=en-US&gl=US&ceid=US:en")
        try:
            root = ET.fromstring(session.get(url, timeout=30).content)
        except Exception as e:
            print(f"  news '{q}': {e}")
            continue
        for it in root.iter("item"):
            title = it.findtext("title", "")
            src = it.findtext("source", "") or title.rsplit(" - ", 1)[-1]
            if src and title.endswith(" - " + src):
                title = title[: -len(src) - 3]
            try:
                when = pd.to_datetime(it.findtext("pubDate"), utc=True).tz_localize(None)
            except Exception:
                when = pd.NaT
            sc, hits = score_text(title)
            if any(o in src.lower() for o in PREFERRED_OUTLETS):
                sc += 1
            rows.append({"source": "news", "group": q, "entity": src,
                         "date": when, "score": sc, "hits": ", ".join(hits),
                         "title": title, "link": it.findtext("link", "")})
        time.sleep(0.5)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 4. Cap IQ Pro export (CSV or XLSX)
# ---------------------------------------------------------------------------
def capiq_export(path):
    df = pd.read_excel(path) if path.lower().endswith((".xls", ".xlsx")) \
        else pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}
    pick = lambda *keys: next((cols[c] for c in cols if any(k in c for k in keys)), None)
    hcol = pick("headline", "title", "situation", "description", "summary")
    dcol = pick("date")
    ecol = pick("company", "entity", "name", "ticker")
    if hcol is None:
        print(f"  Cap IQ export: no headline column found in {list(df.columns)}")
        return pd.DataFrame()
    rows = []
    for _, r in df.iterrows():
        text = str(r[hcol])
        sc, hits = score_text(text)
        rows.append({"source": "CapIQ", "group": "capiq_export",
                     "entity": r[ecol] if ecol else "", "date":
                     pd.to_datetime(r[dcol], errors="coerce") if dcol else pd.NaT,
                     "score": sc, "hits": ", ".join(hits),
                     "title": text[:300], "link": ""})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Combine, dedupe, mark new-since-last-run
# ---------------------------------------------------------------------------
def _mark_new(df):
    path = os.path.join(_out_dir(), "seen.json")
    try:
        seen = json.load(open(path))
    except Exception:
        seen = {}
    today = dt.date.today().isoformat()
    df["key"] = df["title"].map(_norm_key)
    df["new"] = ~df["key"].isin(seen)
    for k in df["key"]:
        seen.setdefault(k, today)
    cutoff = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    seen = {k: v for k, v in seen.items() if v >= cutoff}
    json.dump(seen, open(path, "w"))
    return df.drop(columns="key")


def scan(days=3, min_score=5, capiq=None, only=None, session=None):
    session = session or requests.Session()
    os.makedirs(_out_dir(), exist_ok=True)
    print(f"supply scan {dt.date.today()} — last {days}d, min score {min_score}\n")

    cp = pd.DataFrame()
    if only in (None, "chokepoints"):
        print("PortWatch chokepoints...")
        cp = chokepoints(session)
    parts = []
    if only in (None, "edgar"):
        print("EDGAR filings...")
        parts.append(edgar(session, days=days))
    if only in (None, "news"):
        print("Google News...")
        parts.append(google_news(session, days=days))
    if capiq:
        print(f"Cap IQ export {capiq}...")
        parts.append(capiq_export(capiq))

    items = pd.concat([p for p in parts if len(p)], ignore_index=True) \
        if any(len(p) for p in parts) else pd.DataFrame()
    if len(items):
        items["date"] = pd.to_datetime(items["date"], errors="coerce")
        items["k"] = items["title"].map(_norm_key)
        items = (items.sort_values("score", ascending=False)
                 .drop_duplicates("k").drop(columns="k"))
        items = _mark_new(items)
        items = items[items["score"] >= min_score].sort_values(
            ["score", "date"], ascending=False)

    _print(cp, items)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    if len(items):
        p = os.path.join(_out_dir(), f"scan_{stamp}.csv")
        items.to_csv(p, index=False)
        print(f"\nsaved -> {p}")
    if len(cp):
        cp.to_csv(os.path.join(_out_dir(), f"chokepoints_{stamp}.csv"), index=False)
    return cp, items


def _print(cp, items):
    print("\n" + "=" * 78)
    if len(cp):
        print("CHOKEPOINT TANKER TRANSITS (PortWatch, AIS) — vs trailing-year baseline")
        for _, r in cp.iterrows():
            flag = "  <<< ALERT" if r["alert"] else ""
            print(f"  {r['chokepoint']:<18} {r.iloc[2]:>6.1f}/day vs "
                  f"{r['baseline_avg']:>6.1f}  {r['change']:+.0%}  z={r['z']:+.1f}"
                  f"  vs 2019-25 {r['vs_2019_25']:+.0%}"
                  f"   (data to {r['data_to']}){flag}")
        print("-" * 78)
    if not len(items):
        print("Nothing cleared the threshold. That's a quiet day — do not lower")
        print("min_score to manufacture signal.")
    else:
        print(f"{len(items)} items ({int(items['new'].sum())} new since last run)\n")
        for _, r in items.head(30).iterrows():
            d = r["date"].strftime("%m-%d") if hasattr(r["date"], "strftime") else ""
            print(f"  [{r['score']:>2}]{'*' if r['new'] else ' '} {r['source']:<6} "
                  f"{d:<5} {str(r['entity'])[:22]}")
            print(f"        {r['title'][:110]}")
            print(f"        {r['hits']}")
            if r["link"]:
                print(f"        {r['link']}")
        print("\n  * = new since last run")
    print("=" * 78)


def to_evidence(items=None, cp=None, top=5):
    """Strings for Checklist.macro(catalyst_evidence=...): each carries its
    source and link so in six months you can check whether you read it right."""
    ev = []
    if cp is not None and len(cp):
        for _, r in cp[cp["alert"]].iterrows():
            ev.append(f"PortWatch: {r['chokepoint']} tanker transits "
                      f"{r['change']:+.0%} vs 1y baseline (z={r['z']:+.1f}), "
                      f"{r['vs_2019_25']:+.0%} vs 2019-25 normal, "
                      f"data to {r['data_to']}")
    if items is not None and len(items):
        for _, r in items.head(top).iterrows():
            ev.append(f"{r['title'][:120]} ({r['entity']}) {r['link']}".strip())
    return ev


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--min-score", type=int, default=5)
    ap.add_argument("--capiq", help="path to Cap IQ Pro CSV/XLSX export")
    ap.add_argument("--only", choices=["chokepoints", "edgar", "news"])
    a = ap.parse_args()
    cp, items = scan(days=a.days, min_score=a.min_score, capiq=a.capiq, only=a.only)
    ev = to_evidence(items, cp)
    if ev:
        print("\npaste into Checklist.macro(catalyst_evidence=[...]):")
        for e in ev:
            print(f'  "{e}",')
