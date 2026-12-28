"""Geopolitics odds log for oil, from Polymarket's public API (read only, no account, no trading).
`python polymarket.py` appends today's odds to odds.csv (one row per question per UTC date)."""
import os, json, datetime as dt, requests, pandas as pd
H = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(H, "odds.csv")
# (theme, plain question, event slug, market label, what "yes" would do to oil supply risk)
Q = [
 ("Iran and Hormuz", "US ends the Iran blockade by 31 Mar 2027", "us-announces-end-of-iranian-blockade-byptptpt-20260713152715080", "March 31", "lowers"),
 ("Iran and Hormuz", "US ends the Iran blockade by 30 Jun 2027", "us-announces-end-of-iranian-blockade-byptptpt-20260713152715080", "June 30, 2027", "lowers"),
 ("Iran and Hormuz", "US-Iran Hormuz agreement by 30 Jun 2027", "us-iran-hormuz-agreement-byptptpt-20260803235957575", "June 30, 2027", "lowers"),
 ("Iran and Hormuz", "US-Iran Hormuz agreement by 31 Dec 2027", "us-iran-hormuz-agreement-byptptpt-20260803235957575", "December 31, 2027", "lowers"),
 ("Iran and Hormuz", "Israel-Iran ceasefire holds to 31 Mar 2027", "israel-x-iran-ceasefire-continues-throughptptpt-20261126", "March 31, 2027", "lowers"),
 ("Iran and Hormuz", "Israel-Iran ceasefire holds to 30 Jun 2027", "israel-x-iran-ceasefire-continues-throughptptpt-20261126", "June 30, 2027", "lowers"),
 ("Iran and Hormuz", "Iran's Supreme Leader changes by 31 Dec 2027", "iran-leadership-change-by", "December 31, 2027", "raises"),
 ("Yemen", "Houthis capture Taiz by 31 Jan 2027", "houthis-capture-taiz-byptptpt-castle", "January 31, 2027", "raises"),
 ("Yemen", "Houthis enter Aden by 31 Mar 2027", "houthis-enter-aden-byptptpt", "March 31, 2027", "raises"),
 ("Russia and Ukraine", "Ceasefire by 30 Jun 2027", "russia-x-ukraine-ceasefire-by", "June 30, 2027", "lowers"),
 ("Russia and Ukraine", "Ceasefire by 31 Dec 2027", "russia-x-ukraine-ceasefire-by", "December 31, 2027", "lowers"),
 ("Oil and Asia", "Oil hits an all-time high by 30 Jun 2027", "crude-oil-all-time-high-by", "June 30, 2027", "outcome"),
 ("Oil and Asia", "China blockades Taiwan by 31 Dec 2027", "will-china-blockade-taiwan-by-in-2026", "December 31, 2027", "raises"),
]
def fetch():
    cache, rows = {}, []
    now = dt.datetime.now(dt.timezone.utc)
    for theme, question, slug, label, effect in Q:
        if slug not in cache:
            r = requests.get("https://gamma-api.polymarket.com/events", params={"slug": slug}, timeout=60); r.raise_for_status(); cache[slug] = r.json()[0]["markets"]
        m = next((x for x in cache[slug] if x.get("groupItemTitle") == label and not x.get("closed")), None)
        if m is None: print("closed or missing:", question); continue
        bid, ask, vol = float(m.get("bestBid") or 0), float(m.get("bestAsk") or 1), float(m.get("volume") or 0)
        rows.append(dict(date=now.strftime("%Y-%m-%d"), theme=theme, question=question, odds=round((bid + ask) / 2, 4), spread=round(ask - bid, 4),
            week_change=float(m.get("oneWeekPriceChange") or 0), month_change=float(m.get("oneMonthPriceChange") or 0), volume=round(vol), effect=effect,
            thin=int(vol < 50_000 or ask - bid > .05), token=json.loads(m["clobTokenIds"])[0]))
    return pd.DataFrame(rows)
if __name__ == "__main__":
    new = fetch()
    if len(new) < 8: raise SystemExit(f"only {len(new)} questions fetched; log not written")
    old = pd.read_csv(OUT, dtype={"token": str}) if os.path.exists(OUT) else new.iloc[0:0]
    pd.concat([old[~old.date.isin(new.date)], new]).to_csv(OUT, index=False)
    print(new[["question", "odds", "week_change", "month_change", "volume", "thin"]].to_string(index=False))
