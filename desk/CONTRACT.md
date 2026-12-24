# App contract
Native window (pywebview) shows `desk/ui/index.html` (+ css/js beside it, NO build step, NO network, NO CDN: everything local).
JS gets data from `window.pywebview.api` once the `pywebviewready` event fires (all return promises); if absent (plain browser), it loads `sample_state.json`.
  get_state() -> state | refresh() -> state (slow, 5-30 s; may contain "error": "text") | set_settings({account, risk}) -> state | open_url(url)
state = {
 "generated": "2026-12-24T10:00", "data_to": "2026-12-23", "stale": false, "error": null,
 "settings": {"account": 12000, "risk": 1.0},                       // risk multiplies position sizes: 0.5, 1, 1.5
 "verdict": {"status": "not_proven"|"confirmed"|"failed", "headline": "...", "detail": "...",
    "tests": [{"period": "1990-2018", "label": "Built on", "sharpe": .8, "ret": .07, "maxdd": -.18, "months_up": .6, "trades_won": .4, "end100": 900, "null": .99}, ...]},
 "signals": [{"id": "CL=F", "name": "WTI crude oil", "cls": "Oil", "side": "LONG"|"SHORT"|"FLAT", "strength": 0..1, "weight": .35,   // share of account, signed
    "since": "2026-11-03", "price": 71.2, "chg": .012, "changed": true, "pnl": .021,           // changed = differs from yesterday; pnl = contribution since entry
    "micro": "MCL", "contract_usd": 7120, "contracts": 0.6,                                    // ideal contracts for this account; <0.5 means too small to trade
    "why": [{"model": "trend", "score": -1..1, "text": "Up 9% in 3 months"}]}],
 "series": {"CL=F": {"d": ["2026-01-02", ...], "p": [..], "w": [..]}},                        // ~2 years of price and signed weight
 "equity": {"d": [...], "v": [...], "sections": [{"from": "...", "label": "Built on"}]},     // simulated account from 100, full history, weekly points
 "paper": {"start": "2026-12-24", "d": [...], "v": [...], "value": 100.0, "today": 0.0, "maxdd": 0.0},   // true forward record since install
 "models": [{"id": "trend", "name": "Trend", "text": "one plain sentence", "sharpe": .6, "d": [...], "v": [...]}],
 "trades": [{"id": "CL=F", "name": "WTI crude oil", "side": "LONG", "in": "2026-10-01", "out": "2026-11-02"|null, "entry": 66.1, "exit": 70.0, "pnl": .012}],
 "risk": {"vol": .10, "gross": 2.1, "worst_day": -.03, "by_class": {"Oil": .2, ...}, "stress": [{"name": "Oil gaps down 25%", "pnl": -.04}]},
 "ships": [{"name": "Hormuz", "per_day": .6, "vs_normal": -.99, "alert": true, "data_to": "2026-12-20"}]
}

weight, contracts (signed), pnl and every risk figure already include the saved account and risk settings. tests[] also has vol and trades. by_class is longs minus shorts.
series[].c is the cumulative pretend result as a share of the account, risk included. settings.tour is true once the tour was seen.
