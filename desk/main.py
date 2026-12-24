"""WTI Desk: native window around the automatic model. It never places orders."""
import os, sys, json, threading, webbrowser
HERE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "research")]
import engine

class Api:
    def __init__(self): self._lock = threading.Lock()
    def get_state(self):
        with self._lock: return json.loads(json.dumps(engine.state(refresh=False), default=str))
    def refresh(self):
        with self._lock: return json.loads(json.dumps(engine.state(refresh=True), default=str))
    def set_settings(self, s):
        with self._lock:
            engine.save_settings(s or {}); return json.loads(json.dumps(engine.state(refresh=False), default=str))
    def open_url(self, url):
        if str(url).startswith("https://"): webbrowser.open(str(url))

def selftest():
    """Used by the build: the packaged app must compute a full state from made-up prices, offline."""
    s = engine.state(refresh=False, demo=True); assert s["error"] is None and len(s["signals"]) >= 20 and s["equity"]["v"], s["error"]
    assert os.path.exists(os.path.join(HERE, "ui", "index.html")); print("SELFTEST OK", len(s["signals"]), "markets")

if __name__ == "__main__":
    if "--selftest" in sys.argv: selftest(); sys.exit(0)
    import webview
    w = webview.create_window("WTI Desk", os.path.join(HERE, "ui", "index.html"), js_api=Api(), width=1240, height=820, min_size=(960, 640))
    if "--smoke" in sys.argv:                                  # open the real window, check the page drew, then quit
        def check():
            import time; r = ""
            for _ in range(40):
                time.sleep(1); r = w.evaluate_js("document.body.innerText") or ""
                if "WTI" in r and len(r) > 200: break
            print("SMOKE", "OK" if len(r) > 200 else "FAILED", repr(r[:400])); open(os.environ.get("SMOKE_OUT", "smoke.txt"), "w").write(r); os._exit(0 if len(r) > 200 else 1)
        webview.start(check)
    else: webview.start()
