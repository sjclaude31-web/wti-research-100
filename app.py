"""WTI desk: one screen for everything. Start it with start_windows.bat, or: python -m streamlit run app.py"""
import os, io, contextlib, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("WTI_DIR", os.path.join(HERE, "my_data"))      # your log lives here
os.makedirs(os.environ["WTI_DIR"], exist_ok=True)
import pandas as pd, streamlit as st
import crude_checklist as cc, supply_news as sn, wti_engine as we

st.set_page_config(page_title="WTI desk", page_icon="🛢️", layout="wide")

def quiet(fn, *a, **k):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        r = fn(*a, **k)
    return r, b.getvalue()

def fetch_front():
    import yfinance as yf
    d = yf.Ticker("CL=F").history(period="3mo")
    h, l, c = d["High"], d["Low"], d["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return float(c.iloc[-1]), float(tr.rolling(14).mean().iloc[-1]), d.index[-1].date()

S = st.session_state
for k, v in dict(cl1=0.0, cl2=0.0, atr=0.0, account=12000.0).items(): S.setdefault(k, v)

def on_fetch():
    try:
        S.cl1, S.atr, day = (round(x, 2) if isinstance(x, float) else x for x in fetch_front())
        S.msg = ("ok", f"Loaded the {day} price. Now type the 2nd-month price from your broker.")
    except Exception as e:
        S.msg = ("bad", f"Couldn't fetch prices ({type(e).__name__}). Type them in from your broker screen.")

with st.sidebar:
    st.header("Prices")
    st.button("Get WTI price and ATR", on_click=on_fetch, width="stretch")
    if "msg" in S: (st.success if S.msg[0] == "ok" else st.warning)(S.msg[1])
    st.number_input("WTI front month ($)", key="cl1", step=0.05, min_value=0.0)
    st.number_input("WTI 2nd month ($)", key="cl2", step=0.05, min_value=0.0)
    st.number_input("ATR, 14-day ($)", key="atr", step=0.05, min_value=0.0, help="Average daily range. TradingView shows it: add the ATR indicator on a daily chart.")
    st.number_input("Account ($)", key="account", step=500.0, min_value=100.0)
    if S.cl1 and S.cl2:
        sl = (S.cl1 - S.cl2) / S.cl1
        st.metric("Curve", "Backwardation" if sl > 0 else "Contango", f"{sl:+.2%}")
ready = bool(S.cl1 and S.cl2 and S.atr)

st.title("WTI desk")
t1, t2, t3, t4 = st.tabs(["1. Scan the news", "2. Check a trade", "3. My calls", "4. Review"])

with t1:
    a, b = st.columns(2)
    if a.button("Scan tanker traffic", width="stretch"):
        with st.spinner("Loading ship counts..."): S.cp, S.cplog = quiet(sn.scan, only="chokepoints")
    if b.button("Scan news", width="stretch"):
        with st.spinner("Reading headlines, about 20 seconds..."): S.news, S.newslog = quiet(sn.scan, only="news")
    if "cp" in S:
        cp = S.cp[0]
        if len(cp):
            for _, r in cp[cp["alert"]].iterrows():
                st.error(f"{r['chokepoint']}: tankers {r['vs_2019_25']:+.0%} vs normal (2019-25), data to {r['data_to']}")
            v = cp.iloc[:, [0, 1, 2, 3]].copy(); v.columns = ["Chokepoint", "Data to", "Tankers/day, last 7d", "Tankers/day, past year"]
            v["vs 2019-25 normal"] = cp["vs_2019_25"].map("{:+.0%}".format); st.dataframe(v, hide_index=True, width="stretch")
        else: st.warning("No ship data came back. The server may be slow: try again in a minute."); st.code(S.cplog)
    if "news" in S:
        n = S.news[1]
        if len(n):
            st.dataframe(n[["score", "date", "entity", "title", "link"]].head(40), hide_index=True, width="stretch",
                         column_config={"link": st.column_config.LinkColumn("link", display_text="open")})
        else: st.info("No headlines passed the filter, or the news site couldn't be reached."); st.code(S.newslog)
    st.caption("This is evidence for your own view, not a buy or sell signal. Tanker data runs several days late.")

with t2:
    if not ready: st.info("Fill in both WTI prices and the ATR on the left first.")
    with st.form("trade"):
        a, b, c = st.columns(3)
        side = a.radio("Direction", ["long", "short"], horizontal=True)
        target = b.number_input("Target ($)", step=0.05, min_value=0.0); stop = c.number_input("Stop ($)", step=0.05, min_value=0.0)
        what = st.text_input("What's happening?"); how = st.text_input("How does it move crude?")
        a, b, c = st.columns(3)
        cat = a.selectbox("Type of catalyst", cc.CATALYSTS, format_func=lambda x: x.replace("_", " ").capitalize())
        actor = b.text_input("Who's driving it? (OPEC, US, Iran...)"); conv = c.slider("Conviction", 1, 5, 3)
        ev = st.text_area("Evidence: one source or link per line")
        inv = st.text_input("What would prove you wrong?")
        a, b, c = st.columns(3)
        days = a.number_input("Holding period (trading days)", 1, 120, 10)
        cush = b.number_input("Cushing stocks, weekly change (thousand barrels)", value=None, step=100.0, help="Optional")
        myp = c.number_input("Your odds of hitting target (%)", 1, 99, value=None, help="Optional")
        rb = st.checkbox("Regime break: normal history doesn't apply here"); why = st.text_area("If ticked, explain what broke and why it isn't priced in (40+ characters)")
        go = st.form_submit_button("Check this trade", type="primary", disabled=not ready)
    def build():
        k = cc.Checklist(S.account, "MCL")
        k.macro(what, how, actor, cat, [x.strip() for x in ev.splitlines() if x.strip()], conv)
        k.confirm(side, S.cl1, S.cl2, cush); k.plausibility(target, S.atr, int(days)); k.context("", "", []); k.size(stop, inv)
        return k
    if go:
        S.pop("pending", None)
        if not (what and how and ev.strip() and inv and target and stop): st.error("Fill in target, stop, what's happening, how it moves crude, at least one source under Evidence, and what would prove you wrong.")
        else:
            try:
                k = build(); k._log = lambda: None
                kw = dict(regime_break=rb, justification=why, my_p_hit=myp / 100 if myp else None)
                d, _ = quiet(k.verdict, taken=True, **kw); S.pending = (k, kw, dict(d))
            except (ValueError, AssertionError) as e: st.error(str(e))
    if "pending" in S:
        k, kw, d = S.pending; m = st.columns(4)
        m[0].metric("Size (micro contracts)", f"{d['tradeable_mcl']}"); m[1].metric("Reward : risk", f"{d['reward_risk']:.1f}")
        m[2].metric("Chance of a move this big", f"{d['p_target_hit']:.0%}", help="From WTI history: the chance of being this far away at the end of the holding period."); m[3].metric("Market agrees?", {True: "Yes", False: "No"}.get(d["confirm_score"] > 0) if d["confirm_score"] else "Neutral")
        for f in ([] if d["flags"] == "none" else d["flags"].split(" | ")): st.warning(f)
        if d["flags"] == "none": st.success("No warnings.")
        def save(taken):
            k2, kw2, _ = S.pop("pending"); del k2._log; quiet(k2.verdict, taken=taken, **kw2); S.saved = "Saved: trade taken." if taken else "Saved: passed on it."
        a, b = st.columns(2)
        a.button("I'm taking it: save", on_click=save, args=(True,), width="stretch"); b.button("I'm passing: save", on_click=save, args=(False,), width="stretch")
    if "saved" in S: st.success(S.pop("saved"))
    st.caption("The app never sends orders. You place trades with your broker.")

with t3:
    log = cc._read()
    if log.empty: st.info("No calls yet. Save one in tab 2, including trades you pass on.")
    else:
        op = log[log["r_multiple"].isna()]
        st.subheader(f"Open: {len(op)}")
        for _, r in op.iterrows():
            took = str(r["taken"]) == "True"; s = we.disc_status(r, S.cl1, dt.date.today()) if S.cl1 else None
            with st.expander(f"{r['whats_happening']} · {r['direction']} from {r['cl1']:.2f} · {'taken' if took else 'passed'}" + (f" · {s['R_now']:+.1f}R" if s else "")):
                if s and s["status"] != "open": st.error(s["status"])
                st.write(f"Target {r['target_price']}, stop {r['stop_price']}. Wrong if: {r['invalidation']}")
                x = st.number_input("Exit price ($)", key="x" + r["decision_id"], step=0.05, min_value=0.0)
                ok = st.radio("Was your view right?", ["Yes", "No"], key="r" + r["decision_id"], horizontal=True)
                if st.button("Close this call", key="b" + r["decision_id"]) and x:
                    quiet(cc.close_decision, r["decision_id"], x, thesis_played_out=ok == "Yes"); st.rerun()
        cl = log[log["r_multiple"].notna()]
        if len(cl):
            st.subheader(f"Closed: {len(cl)}"); v = cl[["exit_date", "whats_happening", "direction", "taken", "cl1", "exit_price", "r_multiple", "pnl"]].copy()
            v.columns = ["Closed", "Call", "Direction", "Taken", "Entry", "Exit", "Result (R)", "P&L ($)"]; st.dataframe(v, hide_index=True, width="stretch")
        st.download_button("Download my log (CSV)", log.to_csv(index=False), "checklist_log.csv")
    st.caption("R is the result as a multiple of what you risked: +2R means you made twice your risk.")

with t4:
    log = cc._read(); n = 0 if log.empty else int(log["r_multiple"].notna().sum())
    st.progress(min(n / 20, 1.0), f"{n} of 20 closed calls needed for a first look (about 50 before the patterns mean much)")
    if n >= 20: st.code(quiet(cc.review)[1])
