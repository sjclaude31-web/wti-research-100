"""Offline test: mock each source with responses shaped like its documented
format. Validates parsing/scoring/output, not live schemas."""
import sys, os, json, datetime as dt, tempfile
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import supply_news as sn

today = dt.date.today()

class R:
    def __init__(self, j=None, text="", content=b""):
        self._j, self.text, self.content = j, text, content
    def json(self): return self._j
    def raise_for_status(self): pass

def portwatch_rows(name):
    rng = np.random.default_rng(1); rows = []
    for i in range(500):
        d = dt.datetime.combine(today - dt.timedelta(days=4 + i), dt.time())
        n = rng.poisson(40)
        if name == "Hormuz" and i < 7: n = rng.poisson(15)   # disruption
        rows.append({"attributes": {"date": int(d.timestamp()*1000),
                     "portname": f"Strait of {name}", "n_tanker": int(n),
                     "capacity_tanker": n * 1e5}})
    return rows

RSS = f"""<rss><channel>
<item><title>Tanker seized near Strait of Hormuz, insurers raise war risk premiums - Reuters</title>
<link>https://news.google.com/a1</link><pubDate>{dt.datetime.now(dt.timezone.utc):%a, %d %b %Y %H:%M:%S} GMT</pubDate><source>Reuters</source></item>
<item><title>Gaza ceasefire talks resume in Cairo - AP</title>
<link>https://news.google.com/a2</link><pubDate>{dt.datetime.now(dt.timezone.utc):%a, %d %b %Y %H:%M:%S} GMT</pubDate><source>AP News</source></item>
<item><title>Celebrity chef opens new restaurant - Eater</title>
<link>https://news.google.com/a3</link><pubDate>{dt.datetime.now(dt.timezone.utc):%a, %d %b %Y %H:%M:%S} GMT</pubDate><source>Eater</source></item>
</channel></rss>""".encode()

class Session:
    def get(self, url, params=None, headers=None, timeout=None):
        if "arcgis" in url:
            pat = params["where"].split("%")[1]
            off = params["resultOffset"]
            rows = portwatch_rows(pat)[off:off + params["resultRecordCount"]]
            return R({"features": rows})
        if "company_tickers" in url:
            return R({"0": {"cik_str": 1037601, "ticker": "VLO", "title": "Valero"},
                      "1": {"cik_str": 34088, "ticker": "XOM", "title": "Exxon"}})
        if "submissions" in url:
            return R({"filings": {"recent": {
                "form": ["8-K", "10-Q"], "filingDate": [str(today), str(today)],
                "accessionNumber": ["0001-26-000001", "0001-26-000002"],
                "primaryDocument": ["vlo8k.htm", "q.htm"],
                "primaryDocDescription": ["8-K", "10-Q"], "items": ["8.01,9.01", ""]}}})
        if url.endswith("index.json"):
            return R({"directory": {"item": [{"name": "vlo8k.htm"}, {"name": "ex99-1.htm"}]}})
        if url.endswith("vlo8k.htm"):
            return R(text="<html><p>See Exhibit 99.1</p></html>")
        if url.endswith("ex99-1.htm"):
            return R(text="<p>Unplanned outage at Port Arthur refinery after a fire; "
                          "crude unit shutdown expected for two weeks.</p>")
        if "news.google.com" in url:
            return R(content=RSS)
        raise AssertionError(url)

sn.time.sleep = lambda s: None
sn.SEC_UA = "Test Person test@example.com"
os.chdir(tempfile.mkdtemp())

# scorer: ceasefire must not score as "fire"
sc, hits = sn.score_text("Gaza ceasefire talks resume")
assert "fire" not in hits and "ceasefire" in hits, hits
assert sn.score_text("spread widens in spring")[0] == 0  # 'spr' must not prefix-match

cap = "capiq.csv"
import pandas as pd
pd.DataFrame({"Company Name": ["Frontline plc"], "Key Dev Date": [str(today)],
              "Headline": ["Frontline reroutes VLCCs away from Red Sea after drone attack"]}).to_csv(cap, index=False)

cp, items = sn.scan(days=3, min_score=5, capiq=cap, session=Session())
assert cp.set_index("chokepoint").loc["Hormuz", "alert"], cp
assert not cp.set_index("chokepoint").loc["Suez", "alert"], cp
assert any("Valero" in t or "VLO" in t for t in items["title"]), items
assert not any("chef" in t for t in items["title"])
ev = sn.to_evidence(items, cp)
print("\nEVIDENCE:", *ev, sep="\n  ")
# second run: nothing new
_, items2 = sn.scan(days=3, min_score=5, capiq=cap, session=Session())
assert items2["new"].sum() == 0
print("\nALL CHECKS PASSED")
