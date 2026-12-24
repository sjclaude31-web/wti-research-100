"""Clicks through the whole app: check a trade, save, close, review."""
import os, sys, tempfile
os.environ["WTI_DIR"] = tempfile.mkdtemp(); R = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(0, R)
from streamlit.testing.v1 import AppTest
import pandas as pd
a = AppTest.from_file(os.path.join(R, "app.py"), default_timeout=60).run(); assert not a.exception, a.exception
by = lambda c, t: next(x for x in c if x.label.startswith(t))
a.number_input(key="cl1").set_value(72.4); a.number_input(key="cl2").set_value(71.95); a.number_input(key="atr").set_value(2.1); a.run()
def fill(tgt, stop, rb=False, why=""):
    by(a.number_input, "Target").set_value(tgt); by(a.number_input, "Stop").set_value(stop)
    for l, v in (("What's", "Test event"), ("How does", "Less supply"), ("Who's", "OPEC"), ("What would", "Ceasefire")): by(a.text_input, l).set_value(v)
    by(a.text_area, "Evidence").set_value("https://example.com"); by(a.checkbox, "Regime").set_value(rb); by(a.text_area, "If ticked").set_value(why)
    by(a.button, "Check this").click(); a.run(); assert not a.exception, a.exception
fill(70, 71); assert any("wrong side" in e.value for e in a.error)
fill(76, 71, True, "war"); assert any("justification" in e.value for e in a.error)
p = os.path.join(os.environ["WTI_DIR"], "checklist_log.csv")
fill(76, 71); assert a.metric and not os.path.exists(p)                # checking alone must not log
by(a.button, "I'm taking").click(); a.run(); assert not a.exception; assert len(pd.read_csv(p)) == 1
fill(76, 71); by(a.button, "I'm passing").click(); a.run(); d = pd.read_csv(p); assert d.taken.tolist() == [True, False]
i = d.decision_id[0]; a.number_input(key="x" + i).set_value(75.2); a.button(key="b" + i).click(); a.run(); assert not a.exception
d = pd.read_csv(p); assert abs(d.r_multiple[0] - 2) < .01, d.r_multiple; print("APP TEST PASSED")
for _ in range(20): d = pd.concat([d, d.iloc[[0]]])
d["decision_id"] = [str(x) for x in range(len(d))]; d.to_csv(p, index=False); a.run(); assert not a.exception; assert any("REGIME" in c.value for c in a.code); print("REVIEW OK")
