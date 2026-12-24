"""
oil_desk.py — decision support for discretionary crude trading.

WHAT THIS IS
  Layer 1 (macro thesis)  : YOURS. The tool captures it, never generates it.
  Layer 2 (confirmation)  : curve slope + EIA inventories agree or disagree with you.
  Layer 3 (sizing/risk)   : ATR-based size with a hard leverage cap and invalidation.
  Layer 4 (review)        : once you have ~50 logged decisions, tells you which of
                            YOUR reasons actually predicted outcomes.

WHAT THIS IS NOT
  Not an auto-trader. Not a news-latency system — you cannot beat machine-readable
  feeds and shouldn't try. This is built to make your interpretation edge repeatable
  and to stop a single sizing mistake from ending your account.

SETUP
    pip install pandas requests
    Free EIA API key: https://www.eia.gov/opendata/register.php
    Set EIA_KEY below.
"""

import os
import json
import datetime as dt
import pandas as pd
import requests

EIA_KEY = os.environ.get("EIA_API_KEY", "PUT_YOUR_KEY_HERE")
LOG_PATH = os.path.join(os.environ.get("WTI_DIR", "."), "decision_log.csv")

CATALYST_TYPES = [
    "supply_disruption",      # war, sanctions, outage, pipeline
    "opec_policy",            # quota change, compliance, spare capacity
    "demand_macro",           # CPI/PPI/NFP, China data, recession signal
    "inventory_surprise",     # EIA weekly vs consensus
    "geopolitical_risk",      # escalation without physical loss yet
    "positioning",            # CFTC extremes, squeeze dynamics
    "curve_structure",        # backwardation/contango shift itself
]


# ----------------------------------------------------------------------------
# LAYER 2 — confirmation data
# ----------------------------------------------------------------------------

def eia_series(series_id, n=20):
    """Pull a recent EIA series. Returns DataFrame(date, value) newest last."""
    url = ("https://api.eia.gov/v2/seriesid/" + series_id +
           f"?api_key={EIA_KEY}&length={n}")
    try:
        j = requests.get(url, timeout=20).json()
        rows = j["response"]["data"]
        df = pd.DataFrame(rows)[["period", "value"]]
        df["period"] = pd.to_datetime(df["period"])
        return df.sort_values("period").reset_index(drop=True)
    except Exception as e:
        print(f"  EIA fetch failed for {series_id}: {e}")
        return None


def inventory_signal():
    """Weekly US crude stocks (ex-SPR) and Cushing. Build vs draw against 4wk trend."""
    out = {}
    for name, sid in [("us_crude", "PET.WCESTUS1.W"),
                      ("cushing",  "PET.W_EPC0_SAX_YCUOK_MBBL.W")]:
        df = eia_series(sid)
        if df is None or len(df) < 5:
            out[name] = None
            continue
        latest = df["value"].iloc[-1]
        wow = latest - df["value"].iloc[-2]
        avg4 = df["value"].iloc[-5:-1].mean()
        out[name] = {"level": float(latest), "wow": float(wow),
                     "vs_4wk_avg": float(latest - avg4)}
    return out


def curve_signal(cl1, cl2):
    """Front/second slope. Positive = backwardation = physically tight."""
    slope = (cl1 - cl2) / cl1
    ann_roll = ((cl1 / cl2) ** 12 - 1)
    if slope > 0.005:
        state = "steep_backwardation"
    elif slope > 0:
        state = "mild_backwardation"
    elif slope > -0.005:
        state = "flat"
    else:
        state = "contango"
    return {"slope": slope, "ann_roll": ann_roll, "state": state}


def confirmation_score(direction, curve, inv):
    """Does the physical market agree with the thesis? Returns (score, notes).
    Score is -2..+2. This does NOT tell you to trade — it tells you whether the
    physical evidence supports or contradicts what you already believe."""
    score, notes = 0, []
    bull = direction.lower() in ("long", "bullish", "up")

    if curve["state"] in ("steep_backwardation", "mild_backwardation"):
        score += 1 if bull else -1
        notes.append(f"curve {curve['state']} ({curve['slope']*100:+.2f}%) "
                     f"{'supports' if bull else 'CONTRADICTS'} thesis")
    elif curve["state"] == "contango":
        score += -1 if bull else 1
        notes.append(f"curve contangoed ({curve['slope']*100:+.2f}%) "
                     f"{'CONTRADICTS' if bull else 'supports'} thesis")

    c = inv.get("cushing")
    if c:
        drawing = c["wow"] < 0
        score += (1 if drawing else -1) * (1 if bull else -1)
        notes.append(f"Cushing {'drawing' if drawing else 'building'} "
                     f"({c['wow']:+.0f} kbbl w/w)")
    return score, notes


# ----------------------------------------------------------------------------
# LAYER 3 — sizing with a hard leverage cap
# ----------------------------------------------------------------------------

def size_position(account, price, atr, stop_atr=2.0,
                  risk_pct=1.5, max_leverage=3.0, contract="MCL"):
    """Size on risk, then cap on leverage. The cap is the important part —
    the Iran trade was ~11.5x, where a $6 adverse move ends the account."""
    mult = 1000 if contract == "CL" else 100
    stop_dist = atr * stop_atr
    risk_dollars = account * risk_pct / 100.0
    by_risk = risk_dollars / (stop_dist * mult)
    by_lev = (account * max_leverage) / (price * mult)
    n = min(by_risk, by_lev)
    binding = "risk" if by_risk <= by_lev else "LEVERAGE CAP"
    return {
        "contracts": n,
        "contracts_rounded": max(int(n), 0),
        "binding_constraint": binding,
        "stop_distance": stop_dist,
        "risk_if_stopped": min(n, int(n) if int(n) else n) * stop_dist * mult,
        "notional": n * price * mult,
        "leverage": n * price * mult / account,
    }


# ----------------------------------------------------------------------------
# LAYER 1+4 — capture the thesis, log it, review it later
# ----------------------------------------------------------------------------

def new_decision(thesis, direction, catalyst_type, conviction, sources,
                 horizon_days, invalidation, cl1, cl2, atr, account,
                 contract="MCL", risk_pct=1.5, max_leverage=3.0):
    """Record one decision with everything needed to grade it later."""
    assert catalyst_type in CATALYST_TYPES, f"pick one of {CATALYST_TYPES}"
    assert 1 <= conviction <= 5, "conviction 1-5"

    curve = curve_signal(cl1, cl2)
    inv = inventory_signal()
    score, notes = confirmation_score(direction, curve, inv)
    size = size_position(account, cl1, atr, risk_pct=risk_pct,
                         max_leverage=max_leverage, contract=contract)

    rec = {
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "thesis": thesis,
        "direction": direction,
        "catalyst_type": catalyst_type,
        "conviction": conviction,
        "sources": "; ".join(sources),
        "horizon_days": horizon_days,
        "invalidation": invalidation,
        "cl1": cl1, "cl2": cl2,
        "curve_slope": round(curve["slope"], 5),
        "curve_state": curve["state"],
        "cushing_wow": (inv.get("cushing") or {}).get("wow"),
        "us_crude_wow": (inv.get("us_crude") or {}).get("wow"),
        "confirmation_score": score,
        "confirmation_notes": " | ".join(notes),
        "contract": contract,
        "size_contracts": round(size["contracts"], 2),
        "binding_constraint": size["binding_constraint"],
        "leverage": round(size["leverage"], 2),
        "risk_if_stopped": round(size["risk_if_stopped"], 0),
        # filled in later
        "exit_price": None, "exit_date": None, "pnl": None,
        "thesis_played_out": None, "notes_after": None,
    }

    print("\n" + "="*74)
    print(f"THESIS   {thesis}")
    print(f"DIRECTION {direction.upper()}  |  catalyst: {catalyst_type}  |  conviction {conviction}/5")
    print(f"HORIZON  {horizon_days} days   INVALIDATION: {invalidation}")
    print("-"*74)
    print(f"CONFIRMATION SCORE: {score:+d}")
    for n_ in notes:
        print(f"   - {n_}")
    if score < 0:
        print("   >> The physical market DISAGREES with your thesis.")
        print("      Not a veto. But size down or wait for the curve to confirm.")
    print("-"*74)
    print(f"SIZE     {size['contracts']:.2f} {contract}  (binding: {size['binding_constraint']})")
    print(f"         notional ${size['notional']:,.0f}   leverage {size['leverage']:.2f}x")
    print(f"         risk if stopped ${size['risk_if_stopped']:,.0f} "
          f"({size['risk_if_stopped']/account*100:.1f}% of account)")
    if size["binding_constraint"] == "LEVERAGE CAP":
        print("         >> leverage cap is binding. That is the cap doing its job.")
    print("="*74)

    _append(rec)
    return rec


def _append(rec):
    df = pd.DataFrame([rec])
    try:
        if os.path.exists(LOG_PATH):
            df.to_csv(LOG_PATH, mode="a", header=False, index=False)
        else:
            df.to_csv(LOG_PATH, index=False)
        print(f"logged -> {LOG_PATH}")
    except Exception as e:
        print(f"log write failed ({e}); dumping to ./decision_log.csv")
        df.to_csv("decision_log.csv", mode="a",
                  header=not os.path.exists("decision_log.csv"), index=False)


def review(min_n=20):
    """LAYER 4 — the 'learn how I think' engine. Runs on YOUR decisions.
    Needs volume before it says anything: ~20 to look, ~50 to believe."""
    if not os.path.exists(LOG_PATH):
        print("no log yet"); return
    d = pd.read_csv(LOG_PATH)
    closed = d.dropna(subset=["pnl"])
    print(f"{len(d)} decisions logged, {len(closed)} closed")
    if len(closed) < min_n:
        print(f"Need ~{min_n} closed trades before any of this means anything. "
              f"Keep logging.")
        return

    print("\nBY CATALYST TYPE — which of your reads actually work?")
    print(closed.groupby("catalyst_type")["pnl"]
          .agg(["count", "mean", "median", lambda s: (s > 0).mean()])
          .rename(columns={"<lambda_0>": "win_rate"}).round(3).to_string())

    print("\nDOES YOUR CONVICTION PREDICT OUTCOMES?")
    print(closed.groupby("conviction")["pnl"].agg(["count", "mean"]).round(3).to_string())
    if closed["conviction"].nunique() > 2:
        c = closed["conviction"].corr(closed["pnl"])
        print(f"  corr(conviction, pnl) = {c:+.3f}")
        if abs(c) < 0.15:
            print("  >> Your confidence carries no information. Size flat across "
                  "convictions until this changes.")

    print("\nDOES PHYSICAL CONFIRMATION HELP?")
    print(closed.groupby(closed["confirmation_score"] > 0)["pnl"]
          .agg(["count", "mean", lambda s: (s > 0).mean()]).round(3).to_string())

    print("\nTHESIS RIGHT vs TRADE PROFITABLE (are you being paid for being right?)")
    if closed["thesis_played_out"].notna().any():
        print(pd.crosstab(closed["thesis_played_out"], closed["pnl"] > 0).to_string())


if __name__ == "__main__":
    # Example — the Iran setup, sized the way it should have been
    new_decision(
        thesis="US session priced war, Asia faded to 69. Conflict already committed; "
               "Hormuz transit at risk. Market hasn't absorbed it yet.",
        direction="long",
        catalyst_type="supply_disruption",
        conviction=5,
        sources=["Reuters: strikes confirmed", "Asian session fade to 69",
                 "Hormuz shipping notices"],
        horizon_days=14,
        invalidation="ceasefire confirmed OR close below 66",
        cl1=69.00, cl2=68.20, atr=2.10,
        account=12000, contract="CL", risk_pct=1.5, max_leverage=3.0,
    )
