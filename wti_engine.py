"""
wti_engine.py — the hybrid WTI strategy. SIGNALS ONLY: it never places orders.

TWO SLEEVES, ONE RISK BUDGET
  Carry sleeve (systematic core) — the only rule that survived testing.
      At each month-end: slope = (CL1 - CL2) / CL1.
      slope > 0 (backwardation) -> long the 2nd-month contract. Else flat.
      No stops, no targets — that is the rule as tested. It changes only at
      month-end. Expect a losing year ~30% of the time even if the edge is real.

  Discretionary sleeve — your trades, entered through crude_checklist.py.
      The engine reads open (taken, not closed) decisions from checklist_log.csv
      and monitors them: stop hit, target hit, horizon passed, invalidation.

  Overlay — net the two, enforce the account-level leverage cap, surface
      chokepoint alerts from supply_news.py. News never trades by itself: an
      alert means "run the checklist", not "buy".

DAILY USE (read CL1/CL2 off your broker screen)
    python wti_engine.py daily --cl1 72.40 --cl2 71.95
    python wti_engine.py daily --cl1 72.40 --cl2 71.95 --atr 2.1   # if no cl_daily.csv

BACKTEST THE CARRY SLEEVE (should reproduce the handoff numbers)
    python wti_engine.py backtest --curve wti_curve.csv

WHAT YOU DO WITH THE OUTPUT
    Place the orders yourself. Then:
      python wti_engine.py filled --carry-contracts 1 --contract-code CLH27 --price 71.95
    so the engine's state matches what you actually hold.
"""

import os
import sys
import json
import math
import argparse
import datetime as dt
import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# CONFIG — the numbers that matter. Change them here, deliberately.
# --------------------------------------------------------------------------
PROJECT = os.environ.get("WTI_DIR", ".")
ACCOUNT = 12_000          # USD
MAX_LEVERAGE = 3.0        # whole account, both sleeves, gross notional / equity
CARRY_LEVERAGE = 0.5      # carry sleeve target notional / equity (MC: 0.5x ->
                          # median maxDD ~33%, P(halved) ~1% over 10y, post-2005)
COST_BP_PER_SIDE = 4      # backtest costs: commission + slippage per side
MCL_BBL, CL_BBL = 100, 1000
MONTH_CODES = "FGHJKMNQUVXZ"


def _dir():
    return PROJECT if os.path.isdir(PROJECT) else "."


def _p(name):
    return os.path.join(_dir(), name)


# --------------------------------------------------------------------------
# Contract calendar (NYMEX CL) with US exchange holidays. Ad-hoc closures
# (national days of mourning etc.) aren't known in advance — the engine warns
# 5 business days before expiry, which leaves slack for that.
# --------------------------------------------------------------------------
def _nth_weekday(y, m, wd, n):
    d = dt.date(y, m, 1)
    d += dt.timedelta(days=(wd - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last_weekday(y, m, wd):
    d = dt.date(*add_months(y, m, 1), 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - wd) % 7)


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return dt.date(y, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def _observed(d):
    return d - dt.timedelta(days=1) if d.weekday() == 5 else \
        d + dt.timedelta(days=1) if d.weekday() == 6 else d


_HOL = {}


def holidays(y):
    if y not in _HOL:
        _HOL[y] = {
            _observed(dt.date(y, 1, 1)), _nth_weekday(y, 1, 0, 3),
            _nth_weekday(y, 2, 0, 3), _easter(y) - dt.timedelta(days=2),
            _last_weekday(y, 5, 0), _observed(dt.date(y, 6, 19)),
            _observed(dt.date(y, 7, 4)), _nth_weekday(y, 9, 0, 1),
            _nth_weekday(y, 11, 3, 4), _observed(dt.date(y, 12, 25))}
    return _HOL[y]


def is_bday(d):
    return d.weekday() < 5 and d not in holidays(d.year)


def bdays_between(a, b):
    """Business days from a (exclusive) to b (inclusive)."""
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        n += is_bday(d)
    return n


def _bday_back(d, n):
    while n:
        d -= dt.timedelta(days=1)
        if is_bday(d):
            n -= 1
    return d


def cl_expiry(delivery_year, delivery_month):
    """Last trade: 3 business days before the 25th of the month BEFORE delivery;
    if the 25th is not a business day, 4 business days before the 25th."""
    y, m = (delivery_year, delivery_month - 1) if delivery_month > 1 \
        else (delivery_year - 1, 12)
    d = dt.date(y, m, 25)
    return _bday_back(d, 3 if is_bday(d) else 4)


def contract_code(y, m):
    return f"CL{MONTH_CODES[m - 1]}{str(y)[-2:]}"


def add_months(y, m, k):
    t = y * 12 + (m - 1) + k
    return t // 12, t % 12 + 1


def front_two(on):
    """(CL1, CL2) as (year, month) delivery for a given date."""
    y, m = add_months(on.year, on.month, 1)
    while cl_expiry(y, m) < on:
        y, m = add_months(y, m, 1)
    return (y, m), add_months(y, m, 1)


def last_weekday_of_month(d):
    """Last business day of d's month (holiday-aware)."""
    nxt = dt.date(*add_months(d.year, d.month, 1), 1)
    e = nxt - dt.timedelta(days=1)
    while not is_bday(e):
        e -= dt.timedelta(days=1)
    return e


# --------------------------------------------------------------------------
# State: what you actually hold (updated by `filled`), and rebalance history
# --------------------------------------------------------------------------
def load_state():
    try:
        return json.load(open(_p("engine_state.json")))
    except Exception:
        return {"carry_mcl": 0, "carry_contract": None, "carry_entry": None,
                "last_rebalance": None}


def save_state(s):
    json.dump(s, open(_p("engine_state.json"), "w"), indent=2)


# --------------------------------------------------------------------------
# ATR from cl_daily.csv (or --atr)
# --------------------------------------------------------------------------
def atr_from_file(path=None, n=14):
    path = path or _p("cl_daily.csv")
    if not os.path.exists(path):
        return None, None
    df = pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}
    need = [cols.get(k) for k in ("high", "low", "close")]
    if None in need:
        return None, None
    dcol = cols.get("date") or cols.get("datetime") or df.columns[0]
    df[dcol] = pd.to_datetime(df[dcol], errors="coerce", utc=True).dt.tz_localize(None)
    h, l, c = (df[x].astype(float) for x in need)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return float(tr.rolling(n).mean().iloc[-1]), df[dcol].iloc[-1].date()


# --------------------------------------------------------------------------
# Discretionary sleeve: open trades from the checklist log
# --------------------------------------------------------------------------
def open_discretionary():
    path = _p("checklist_log.csv") if os.path.exists(_p("checklist_log.csv")) \
        else "checklist_log.csv"
    if not os.path.exists(path):
        return pd.DataFrame()
    d = pd.read_csv(path, dtype={"decision_id": str})
    if "taken" not in d:
        return pd.DataFrame()
    d = d[(d["taken"].astype(str) == "True") & d["exit_price"].isna()].copy()
    return d


def disc_status(row, price, today):
    bull = str(row["direction"]).lower() in ("long", "bullish", "up")
    sign = 1 if bull else -1
    r_now = (price - row["cl1"]) * sign / row["stop_dist"]
    opened = pd.to_datetime(row["timestamp"]).date()
    held = (today - opened).days
    if (price - row["stop_price"]) * sign <= 0:
        status = "STOP HIT — exit"
    elif (price - row["target_price"]) * sign >= 0:
        status = "TARGET HIT — exit or trail"
    elif held > row["horizon_days"] * 1.4:     # calendar vs trading days
        status = "HORIZON PASSED — thesis on time? exit or re-run checklist"
    else:
        status = "open"
    mcl = row.get("tradeable_mcl")
    if mcl is None or pd.isna(mcl):
        mcl = math.floor(row["size_contracts"] * (10 if row["contract"] == "CL" else 1))
    return {"id": row["decision_id"], "dir": "LONG" if bull else "SHORT",
            "mcl": int(mcl) * sign, "entry": row["cl1"], "stop": row["stop_price"],
            "target": row["target_price"], "R_now": round(r_now, 2),
            "days": held, "status": status,
            "regime_break": str(row.get("regime_break")) == "True",
            "invalidation": row.get("invalidation", "")}


# --------------------------------------------------------------------------
# News overlay: latest chokepoint alerts from supply_news.py output
# --------------------------------------------------------------------------
def chokepoint_alerts(max_age_days=3):
    nd = os.path.join(_dir(), "news") if os.path.isdir(os.path.join(_dir(), "news")) \
        else "news"
    if not os.path.isdir(nd):
        return None
    files = sorted(f for f in os.listdir(nd) if f.startswith("chokepoints_"))
    if not files:
        return None
    path = os.path.join(nd, files[-1])
    age = (dt.datetime.now() - dt.datetime.fromtimestamp(os.path.getmtime(path))).days
    cp = pd.read_csv(path)
    return cp, age, age > max_age_days


# --------------------------------------------------------------------------
# DAILY
# --------------------------------------------------------------------------
def daily(cl1, cl2, atr=None, account=ACCOUNT, today=None, force_rebalance=False):
    today = today or dt.date.today()
    st = load_state()
    (y1, m1), (y2, m2) = front_two(today)
    slope = (cl1 - cl2) / cl1
    signal = "LONG" if slope > 0 else "FLAT"

    # ---- is a carry rebalance due? --------------------------------------
    is_me = today == last_weekday_of_month(today)
    this_key = f"{today.year}-{today.month:02d}"
    py, pm = add_months(today.year, today.month, -1)
    prev_key = f"{py}-{pm:02d}"
    last = st.get("last_rebalance")
    if force_rebalance:
        due, why = True, "forced"
    elif is_me and last != this_key:
        due, why = True, "month-end today"
    elif not is_me and (last is None or last < prev_key):
        due, why = True, ("first run" if last is None
                          else f"MISSED month-end ({prev_key}) — rebalance now")
    else:
        due, why = False, ""

    mcl_value = cl1 * MCL_BBL
    target_mcl = math.floor(account * CARRY_LEVERAGE / mcl_value + 1e-9) \
        if signal == "LONG" else 0
    min_lev_1 = mcl_value / account

    # ---- the contract to hold -------------------------------------------
    # Tested construction: at month-end buy CL2; a month later it is CL1 and
    # gets rolled. Mid-month the held contract is whatever you bought.
    hold_code = contract_code(y2, m2)
    held = st.get("carry_contract")
    roll_warn = None
    if held and st.get("carry_mcl", 0):
        hy, hm = 2000 + int(held[-2:]), MONTH_CODES.index(held[2]) + 1
        exp = cl_expiry(hy, hm)
        days_left = bdays_between(today, exp)
        if days_left <= 5:
            roll_warn = (f"{held} expires {exp} ({days_left} business days). "
                         f"CL is physically delivered — be out before then.")

    # ---- discretionary sleeve --------------------------------------------
    od = open_discretionary()
    disc = [disc_status(r, cl1, today) for _, r in od.iterrows()] if len(od) else []
    disc_net = sum(x["mcl"] for x in disc)

    # ---- combined risk ---------------------------------------------------
    carry_now = target_mcl if due else st.get("carry_mcl", 0)
    net = carry_now + disc_net
    gross_lev = (abs(carry_now) + sum(abs(x["mcl"]) for x in disc)) * mcl_value / account
    net_lev = abs(net) * mcl_value / account
    over = net_lev > MAX_LEVERAGE

    # ---- ATR / staleness -------------------------------------------------
    file_atr, last_bar = atr_from_file()
    atr = atr or file_atr
    stale = last_bar is not None and (today - last_bar).days > 4

    # ---- report ----------------------------------------------------------
    L = "=" * 78
    print(L)
    print(f"  WTI ENGINE  {today}   account ${account:,.0f}   "
          f"CL1 {contract_code(y1, m1)} {cl1:.2f}   CL2 {contract_code(y2, m2)} {cl2:.2f}")
    if atr:
        print(f"  ATR(14) {atr:.2f}" + (f"   (cl_daily.csv last bar {last_bar} — STALE, "
                                         "re-run fetch_wti.py)" if stale else ""))
    print("-" * 78)
    print(f"  CARRY SLEEVE   slope {slope*100:+.2f}%  "
          f"({'backwardation' if slope > 0 else 'contango/flat'})  -> {signal}")
    if due:
        print(f"  >> REBALANCE DUE ({why})")
        print(f"     target: {target_mcl} MCL of {hold_code}"
              + (f"  (currently {st.get('carry_mcl', 0)} of {held})" if held else ""))
        if signal == "LONG" and target_mcl == 0:
            print(f"     Signal is LONG but {CARRY_LEVERAGE}x of ${account:,.0f} is "
                  f"below 1 MCL (1 MCL = {min_lev_1:.2f}x). Either accept "
                  f"{min_lev_1:.2f}x for this sleeve (raise CARRY_LEVERAGE) or "
                  "stay flat — decide once, not month by month.")
        cur = st.get("carry_mcl", 0)
        if cur == target_mcl and (target_mcl == 0 or held == hold_code):
            st["last_rebalance"] = _rebalance_key(today)
            save_state(st)
            print("     no trade needed — already positioned. Recorded.")
        elif held and cur and held != hold_code and target_mcl:
            print(f"     ROLL: sell {cur} {held}, buy {target_mcl} {hold_code}")
    else:
        nxt = last_weekday_of_month(today)
        print(f"  holding {st.get('carry_mcl', 0)} MCL {held or ''}  — next decision "
              f"{nxt}; if it were today: {signal}")
    if roll_warn:
        print(f"  !! {roll_warn}")

    print("-" * 78)
    if disc:
        print(f"  DISCRETIONARY  {len(disc)} open")
        for x in disc:
            tag = " [regime-break]" if x["regime_break"] else ""
            print(f"   {x['id']} {x['dir']} {abs(x['mcl'])} MCL  entry {x['entry']:.2f} "
                  f"stop {x['stop']:.2f} tgt {x['target']:.2f}  {x['R_now']:+.2f}R  "
                  f"day {x['days']}{tag}")
            print(f"      {x['status']}   | invalidation: {x['invalidation']}")
            if x["status"] != "open":
                print(f"      then: close_decision('{x['id']}', exit_price=...)")
    else:
        print("  DISCRETIONARY  none open")

    print("-" * 78)
    if disc and carry_now and np.sign(disc_net) == -np.sign(carry_now):
        print("  NOTE: discretionary view opposes carry — net position is smaller "
              "than either. That is fine; it's two views, sized separately.")
    print(f"  NET {net:+d} MCL   net leverage {net_lev:.2f}x   gross {gross_lev:.2f}x   "
          f"cap {MAX_LEVERAGE:.1f}x" + ("   << OVER CAP — cut discretionary first"
                                        if over else ""))

    ca = chokepoint_alerts()
    if ca is not None:
        cp, age, old = ca
        hits = cp[cp["alert"]] if "alert" in cp else cp.iloc[0:0]
        print("-" * 78)
        print(f"  CHOKEPOINTS (supply_news, {age}d old{' — re-run it' if old else ''}): "
              + ("no alerts" if hits.empty else ""))
        for _, r in hits.iterrows():
            print(f"   !! {r['chokepoint']} tanker transits {r['change']:+.0%} "
                  f"(z={r['z']:+.1f}) -> run the checklist before acting")
    print(L)
    print("  Signals only. Place orders yourself, then record fills with "
          "`wti_engine.py filled`.")

    rec = {"date": today, "cl1": cl1, "cl2": cl2, "slope": round(slope, 5),
           "carry_signal": signal, "rebalance_due": due, "carry_target_mcl": target_mcl,
           "hold_contract": hold_code, "disc_open": len(disc), "disc_net_mcl": disc_net,
           "net_mcl": net, "net_leverage": round(net_lev, 2), "over_cap": over}
    lp = _p("engine_log.csv")
    pd.DataFrame([rec]).to_csv(lp, mode="a", header=not os.path.exists(lp), index=False)
    return rec


def _rebalance_key(today):
    """The MONTH-END a rebalance on `today` belongs to. A mid-month action (first
    run, or catching up a missed month-end) counts for the previous month, so
    this month's real month-end rebalance still fires."""
    if today >= last_weekday_of_month(today):
        y, m = today.year, today.month
    else:
        y, m = add_months(today.year, today.month, -1)
    return f"{y}-{m:02d}"


def filled(carry_contracts, contract_code_, price, today=None):
    today = today or dt.date.today()
    st = load_state()
    st.update(carry_mcl=int(carry_contracts),
              carry_contract=contract_code_ if carry_contracts else None,
              carry_entry=price if carry_contracts else None,
              last_rebalance=_rebalance_key(today))
    save_state(st)
    print(f"state: carry {carry_contracts} MCL {contract_code_ or ''} @ {price}  "
          f"(rebalance {st['last_rebalance']} recorded)")


# --------------------------------------------------------------------------
# BACKTEST — carry sleeve, with the project's standing rules baked in
# --------------------------------------------------------------------------
def load_curve(path):
    df = pd.read_csv(path)
    cols = {c.lower().replace(" ", "").replace("_", ""): c for c in df.columns}
    dcol = next((cols[k] for k in cols if "date" in k), df.columns[0])
    c1 = next((cols[k] for k in cols if k in ("cl1", "rclc1", "c1", "contract1")), None)
    c2 = next((cols[k] for k in cols if k in ("cl2", "rclc2", "c2", "contract2")), None)
    if c1 is None or c2 is None:
        raise ValueError(f"need CL1/CL2 columns, found {list(df.columns)}")
    out = pd.DataFrame({"date": pd.to_datetime(df[dcol], errors="coerce"),
                        "cl1": pd.to_numeric(df[c1], errors="coerce"),
                        "cl2": pd.to_numeric(df[c2], errors="coerce")}).dropna()
    return out[(out["cl1"] > 0) & (out["cl2"] > 0)].sort_values("date")


def monthly_carry(curve, cost_bp=COST_BP_PER_SIDE):
    me = curve.groupby(curve["date"].dt.to_period("M")).last()
    me["slope"] = (me["cl1"] - me["cl2"]) / me["cl1"]
    me["ret"] = me["cl1"].shift(-1) / me["cl2"] - 1      # buy CL2, it rolls to CL1
    me = me.dropna(subset=["ret"])
    me["pos"] = (me["slope"] > 0).astype(int)
    # each month long = a round trip (roll); flips are inside that
    me["net"] = me["pos"] * (me["ret"] - 2 * cost_bp / 1e4)
    return me


def stats(r):
    r = r.dropna()
    if len(r) < 12:
        return {}
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    ann = r.mean() * 12
    vol = r.std() * np.sqrt(12)
    return {"months": len(r), "ann_ret": ann, "ann_vol": vol,
            "sharpe": ann / vol if vol else np.nan,
            "t": r.mean() / (r.std() / np.sqrt(len(r))) if r.std() else np.nan,
            "max_dd": dd, "hit_rate_when_long": (r[r != 0] > 0).mean()}


def null_test(me, runs=2000, seed=0):
    """Random long/flat schedules with the SAME number of long months."""
    rng = np.random.default_rng(seed)
    pos, ret = me["pos"].values, (me["ret"] - 2 * COST_BP_PER_SIDE / 1e4).values
    live = (pos * ret).mean()
    null = np.array([(rng.permutation(pos) * ret).mean() for _ in range(runs)])
    return live, null, (null < live).mean()


def backtest(path, split="2005-01-01"):
    me = monthly_carry(load_curve(path))
    split = pd.Period(split, "M")
    rows = {
        "carry, full": stats(me["net"]),
        f"carry, pre-{split.year}": stats(me.loc[me.index < split, "net"]),
        f"carry, {split.year}+ (OOS era)": stats(me.loc[me.index >= split, "net"]),
        "buy & hold rolled": stats(me["ret"] - 2 * COST_BP_PER_SIDE / 1e4),
    }
    t = pd.DataFrame(rows).T
    print(f"\nCARRY SLEEVE BACKTEST  {me.index[0]} -> {me.index[-1]}   "
          f"costs {COST_BP_PER_SIDE}bp/side")
    fmt = {"months": "{:.0f}", "ann_ret": "{:+.1%}", "ann_vol": "{:.1%}",
           "sharpe": "{:+.2f}", "t": "{:+.2f}", "max_dd": "{:.1%}",
           "hit_rate_when_long": "{:.1%}"}
    print(t.apply(lambda c: c.map(lambda v: fmt[c.name].format(v)
                                  if pd.notna(v) else "")).to_string())
    for lab, sub in (("full", me), (f"{split.year}+", me[me.index >= split])):
        live, null, pct = null_test(sub)
        print(f"\nNULL ({lab}): live {live*100:+.2f}%/mo vs null mean {null.mean()*100:+.2f}% "
              f"(5-95%: {np.percentile(null,5)*100:+.2f} to {np.percentile(null,95)*100:+.2f})"
              f" -> beats {pct:.1%}   {'PASS' if pct >= 0.95 else 'FAIL'} (bar 95%)")
    print("\nWin rate here is a by-product, not a target: no stops or targets exist.")
    return me


# --------------------------------------------------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="hybrid WTI engine — signals only")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily")
    d.add_argument("--cl1", type=float, required=True)
    d.add_argument("--cl2", type=float, required=True)
    d.add_argument("--atr", type=float)
    d.add_argument("--account", type=float, default=ACCOUNT)
    d.add_argument("--rebalance", action="store_true", help="force carry rebalance")
    f = sub.add_parser("filled")
    f.add_argument("--carry-contracts", type=int, required=True, help="MCL held")
    f.add_argument("--contract-code", default=None, help="e.g. CLH27")
    f.add_argument("--price", type=float, required=True)
    b = sub.add_parser("backtest")
    b.add_argument("--curve", required=True, help="CSV with date, CL1, CL2")
    b.add_argument("--split", default="2005-01-01")
    a = ap.parse_args()
    if a.cmd == "daily":
        daily(a.cl1, a.cl2, a.atr, a.account, force_rebalance=a.rebalance)
    elif a.cmd == "filled":
        filled(a.carry_contracts, a.contract_code, a.price)
    else:
        backtest(a.curve, a.split)
