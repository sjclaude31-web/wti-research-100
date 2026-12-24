# wti-research-100

## Install the Mac app

Open Terminal, paste this, press Return:

```bash
cd /tmp && curl -fL -o wti-desk.zip "https://github.com/sjclaude31-web/wti-research-100/releases/download/mac-latest/WTI-Desk-$(uname -m).zip" && mkdir -p ~/Applications && rm -rf ~/Applications/"WTI Desk.app" && ditto -x -k wti-desk.zip ~/Applications && open ~/Applications/"WTI Desk.app"
```

**Windows:** download [WTI-Desk.exe](https://github.com/sjclaude31-web/wti-research-100/releases/download/windows-latest/WTI-Desk.exe) and double-click it. If a blue warning appears, choose More info, then Run anyway.

It runs the frozen models on live Yahoo prices and follows them with simulated money. **The models failed their unseen test**, so the signals are for watching, not trading. It never places orders. Paste the command again to update.

## What is here

WTI crude research: decision tools plus backtests. **No strategy here passed its own test; nothing here is trading advice.**

| Path | What it is |
|---|---|
| `desk/` | The Mac app: engine, frozen models, live price feed, interface |
| `crude_checklist.py` | Trade checklist, regime-break override, decision log, `review()` |
| `supply_news.py` | Chokepoint, SEC filing and news scanner |
| `wti_engine.py` | Carry signal and position monitor (signals only, sends no orders) |
| `oil_desk.py`, `capiq_news.py` | Earlier tools |
| `research/RESULTS.md` | Backtest results, including the failed out-of-sample tests |
| `research/s3/` | Forward-curve, spread, positioning and inventory tests (no usable edge) |

Set the `WTI_DIR` environment variable to the folder where logs should be saved (default: current folder).

Reproduce the research:

```bash
pip install pandas numpy scipy statsmodels requests
python data/fetch_prices.py && python data/fetch_portwatch.py
cd research && python build_data.py && python dev_run.py && python holdout_run.py && python tanker_test.py
```
