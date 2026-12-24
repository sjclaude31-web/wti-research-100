"""
crude_checklist.py — your top-down process, formalised.

This encodes the seven steps you described, in your order, with two changes
where testing contradicted the original:

  YOUR STEP 4 was: IV < 30 -> long, IV > 80 -> short, but only if the catalyst
  agrees. We tested IV rank across 24 years: no edge, either direction. But the
  INSTINCT was right — you wanted a second opinion from the market before
  trusting your read. The version that survives testing is the CURVE, not IV.
  Backwardation = physical tightness, and it beat the null 99.1% of the time.
  So step 4 keeps your logic and changes its instrument.

  YOUR STEP 5 was: "does it realistically make sense to swing that much?"
  Now calibrated against 25 years of actual WTI 10-day moves rather than feel.

REGIME-BREAK OVERRIDE
  The plausibility table is calibrated on normal markets, so it will always
  flag a genuine regime break (Hormuz closing) as implausible. The flag is a
  question, not a veto: "is this a normal market or a broken one?"
  If you say broken, you must write down WHY. Every decision is then tagged:

    normal          target is within the historical distribution
    override        flagged implausible, you overrode it WITH a justification
    ignored_flag    flagged implausible, you traded anyway WITHOUT overriding
    flag_respected  flagged implausible, you passed

  review() then answers the question the Iran trade raised: do your
  regime-break calls actually beat your normal trades?

USAGE
    from crude_checklist import Checklist, close_decision, review
    c = Checklist(account=12000, contract="MCL")
    (c.macro(...).confirm(...).plausibility(...).context(...).size(...)
      .verdict(taken=True, regime_break=True, justification="...", my_p_hit=0.4))
    # later, when it closes (do this for passes too — counterfactual R):
    close_decision("20260227-0812", exit_price=109.0, thesis_played_out=True)
    review()
"""

import os
import datetime as dt
import numpy as np
import pandas as pd

LOG_DIR = os.environ.get("WTI_DIR", ".")
# Separate file from oil_desk.py's decision_log.csv: the two tools record
# different columns, and appending one schema under the other's header
# silently misaligns every row.
LOG_NAME = "checklist_log.csv"

MULT = {"CL": 1000, "MCL": 100}

# Empirical: P(10-day move >= n ATR) by DIRECTION, WTI 2000-2026.
# (Up + down sums to the two-sided table the first version used. Using the
# two-sided number for a one-sided target roughly doubled P(hit).)
P_UP = {0.5: 0.440, 1.0: 0.337, 2.0: 0.175, 3.0: 0.066, 4.0: 0.021, 5.0: 0.008}
P_DOWN = {0.5: 0.365, 1.0: 0.283, 2.0: 0.158, 3.0: 0.076, 4.0: 0.033, 5.0: 0.017}

IMPLAUSIBLE_ATR = 3.0          # beyond this, ~7% or less historically
MIN_JUSTIFICATION = 40         # chars — forces a sentence, not "war lol"

CATALYSTS = ["supply_disruption", "opec_policy", "demand_macro",
             "inventory_surprise", "geopolitical_risk", "positioning",
             "curve_structure"]


def log_path():
    return os.path.join(LOG_DIR, LOG_NAME) if os.path.isdir(LOG_DIR) else LOG_NAME


def p_move_atleast(n_atr, bull=True, horizon_days=10):
    """P(WTI moves at least n ATRs in the trade's direction by the horizon).
    Other horizons are mapped onto the 10-day table by sqrt-time scaling of
    the required move (a 3-ATR move in 40 days ~ a 1.5-ATR move in 10)."""
    table = P_UP if bull else P_DOWN
    n = n_atr * np.sqrt(10.0 / max(horizon_days, 1))
    ks = sorted(table)
    if n <= ks[0]:
        return table[ks[0]]
    if n >= ks[-1]:
        return table[ks[-1]] * (ks[-1] / n) ** 2
    return float(np.interp(n, ks, [table[k] for k in ks]))


def _as_list(x):
    if x is None:
        return []
    return [x] if isinstance(x, str) else list(x)


class Checklist:
    def __init__(self, account, contract="MCL", max_leverage=3.0, risk_pct=1.5):
        assert contract in MULT, f"contract must be one of {list(MULT)}"
        self.account = account
        self.contract = contract
        self.mult = MULT[contract]
        self.max_leverage = max_leverage
        self.risk_pct = risk_pct
        self.d = {}

    # ---- steps 1-3: YOUR macro read. Captured, never generated. ----------
    def macro(self, whats_happening, affects_crude_how, steering_actor,
              catalyst_type, catalyst_evidence, conviction=None):
        """steering_actor: OPEC / BRICS / US policy / physical operator / none.
        catalyst_evidence: list of sources. If you can't name evidence, you
        don't have a thesis — you have a feeling.
        conviction: 1-5, optional. review() checks whether it predicts anything."""
        assert catalyst_type in CATALYSTS, f"pick from {CATALYSTS}"
        evidence = _as_list(catalyst_evidence)
        assert len(evidence) >= 1, "name at least one source"
        if conviction is not None:
            assert 1 <= conviction <= 5, "conviction 1-5"
        self.d.update(whats_happening=whats_happening,
                      affects_crude_how=affects_crude_how,
                      steering_actor=steering_actor,
                      catalyst_type=catalyst_type,
                      catalyst_evidence="; ".join(evidence),
                      conviction=conviction)
        return self

    # ---- step 4: confirmation (was IV, now curve + inventories) ----------
    def confirm(self, direction, cl1, cl2, cushing_wow=None, us_crude_wow=None):
        slope = (cl1 - cl2) / cl1
        bull = direction.lower() in ("long", "bullish", "up")
        score, notes = 0, []

        if slope > 0.005:
            state = "steep_backwardation"
        elif slope > 0:
            state = "mild_backwardation"
        elif slope > -0.005:
            state = "flat"
        else:
            state = "contango"

        if state != "flat":
            s = (1 if state != "contango" else -1) * (1 if bull else -1)
            score += s
            notes.append(f"curve {state} ({slope*100:+.2f}%) "
                         f"{'AGREES' if s > 0 else 'DISAGREES'}")

        for label, wow in (("Cushing", cushing_wow), ("US crude", us_crude_wow)):
            if wow is None:
                continue
            drawing = wow < 0
            s = (1 if drawing else -1) * (1 if bull else -1)
            score += s
            notes.append(f"{label} {'drawing' if drawing else 'building'} "
                         f"({wow:+.0f}) {'AGREES' if s > 0 else 'DISAGREES'}")

        self.d.update(direction=direction, bull=bull, cl1=cl1, cl2=cl2,
                      curve_slope=round(slope, 5), curve_state=state,
                      cushing_wow=cushing_wow, us_crude_wow=us_crude_wow,
                      confirm_score=score, confirm_notes=" | ".join(notes))
        return self

    # ---- step 5: is the required move plausible? -------------------------
    def plausibility(self, target_price, atr, horizon_days=10):
        entry, bull = self.d["cl1"], self.d["bull"]
        if (target_price > entry) != bull:
            raise ValueError("target is on the wrong side of entry for "
                             f"a {self.d['direction']} trade")
        needed = abs(target_price - entry) / atr
        p = p_move_atleast(needed, bull=bull, horizon_days=horizon_days)
        eq10 = needed * np.sqrt(10.0 / max(horizon_days, 1))
        self.d.update(target_price=target_price, atr=atr,
                      horizon_days=horizon_days,
                      atrs_needed=round(needed, 2),
                      p_target_hit=round(p, 3),
                      implausible=bool(eq10 > IMPLAUSIBLE_ATR))
        return self

    # ---- step 6-7: supply/demand and macro calendar ----------------------
    def context(self, supply_notes, demand_notes, upcoming_events):
        self.d.update(supply_notes=supply_notes, demand_notes=demand_notes,
                      upcoming_events="; ".join(_as_list(upcoming_events)))
        return self

    # ---- risk: sizing with a hard leverage cap ---------------------------
    def size(self, stop_price, invalidation):
        entry = self.d["cl1"]
        if (stop_price < entry) != self.d["bull"]:
            raise ValueError("stop is on the wrong side of entry")
        stop_dist = abs(entry - stop_price)
        risk_dollars = self.account * self.risk_pct / 100
        by_risk = risk_dollars / (stop_dist * self.mult)
        by_lev = (self.account * self.max_leverage) / (entry * self.mult)
        n = min(by_risk, by_lev)
        rr = abs(self.d["target_price"] - entry) / stop_dist
        # what you can actually trade: whole micros
        mcl = int(np.floor(n * self.mult / 100 + 1e-9))
        self.d.update(stop_price=stop_price, invalidation=invalidation,
                      stop_dist=round(stop_dist, 2),
                      size_contracts=round(n, 3),
                      tradeable_mcl=mcl,
                      binding="risk" if by_risk <= by_lev else "LEVERAGE_CAP",
                      leverage=round(n * entry * self.mult / self.account, 2),
                      risk_dollars=round(n * stop_dist * self.mult, 0),
                      reward_risk=round(rr, 2))
        return self

    # ---- verdict ---------------------------------------------------------
    def verdict(self, taken, regime_break=False, justification=None,
                my_p_hit=None):
        """taken: did you (or will you) take the trade? Log passes too — they
            are the most informative entries and the ones everyone skips.
        regime_break: True = "the historical distribution does not apply here".
            Requires a written justification.
        my_p_hit: optional, your own probability of hitting target. Logged
            next to the historical one so review() can check your calibration."""
        d = self.d
        if regime_break and (not justification
                             or len(justification.strip()) < MIN_JUSTIFICATION):
            raise ValueError(
                "regime_break=True needs a justification of at least "
                f"{MIN_JUSTIFICATION} characters: WHAT broke the distribution "
                "(chokepoint, sanctions, war) and WHY it isn't priced. If you "
                "can't write it down, the flag stands — take a smaller target.")
        if my_p_hit is not None:
            assert 0 < my_p_hit < 1, "my_p_hit is a probability, 0-1"

        p_hist = d["p_target_hit"]
        rr = d["reward_risk"]
        ev_hist = p_hist * rr - (1 - p_hist)          # in R units

        if not d["implausible"]:
            category = "normal"
        elif regime_break:
            category = "override"
        elif taken:
            category = "ignored_flag"
        else:
            category = "flag_respected"

        flags = []
        if d["confirm_score"] < 0:
            flags.append("Physical market DISAGREES with your thesis")
        if d["implausible"]:
            tail = (" — OVERRIDDEN as regime break" if regime_break
                    else " — not overridden")
            flags.append(f"Needs {d['atrs_needed']:.1f} ATR in "
                         f"{d['horizon_days']}d — historically {p_hist:.1%}{tail}")
        if ev_hist < 0 and not regime_break:
            flags.append(f"Negative expectancy on history: {ev_hist:+.2f}R")
        if d["binding"] == "LEVERAGE_CAP":
            flags.append("Leverage cap binding — size is capped, not risk-derived")
        if d["tradeable_mcl"] == 0:
            flags.append("Risk-based size is below 1 MCL — not tradeable at this "
                         "stop; widen account risk deliberately or pass")
        if rr < 1.5:
            flags.append(f"Reward:risk only {rr:.2f}")
        if category == "ignored_flag":
            flags.append("Trading through the plausibility flag WITHOUT an "
                         "override. Either justify it or shrink the target.")

        d.update(taken=bool(taken), regime_break=bool(regime_break),
                 justification=justification if regime_break else None,
                 my_p_hit=my_p_hit, category=category,
                 expectancy_R_hist=round(ev_hist, 3),
                 expectancy_R_mine=(round(my_p_hit * rr - (1 - my_p_hit), 3)
                                    if my_p_hit is not None else None),
                 flags=" | ".join(flags) if flags else "none")

        print("\n" + "=" * 74)
        print(f"  {d['whats_happening']}")
        print(f"  -> {d['affects_crude_how']}")
        print(f"  actor: {d['steering_actor']}   type: {d['catalyst_type']}"
              + (f"   conviction {d['conviction']}/5" if d.get("conviction") else ""))
        print(f"  evidence: {d['catalyst_evidence']}")
        print("-" * 74)
        print(f"  DIRECTION {d['direction'].upper()}   entry {d['cl1']:.2f}  "
              f"target {d['target_price']:.2f}  stop {d['stop_price']:.2f}")
        print(f"  CONFIRMATION {d['confirm_score']:+d}   {d['confirm_notes']}")
        print(f"  PLAUSIBILITY needs {d['atrs_needed']:.2f} ATR in "
              f"{d['horizon_days']}d -> historical P(hit) {p_hist:.1%}")
        line = f"  R:R {rr:.2f}   expectancy {ev_hist:+.2f}R (history)"
        if my_p_hit is not None:
            line += f"   {d['expectancy_R_mine']:+.2f}R (your P {my_p_hit:.0%})"
        print(line)
        if regime_break:
            print(f"  REGIME BREAK: {justification}")
        print("-" * 74)
        print(f"  SIZE {d['size_contracts']:.3f} {self.contract} "
              f"(= {d['tradeable_mcl']} MCL tradeable)  leverage "
              f"{d['leverage']:.2f}x  risk ${d['risk_dollars']:,.0f} "
              f"({d['risk_dollars']/self.account*100:.1f}%)")
        print(f"  INVALIDATION: {d['invalidation']}")
        print("-" * 74)
        print(f"  DECISION: {'TAKEN' if taken else 'PASSED'}   category: {category}")
        if flags:
            print("  FLAGS:")
            for f in flags:
                print(f"    - {f}")
        else:
            print("  No flags. Thesis, physical market, and maths all line up.")
        print("=" * 74)
        print("  This is a checklist, not permission. Two flags means think hard.")
        print("  Three means the trade is probably a story, not a setup.")
        self._log()
        return d

    def _log(self):
        rec = dict(self.d)
        now = dt.datetime.now()
        prev = _read()
        taken_ids = set(prev["decision_id"]) if "decision_id" in prev else set()
        did, k = now.strftime("%Y%m%d-%H%M%S"), 2
        while did in taken_ids:                  # same-second entries
            did, k = f"{now.strftime('%Y%m%d-%H%M%S')}-{k}", k + 1
        rec["decision_id"] = did
        rec["timestamp"] = now.isoformat(timespec="seconds")
        rec["account"] = self.account
        rec["contract"] = self.contract
        for k in ("exit_price", "exit_date", "pnl", "r_multiple",
                  "thesis_played_out", "notes_after"):
            rec.setdefault(k, None)
        _write(pd.concat([prev, pd.DataFrame([rec])], ignore_index=True))
        print(f"  logged -> {log_path()}   id {rec['decision_id']}")


def _read():
    p = log_path()
    return pd.read_csv(p, dtype={"decision_id": str}) if os.path.exists(p) \
        else pd.DataFrame()


def _write(df):
    # rewrite the whole file: column union stays aligned when fields are added
    df.to_csv(log_path(), index=False)


def close_decision(decision_id, exit_price, exit_date=None,
                   thesis_played_out=None, notes_after=None, pnl=None):
    """Record the outcome. Do it for PASSES too, using where price went by the
    horizon — r_multiple then tells you what the trades you skipped would have
    done. pnl defaults to logged size x move; pass your real fill P&L if known."""
    df = _read()
    m = df["decision_id"] == str(decision_id)
    if not m.any():
        raise KeyError(f"no decision {decision_id}")
    r = df.loc[m].iloc[0]
    sign = 1 if str(r["direction"]).lower() in ("long", "bullish", "up") else -1
    move = (exit_price - r["cl1"]) * sign
    r_mult = move / r["stop_dist"]
    taken = str(r["taken"]).lower() == "true"
    if pnl is None and taken:
        pnl = move * r["size_contracts"] * MULT[r["contract"]]
    for col, val in (("exit_price", exit_price),
                     ("exit_date", exit_date or dt.date.today().isoformat()),
                     ("r_multiple", round(r_mult, 3)),
                     ("pnl", round(pnl, 2) if taken else None),
                     ("thesis_played_out", thesis_played_out),
                     ("notes_after", notes_after)):
        if col not in df.columns:
            df[col] = None
        df[col] = df[col].astype(object)
        df.loc[m, col] = val
    _write(df)
    print(f"closed {decision_id}: {r_mult:+.2f}R"
          + (f", pnl ${pnl:,.0f}" if taken else " (passed — counterfactual)"))


def _summ(s):
    return pd.Series({"n": len(s), "mean_R": s.mean(), "median_R": s.median(),
                      "win_rate": (s > 0).mean(), "total_R": s.sum()})


def review(min_n=20):
    """The 'learn how I think' engine. Everything in R-multiples, so a 0.5-MCL
    trade and a 3-MCL trade are comparable. ~20 closed to look, ~50 to believe."""
    df = _read()
    if df.empty:
        print("no log yet"); return
    closed = df.dropna(subset=["r_multiple"]).copy()
    print(f"{len(df)} decisions logged, {len(closed)} closed "
          f"({int((closed['taken'].astype(str) == 'True').sum())} taken)")
    if len(closed) < min_n:
        print(f"Need ~{min_n} closed before any of this means anything. Keep logging.")
        return
    closed["taken"] = closed["taken"].astype(str) == "True"
    R = "r_multiple"

    print("\nREGIME-BREAK CALLS vs NORMAL TRADES — the question the Iran trade raised")
    print(closed.groupby("category")[R].apply(_summ).unstack().round(3).to_string())
    ov = closed[closed["category"] == "override"]
    nm = closed[closed["category"] == "normal"]
    if len(ov) >= 5 and len(nm) >= 5:
        diff = ov[R].mean() - nm[R].mean()
        se = np.sqrt(ov[R].var() / len(ov) + nm[R].var() / len(nm))
        print(f"  override - normal = {diff:+.2f}R per decision, t = {diff/se:+.2f}")
        print("  (t < 2 is not evidence either way. With few overrides it will "
              "take years — that's expected, keep logging.)")
    if len(ov):
        hit = (ov[R] >= ov["reward_risk"] * 0.999).mean()
        print(f"  overrides that reached target: {hit:.0%}   "
              f"historical P said {ov['p_target_hit'].mean():.1%}"
              + (f", you said {ov['my_p_hit'].mean():.0%}"
                 if ov["my_p_hit"].notna().any() else ""))

    print("\nTAKEN vs PASSED — are your passes saving you money?")
    print(closed.groupby("taken")[R].apply(_summ).unstack().round(3).to_string())

    print("\nBY CATALYST TYPE — which of your reads actually work?")
    print(closed.groupby("catalyst_type")[R].apply(_summ).unstack().round(3).to_string())

    print("\nDOES PHYSICAL CONFIRMATION HELP?")
    print(closed.groupby(closed["confirm_score"] > 0)[R].apply(_summ)
          .unstack().round(3).to_string())

    if closed["conviction"].notna().sum() > 5 and closed["conviction"].nunique() > 2:
        c = closed["conviction"].corr(closed[R])
        print(f"\nDOES CONVICTION PREDICT OUTCOMES?  corr = {c:+.3f}")
        if abs(c) < 0.15:
            print("  >> Your confidence carries no information. Size flat across "
                  "convictions until this changes.")

    if closed["thesis_played_out"].notna().any():
        print("\nTHESIS RIGHT vs TRADE PROFITABLE (are you being paid for being right?)")
        print(pd.crosstab(closed["thesis_played_out"], closed[R] > 0,
                          colnames=["profitable"]).to_string())


if __name__ == "__main__":
    # The Iran trade, run through the checklist with the override used properly
    c = Checklist(account=12000, contract="CL", max_leverage=3.0, risk_pct=1.5)
    (c.macro(
        whats_happening="US/Israel strikes on Iran confirmed; conflict committed",
        affects_crude_how="Hormuz transit risk; ~20% of seaborne crude at stake",
        steering_actor="geopolitical / physical supply",
        catalyst_type="supply_disruption",
        catalyst_evidence=["Reuters strike confirmation",
                           "Asian session faded US move 73->69",
                           "Hormuz shipping advisories"],
        conviction=5)
      .confirm(direction="long", cl1=69.00, cl2=68.20, cushing_wow=-1200)
      .plausibility(target_price=95.00, atr=2.10, horizon_days=10)
      .context(supply_notes="Hormuz chokepoint; Iranian export capacity at risk",
               demand_notes="no demand-side change",
               upcoming_events=["EIA Wed", "CPI in 6d"])
      .size(stop_price=65.50, invalidation="ceasefire confirmed OR close < 66")
      .verdict(taken=True, regime_break=True,
               justification="Hormuz chokepoint closure removes ~20% of seaborne "
                             "crude; war is committed, and the Asian-session fade "
                             "shows the market is pricing a normal headline, not "
                             "a physical loss of barrels.",
               my_p_hit=0.35))
