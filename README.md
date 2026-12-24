# wti-research-100

## Run the app

**Mac:** open Terminal, paste this, and press Return. Next time, just double-click `start_mac.command` in the `WTI-desk` folder in your home folder.

```bash
mkdir -p ~/WTI-desk && curl -fsSL https://github.com/sjclaude31-web/wti-research-100/archive/refs/heads/main.tar.gz | tar xz --strip-components=1 -C ~/WTI-desk && open ~/WTI-desk && ~/WTI-desk/start_mac.command
```

Pasting it again updates the app and keeps your log.

**Windows:** green **Code** button, **Download ZIP**, extract it, and double-click `start_windows.bat`.

Your trade log is saved in the `my_data` folder, which git ignores.

## What is here

WTI crude research: decision tools plus backtests. **No strategy here passed its own test; nothing here is trading advice.**

| Path | What it is |
|---|---|
| `crude_checklist.py` | Trade checklist, regime-break override, decision log, `review()` |
| `supply_news.py` | Chokepoint, SEC filing and news scanner |
| `wti_engine.py` | Carry signal and position monitor (signals only, sends no orders) |
| `oil_desk.py`, `capiq_news.py` | Earlier tools |
| `research/RESULTS.md` | Backtest results, including the failed out-of-sample test |

Set the `WTI_DIR` environment variable to the folder where logs should be saved (default: current folder).

Reproduce the research:

```bash
pip install pandas numpy scipy statsmodels requests
python data/fetch_prices.py && python data/fetch_portwatch.py
cd research && python build_data.py && python dev_run.py && python holdout_run.py && python tanker_test.py
```
