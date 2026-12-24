"""
capiq_news.py — physical-supply news scanner via S&P Capital IQ Key Developments.

DESIGN NOTE (read this first)
  Capital IQ's news is COMPANY-anchored. It will not carry "Israel strikes Iran"
  or "OPEC cuts quotas". Do not build a geopolitical scanner on it — you'll get
  nothing and conclude the API is broken.

  What it DOES carry, and what most macro traders ignore: the physical operators.
  Refinery downtime, tanker route changes, war-risk insurance, E&P production
  guidance revisions, terminal outages. That's supply information one layer below
  the headline. It's slower than the wire and deeper than the wire, which matches
  where your edge actually is.

AUTH
  Three different S&P products, three different auth paths. Set WHICH below.
    "sdk"     -> pip install SPGMICIQ   (easiest; uses your CIQ credentials)
    "rest"    -> classic CIQ API, token-based, POST inputRequests=<JSON>,
                 token valid 60 min, refresh via refreshToken
    "pro"     -> Capital IQ Pro API (enterprise entitlement)
  Tell me which you have and I'll tighten this to it.
"""

import os
import datetime as dt
import pandas as pd

WHICH = "sdk"
CIQ_USER = os.environ.get("CIQ_USER", "")
CIQ_PASS = os.environ.get("CIQ_PASS", "")

# ---------------------------------------------------------------------------
# The watchlist IS the strategy here. These are physical-supply proxies, not
# oil-price proxies. Grouped so you can see which part of the chain is talking.
# ---------------------------------------------------------------------------
WATCHLIST = {
    "tankers_shipping": [       # first to react to Hormuz / Red Sea / war risk
        "FRO", "STNG", "DHT", "TNK", "INSW", "TRMD",
    ],
    "refiners": [               # downtime = crude demand drop; restarts = draw
        "VLO", "MPC", "PSX", "DINO", "PBF", "DK",
    ],
    "us_ep": [                  # production guidance, shale response function
        "XOM", "CVX", "COP", "OXY", "EOG", "DVN", "FANG", "PXD",
    ],
    "oilfield_services": [      # rig counts, capex cycle, forward supply
        "SLB", "HAL", "BKR", "WFRD",
    ],
    "midstream_storage": [      # Cushing, terminals, pipeline constraints
        "PAA", "ENB", "EPD", "KMI",
    ],
}

# Words that flag a development as physically supply-relevant. Deliberately
# narrow — you want a short list you actually read, not a firehose.
SUPPLY_KEYWORDS = {
    "outage": 3, "unplanned": 3, "shutdown": 3, "force majeure": 4,
    "turnaround": 2, "maintenance": 1, "curtail": 3, "halt": 3,
    "production guidance": 3, "output": 2, "capacity": 2,
    "hormuz": 5, "red sea": 4, "strait": 4, "war risk": 5, "insurance": 2,
    "sanction": 4, "embargo": 4, "route": 2, "rerouting": 3,
    "pipeline": 2, "terminal": 2, "storage": 2, "inventory": 2,
    "explosion": 4, "fire": 3, "attack": 5, "drone": 4,
    "strike": 2, "labour": 2, "labor": 2,
}


def _connect():
    if WHICH == "sdk":
        try:
            import spgmi_ciq as spg          # package name may be SPGMICIQ
        except ImportError:
            try:
                import SPGMICIQ as spg
            except ImportError:
                raise ImportError(
                    "pip install SPGMICIQ  — and check the exact import name in "
                    "the package docs; S&P have renamed it across versions."
                )
        return spg
    raise NotImplementedError(
        f"WHICH={WHICH} not wired yet. Tell me which product you have "
        "(SDK / classic REST / Capital IQ Pro) and I'll finish this."
    )


def fetch_key_developments(tickers):
    """Pull recent key developments for a list of identifiers."""
    spg = _connect()
    try:
        resp = spg.get_latest_activity(identifiers=tickers)
        documents, events, key_devs = resp
        return key_devs
    except Exception as e:
        print(f"  fetch failed: {e}")
        print("  Common causes: entitlement missing for Key Developments;")
        print("  identifier format (try IQ-prefixed IDs); expired token.")
        return None


def score_relevance(text):
    """Crude-supply relevance score from keyword hits. Blunt but transparent —
    you can read why anything scored, which matters more than sophistication."""
    if not isinstance(text, str):
        return 0, []
    t = text.lower()
    hits = [(k, v) for k, v in SUPPLY_KEYWORDS.items() if k in t]
    return sum(v for _, v in hits), [k for k, _ in hits]


def scan(min_score=3, groups=None):
    """Run the watchlist, score everything, return only what's worth reading."""
    groups = groups or list(WATCHLIST)
    rows = []
    for g in groups:
        tickers = WATCHLIST[g]
        print(f"scanning {g} ({len(tickers)} names)...")
        kd = fetch_key_developments(tickers)
        if kd is None or len(kd) == 0:
            continue
        for _, r in kd.iterrows():
            text = " ".join(str(r.get(c, "")) for c in kd.columns
                            if "head" in c.lower() or "desc" in c.lower()
                            or "situation" in c.lower())
            sc, hits = score_relevance(text)
            if sc >= min_score:
                rows.append({
                    "group": g,
                    "company": r.get("companyName", r.get("identifier", "?")),
                    "date": r.get("keyDevDate", r.get("date", "")),
                    "type": r.get("keyDevEventType", r.get("eventType", "")),
                    "score": sc,
                    "flags": ", ".join(hits),
                    "headline": str(text)[:200],
                })
    if not rows:
        print("\nNothing cleared the threshold. That is a normal quiet day —")
        print("do not lower min_score to manufacture signal.")
        return pd.DataFrame()
    df = pd.DataFrame(rows).sort_values("score", ascending=False)
    print(f"\n{len(df)} items above threshold {min_score}:\n")
    for _, r in df.iterrows():
        print(f"  [{r['score']:>2}] {r['group']:<18} {r['company']}")
        print(f"       {r['headline']}")
        print(f"       flags: {r['flags']}\n")
    return df


def to_thesis_sources(df, top=5):
    """Format the top items for pasting into oil_desk.new_decision(sources=[...]).
    The point is that your thesis carries its evidence with it."""
    return [f"{r['company']}: {r['headline'][:120]}" for _, r in df.head(top).iterrows()]


if __name__ == "__main__":
    print(f"physical-supply scan — {dt.date.today()}\n")
    df = scan(min_score=3)
    if len(df):
        print("\npaste into your decision log:")
        for s in to_thesis_sources(df):
            print(f'  "{s}"')
