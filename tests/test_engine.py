import sys, os, tempfile, datetime as dt, io, contextlib
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import wti_engine as E
D = dt.date

# ---- calendar: published CME last-trade dates ----
known = {(2025, 12): D(2025, 11, 20),   # CLZ25
         (2026, 1): D(2025, 12, 19),    # CLF26: 25th = Christmas Thu -> 4 bdays back
         (2026, 6): D(2026, 5, 19),     # CLM26: May 25 2026 = Memorial Day
         (2027, 12): D(2027, 11, 19)}   # CLZ27: Nov 25 2027 = Thanksgiving
for k, v in known.items():
    got = E.cl_expiry(*k)
    assert got == v, (k, got, v)
assert E.front_two(D(2026, 11, 27)) == ((2027, 1), (2027, 2))
assert E.contract_code(2027, 2) == "CLG27"
assert E.last_weekday_of_month(D(2026, 11, 2)) == D(2026, 11, 30)
print("calendar OK")

# ---- daily workflow ----
os.chdir(tempfile.mkdtemp())
pd.DataFrame([{   # one open discretionary long from the checklist
    "decision_id": "20261120-0900", "timestamp": "2026-11-20T09:00:00",
    "direction": "long", "cl1": 70.0, "stop_price": 67.0, "target_price": 76.0,
    "stop_dist": 3.0, "size_contracts": 0.6, "contract": "MCL", "tradeable_mcl": 0,
    "horizon_days": 10, "taken": True, "regime_break": False,
    "invalidation": "Cushing builds 2 weeks running", "exit_price": None}]
).to_csv("checklist_log.csv", index=False)
open_df = pd.read_csv("checklist_log.csv")
open_df.loc[0, "tradeable_mcl"] = 1; open_df.to_csv("checklist_log.csv", index=False)

def run(**kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = E.daily(**kw)
    return r, buf.getvalue()

r, out = run(cl1=72.0, cl2=71.5, account=12000, today=D(2026, 11, 25))
assert r["rebalance_due"] and "first run" in out
assert r["carry_target_mcl"] == 0 and "below 1 MCL" in out     # 0.5x of 12k < 1 MCL
print(out)
E.filled(1, "CLG27", 71.5, today=D(2026, 11, 25))
r, out = run(cl1=72.0, cl2=71.5, account=12000, today=D(2026, 11, 26))
assert not r["rebalance_due"], out
r, out = run(cl1=75.0, cl2=74.0, account=20000, today=D(2026, 11, 30))   # month-end
assert r["rebalance_due"] and "month-end" in out
assert "TARGET HIT" not in out
r, out = run(cl1=76.5, cl2=75.0, account=20000, today=D(2026, 12, 3))   # Nov rebalance missed? no: done in Nov
assert not r["rebalance_due"] and "TARGET HIT" in out, out
r, out = run(cl1=66.0, cl2=67.0, account=20000, today=D(2027, 1, 6))    # Dec missed
assert r["rebalance_due"] and "MISSED" in out and "STOP HIT" in out
assert r["carry_signal"] == "FLAT"
E.filled(1, "CLG27", 71.5, today=D(2027, 1, 6))
r, out = run(cl1=66.0, cl2=67.0, account=20000, today=D(2027, 1, 15))   # CLG27 exp Jan 20
assert "expires" in out, out
print(out)
print("daily OK")

# ---- backtest: synthetic curve where backwardation earns roll yield ----
def synth(edge, seed):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("1985-01-01", "2024-04-05")
    n = len(days); slope = np.zeros(n); s = 0
    for i in range(n):
        s = 0.995 * s + rng.normal(0, 0.0012); slope[i] = s
    # edge=0: futures are unbiased forecasts -> backwardated spot drifts down by
    # the slope, roll yield is fully offset. edge=1: spot is a martingale, buyer
    # of CL2 keeps the whole roll.
    spot = 30 * np.exp(np.cumsum(rng.normal(0, 0.02, n) - (1 - edge) * slope / 21))
    return pd.DataFrame({"Date": days, "CL1": spot, "CL2": spot * (1 - slope)})
res = {}
for edge in (1.0, 0.0):
    passes = 0
    for seed in range(10):
        synth(edge, seed).to_csv("curve.csv", index=False)
        me = E.monthly_carry(E.load_curve("curve.csv"))
        passes += E.null_test(me, runs=500)[2] >= 0.95
    res[edge] = passes
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        E.backtest("curve.csv")
    print(f"--- edge={edge}: passed null in {passes}/10 seeds; last seed:\n{buf.getvalue()}")
assert res[1.0] >= 4 and res[0.0] <= 1, res   # power ~60%, false-positive ~0
print("backtest ran")
