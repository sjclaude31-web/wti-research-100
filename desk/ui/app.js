/* WTI Desk interface. Plain JavaScript, no dependencies. Data shape: see ../CONTRACT.md */
(() => {
'use strict';
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const WTI = 'CL=F', DAY = 864e5, HALF = 0.5;
const TARGET = { sharpe: 2, trades_won: .65 }; // what this trader asked for

/* ---------- formatting ---------- */
const esc = s => String(s ?? '').replace(/[&<>"'`]/g, c => '&#' + c.charCodeAt(0) + ';');
const ok = x => typeof x === 'number' && Number.isFinite(x);
const num = x => { if (x === null || x === undefined || x === '') return null; x = +x; return Number.isFinite(x) ? x : null; };
const arr = x => Array.isArray(x) ? x : [];
const fix = (x, dp) => x.toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp }).replace('-', '−');
const pct = (x, dp = 1, sign) => { if (!ok(x)) return '–'; const v = +(x * 100).toFixed(dp) || 0; return (sign && v > 0 ? '+' : '') + fix(v, dp) + '%'; };
const share = x => { x = Math.abs(x); return x && x < .01 ? 'under 1%' : pct(x, 0); };
const usd = (x, sign) => { if (!ok(x)) return '–'; const v = Math.round(x) || 0; return (v < 0 ? '−' : sign && v > 0 ? '+' : '') + '$' + Math.abs(v).toLocaleString('en-US'); };
const kusd = x => x >= 1e6 ? '$' + +(x / 1e6).toFixed(1) + 'M' : x >= 1e4 ? '$' + +(x / 1e3).toFixed(1) + 'k' : usd(x);
const px = x => { if (!ok(x)) return '–'; const a = Math.abs(x); return fix(x, a >= 5000 ? 0 : a >= 10 ? 2 : a >= .1 ? 4 : 6); };
const price = (id, x) => (id === WTI ? '$' : '') + px(x);
const cts = x => x < .01 ? 'under 0.01' : x < 1 ? x.toFixed(2) : x < 10 ? x.toFixed(1) : Math.round(x).toLocaleString('en-US');
const T = d => Date.parse(String(d ?? '').slice(0, 10) + 'T00:00:00Z');
const MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
const date = (d, year = true) => { const t = typeof d === 'number' ? d : T(d); if (!Number.isFinite(t)) return '–'; const x = new Date(t); return x.getUTCDate() + ' ' + MON[x.getUTCMonth()] + (year ? ' ' + x.getUTCFullYear() : ''); };
const plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's');
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const SIDE = { LONG: ['long', 'Long'], SHORT: ['short', 'Short'], FLAT: ['flat', 'Flat'] };
const CLASS = { Ags: 'Farm goods', FX: 'Currencies', Equity: 'Shares', Bond: 'Bonds' };
const clsName = c => CLASS[c] || c;
const stance = side => { const [c, w] = SIDE[side] || SIDE.FLAT; return `<span class="st ${c}"><i aria-hidden="true"></i>${w}</span>`; };
const sideOf = w => w > 0 ? 'LONG' : w < 0 ? 'SHORT' : 'FLAT';
const WARN = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.6 15 14H1z" fill="var(--warn)"/><path d="M8 6v4M8 11.6v.6" stroke="#191919" stroke-width="1.6" stroke-linecap="round"/></svg>';
const empty = (t, d) => `<div class="empty"><b>${esc(t)}</b>${esc(d)}</div>`;

/* ---------- state ---------- */
const S = { st: null, view: 'today', cls: 'All', flats: false, open: null, acct: 0, risk: 1, busy: false, loading: false, t0: 0, sample: false, callError: null, fatal: null,
  zoom: null, on: new Set(), tf: 'all', sort: ['in', -1], show: 25, span: 365, saving: 0, dismissed: null };
let api = null;

function tidy(raw) {
  const o = x => x && typeof x === 'object' && !Array.isArray(x) ? x : {}, s = o(raw);
  const pairs = (q, keys) => { q = o(q); const d = arr(q.d), out = { d: [], t: [] }; keys.forEach(k => out[k] = []);
    d.forEach((x, i) => { const t = T(x), v = num(arr(q[keys[0]])[i]); if (Number.isFinite(t) && v !== null) { out.d.push(x); out.t.push(t); keys.forEach(k => out[k].push(num(arr(q[k])[i]) ?? 0)); } }); return out; };
  const v = o(s.verdict), p = o(s.paper), r = o(s.risk), series = {};
  Object.entries(o(s.series)).forEach(([k, q]) => series[k] = pairs(q, ['p', 'w']));
  return {
    generated: s.generated, data_to: s.data_to, stale: !!s.stale, error: s.error ? String(s.error) : null,
    settings: { account: num(o(s.settings).account) || 10000, risk: num(o(s.settings).risk) || 1 },
    verdict: { status: v.status, headline: v.headline || '', detail: v.detail || '', tests: arr(v.tests).map(t => { const c = { ...o(t) }; METRICS.forEach(([k]) => c[k] = num(c[k])); return c; }) },
    signals: arr(s.signals).filter(x => x && x.id).map(x => ({ ...x, id: String(x.id), name: x.name || x.id, cls: x.cls || 'Other', side: SIDE[x.side] ? x.side : 'FLAT', strength: num(x.strength) || 0, weight: num(x.weight) || 0, price: num(x.price), chg: num(x.chg), pnl: num(x.pnl), contract_usd: num(x.contract_usd), contracts: Math.abs(num(x.contracts) || 0), why: arr(x.why).filter(Boolean).map(w => ({ ...w, score: clamp(num(w.score) || 0, -1, 1) })) })),
    series, equity: { ...pairs(s.equity, ['v']), sections: arr(o(s.equity).sections).filter(x => x && Number.isFinite(T(x.from))) },
    paper: { ...pairs(p, ['v']), start: p.start, value: num(p.value), today: num(p.today), maxdd: num(p.maxdd) },
    models: arr(s.models).filter(m => m && m.id).map((m, i) => ({ id: String(m.id), name: m.name || m.id, text: m.text || '', sharpe: num(m.sharpe), color: i < 7 ? `var(--m${i})` : 'var(--flat)', ...pairs(m, ['v']) })),
    trades: arr(s.trades).filter(t => t && t.id).map(t => ({ ...t, id: String(t.id), name: t.name || t.id, entry: num(t.entry), exit: num(t.exit), pnl: num(t.pnl) })),
    risk: { vol: num(r.vol), gross: num(r.gross), worst_day: num(r.worst_day), by_class: o(r.by_class), stress: arr(r.stress).filter(Boolean).map(x => ({ name: x.name, pnl: num(x.pnl) })) },
    ships: arr(s.ships).filter(Boolean).map(x => ({ ...x, per_day: num(x.per_day), vs_normal: num(x.vs_normal) }))
  };
}
const hasData = s => !!s && !!(s.signals.length || s.equity.t.length);
/* Server figures are for the saved settings; these rescale them to the sliders at once. */
const kr = () => S.risk / S.st.settings.risk;
const contracts = x => x.contracts * S.acct / S.st.settings.account * kr();
const active = () => S.st.signals.filter(x => x.side !== 'FLAT');
const allSmall = () => active().length > 1 && active().every(x => contracts(x) < HALF);
const ranked = () => [...S.st.signals].sort((a, b) => (b.id === WTI) - (a.id === WTI) || (a.side === 'FLAT') - (b.side === 'FLAT') || Math.abs(b.weight) - Math.abs(a.weight));
const modelName = id => S.st.models.find(m => m.id === id)?.name || String(id ?? '').replace(/^./, c => c.toUpperCase());
const VERDICT = { not_proven: 'Not proven', confirmed: 'Held up on unseen data', failed: 'Failed its test' };
const verdictWord = () => VERDICT[S.st.verdict.status] || 'Not tested yet';

/* ---------- charts ---------- */
let charts = [];
const draw = (host, fn) => { if (!host) return; const run = () => fn(host, Math.max(200, host.clientWidth)); charts.push({ host, run }); run(); };
const redraw = id => charts.find(c => c.host.id === id && c.host.isConnected)?.run();
let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { hideTip(); charts = charts.filter(c => c.host.isConnected); charts.forEach(c => c.run()); }, 60); });
const tip = $('#tip'), hideTip = () => { tip.hidden = true; };
function showTip(x, y, html) { tip.innerHTML = html; tip.hidden = false; const b = tip.getBoundingClientRect(); tip.style.left = clamp(x + 14 + b.width > innerWidth - 8 ? x - b.width - 14 : x + 14, 8, innerWidth) + 'px'; tip.style.top = clamp(y - b.height - 10, 8, innerHeight - b.height - 8) + 'px'; }
const tipRow = (v, label, color) => `<div>${color ? `<i style="background:${color}"></i>` : ''}<b>${esc(v)}</b><span>${esc(label)}</span></div>`;
const near = (t, x) => { let a = 0, b = t.length - 1; while (a < b) { const m = (a + b) >> 1; if (t[m] < x) a = m + 1; else b = m; } return a && x - t[a - 1] < t[a] - x ? a - 1 : a; };
function ticks(a, b, n) { const s = (b - a) / n || 1, p = 10 ** Math.floor(Math.log10(s)), q = [1, 2, 2.5, 5, 10].find(k => k * p >= s * .999) * p, o = []; for (let v = Math.ceil(a / q - 1e-9) * q; v <= b + q * 1e-9; v += q) o.push(+v.toPrecision(10) || 0); return o; }
function logTicks(a, b) { const o = []; for (let k = -2; k < 9; k++) for (const m of [1, 2, 5]) { const v = m * 10 ** k; if (v >= a && v <= b) o.push(v); } return o.length > 2 ? o : ticks(a, b, 4).filter(v => v > 0); }
function timeTicks(a, b, w) {
  const n = Math.max(2, w / 80), m = (b - a) / (30.44 * DAY), step = [1, 2, 3, 6, 12, 24, 60, 120, 240].find(s => m / s <= n) || 240, o = [], d = new Date(a);
  for (let i = Math.ceil((d.getUTCFullYear() * 12 + d.getUTCMonth()) / step) * step; ; i += step) { const t = Date.UTC(Math.floor(i / 12), i % 12, 1); if (t > b) break; if (t >= a) o.push([t, i % 12 === 0 ? String(i / 12) : MON[i % 12]]); }
  return o.length < 2 ? [[a, date(a, false)], [b, date(b, false)]] : o;
}
const path = (xs, ys) => { let s = ''; for (let i = 0; i < xs.length; i++) s += (i ? 'L' : 'M') + xs[i].toFixed(1) + ' ' + ys[i].toFixed(1); return s; };
const runs = w => { const o = []; w.forEach((v, i) => { const g = Math.sign(v), l = o[o.length - 1]; if (l && l.g === g) l.b = i; else o.push({ g, a: i, b: i }); }); return o; };

/* one-year strip: up = long, down = short, height = size */
function ribbon(id) {
  const q = S.st.series[id]; if (!q || q.w.length < 2) return '';
  const w = q.w.slice(-252), n = w.length, m = Math.max(...w.map(Math.abs)) || 1;
  const area = g => { let s = 'M0 9'; w.forEach((v, i) => { const y = (9 - (Math.sign(v) === g ? v / m * 8 : 0)).toFixed(1); s += `L${i} ${y}L${i + 1} ${y}`; }); return s + `L${n} 9Z`; };
  return `<svg class="ribbon" viewBox="0 0 ${n} 18" preserveAspectRatio="none" aria-hidden="true"><path d="${area(1)}" fill="var(--long)"/><path d="${area(-1)}" fill="var(--short)"/><path d="M0 9H${n}" stroke="var(--axis)" vector-effect="non-scaling-stroke"/></svg>`;
}

/* pointer and keyboard crosshair shared by all line charts */
function crosshair(host, { n, xAt, at, show, hide, label }) {
  const el = $('svg', host); let i = -1;
  host.tabIndex = 0; host.setAttribute('role', 'group'); host.setAttribute('aria-label', label + '. Use left and right arrow keys to read values.');
  const go = (k, y) => { i = clamp(k, 0, n - 1); const r = el.getBoundingClientRect(); show(i, r.left + xAt(i), y ?? r.top + 60); };
  host.onpointermove = e => { const r = el.getBoundingClientRect(); go(at(e.clientX - r.left), e.clientY); };
  host.onpointerleave = host.onblur = () => { hideTip(); hide(); };
  host.onkeydown = e => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); go(i < 0 ? n - 1 : i + d * (e.shiftKey ? Math.ceil(n / 20) : 1)); } };
}

const priceChart = (id, span, height, full) => (host, W) => {
  const q = S.st.series[id], n = q ? q.t.length : 0;
  if (n < 2) { host.innerHTML = empty('No price history yet', 'It appears after the next refresh.'); return; }
  const end = q.t[n - 1], s = Math.min(n - 2, Math.max(0, q.t.findIndex(t => t >= end - span * DAY))), t = q.t.slice(s), p = q.p.slice(s), w = q.w.slice(s), N = t.length;
  const R = 52, top = 8, H = height, sh = full ? 46 : 0, base = H - 20 - (sh ? sh + 14 : 0), pw = W - R;
  let lo = Math.min(...p), hi = Math.max(...p); const pad = (hi - lo || Math.abs(hi) * .02 || 1) * .08; lo -= pad; hi += pad;
  const X = v => (v - t[0]) / (t[N - 1] - t[0] || 1) * pw, Y = v => top + (hi - v) / (hi - lo) * (base - top);
  const xs = t.map(X), mw = Math.max(...w.map(Math.abs)) || 1, mid = H - 20 - sh / 2; let g = '';
  runs(w).forEach(r => { if (!r.g) return; const a = xs[r.a], b = xs[Math.min(N - 1, r.b + 1)]; g += `<rect x="${a.toFixed(1)}" y="${top}" width="${Math.max(1, b - a).toFixed(1)}" height="${base - top}" fill="var(--${r.g > 0 ? 'long' : 'short'})" opacity=".15"/>`; });
  const tk = ticks(lo, hi, full ? 5 : 3), dp = Math.min(6, Math.max(0, ...tk.map(v => (String(v).split('.')[1] || '').length)));
  tk.forEach(v => g += `<path class="grid" d="M0 ${Y(v)}H${pw}"/><text x="${pw + 7}" y="${Y(v) + 4}">${fix(v, dp)}</text>`);
  timeTicks(t[0], t[N - 1], pw).forEach(([v, l]) => { const x = X(v); if (x < pw - 8) g += `<text x="${x}" y="${H - 4}" text-anchor="${x < 12 ? 'start' : 'middle'}">${l}</text>`; });
  if (sh) {
    const bar = k => { let d = ''; w.forEach((v, i) => { if (Math.sign(v) === k && i < N - 1) d += `M${xs[i].toFixed(1)} ${mid}V${(mid - v / mw * (sh / 2 - 2)).toFixed(1)}H${xs[i + 1].toFixed(1)}V${mid}Z`; }); return d; };
    g += `<path d="${bar(1)}" fill="var(--long)"/><path d="${bar(-1)}" fill="var(--short)"/><path class="axis" d="M0 ${mid}H${pw}"/><text x="${pw + 7}" y="${mid - 3}">Size</text><text x="${pw + 7}" y="${mid + 10}">held</text>`;
  }
  g += `<path class="ln" stroke="var(--ink)" d="${path(xs, p.map(Y))}"/><circle class="dot" cx="${xs[N - 1]}" cy="${Y(p[N - 1])}" r="4.5" fill="var(--ink)"/>`;
  host.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">${g}<g class="cr" visibility="hidden"><path class="cross" d="M0 ${top}V${H - 20}"/><circle class="dot" r="4.5" fill="var(--ink)"/></g></svg>`;
  const cr = $('.cr', host);
  crosshair(host, { n: N, xAt: i => xs[i], at: x => near(xs, x), hide: () => cr.setAttribute('visibility', 'hidden'), label: 'Price chart with simulated long and short periods shaded',
    show: (i, x, y) => { cr.setAttribute('visibility', 'visible'); cr.setAttribute('transform', `translate(${xs[i]} 0)`); cr.lastChild.setAttribute('cy', Y(p[i]));
      showTip(x, y, `<p>${date(t[i])}</p>` + tipRow(price(id, p[i]), 'price') + `<div>${stance(sideOf(w[i]))}${w[i] ? `<span>${share(w[i])} of account</span>` : ''}</div>`); } });
};

const ALL = 'All models together';
const lineSeries = () => [{ id: '', name: ALL, color: 'var(--ink)', t: S.st.equity.t, v: S.st.equity.v }, ...S.st.models.filter(m => S.on.has(m.id) && m.t.length > 1)];
function equityChart(host, W) {
  const eq = S.st.equity; if (eq.t.length < 2) { host.innerHTML = empty('No simulated history yet', 'Refresh to run the models over past prices.'); return; }
  const [a, b] = S.zoom || [eq.t[0], eq.t[eq.t.length - 1]], R = 50, top = 26, h1 = 290, dTop = h1 + 34, h2 = 74, H = dTop + h2 + 22, w = W - R;
  const X = v => (v - a) / (b - a) * w, inv = x => a + x / w * (b - a);
  const cut = q => { const i0 = q.t.findIndex(t => t >= a); let i1 = q.t.length; while (i1 && q.t[i1 - 1] > b) i1--; if (i0 < 0 || i1 - i0 < 2) return null; const z = q.v[i0] || 1; return { ...q, t: q.t.slice(i0, i1), v: q.v.slice(i0, i1).map(v => Math.max(1e-6, v / z * 100)) }; };
  const M = cut(lineSeries()[0]); if (!M) { host.innerHTML = empty('Nothing in this range', 'Choose a longer range.'); return; }
  const list = [M, ...lineSeries().slice(1).map(cut).filter(Boolean)];
  let lo = Infinity, hi = 0; list.forEach(q => q.v.forEach(v => { if (v < lo) lo = v; if (v > hi) hi = v; })); lo *= .97; hi *= 1.04;
  const ly = Math.log(hi / lo), Y = v => top + Math.log(hi / v) / ly * (h1 - top); let g = '', pk = 0;
  const dd = M.v.map(v => { pk = Math.max(pk, v); return v / pk - 1; }), dl = Math.min(-.01, ...dd), DY = v => dTop + v / dl * h2;
  eq.sections.forEach((s, i) => { const nx = eq.sections[i + 1], f = Math.max(a, i ? T(s.from) : a), e = Math.min(b, nx ? T(nx.from) : b); if (e <= f) return; const x = X(f), ww = X(e) - x;
    if (i % 2) g += `<rect x="${x}" y="0" width="${ww}" height="${dTop + h2}" fill="var(--wash)"/>`; if (i && T(s.from) > a) g += `<path class="axis" d="M${x} 0V${dTop + h2}"/>`;
    if (ww > String(s.label).length * 6.6 + 10) g += `<text class="lab" x="${x + 6}" y="13">${esc(s.label)}</text>`; });
  logTicks(lo, hi).forEach(v => g += `<path class="grid" d="M0 ${Y(v)}H${w}"/><text x="${w + 9}" y="${Y(v) + 4}">${v.toLocaleString('en-US')}</text>`);
  ticks(dl, 0, 2).forEach(v => g += `<path class="${v ? 'grid' : 'axis'}" d="M0 ${DY(v)}H${w}"/><text x="${w + 9}" y="${DY(v) + 4}">${pct(v, dl > -.02 ? 1 : 0)}</text>`);
  g += `<text class="lab" x="0" y="${dTop - 9}">Fall from the previous high</text>`;
  timeTicks(a, b, w).forEach(([v, l]) => { const x = X(v); g += `<text x="${x}" y="${H - 5}" text-anchor="${x < 14 ? 'start' : x > w - 14 ? 'end' : 'middle'}">${l}</text>`; });
  const xs = M.t.map(X), dp = path(xs, dd.map(DY));
  g += `<path d="${dp}L${xs[xs.length - 1]} ${dTop}L${xs[0]} ${dTop}Z" fill="var(--ink)" opacity=".12"/><path class="ln" style="stroke-width:1.25" stroke="var(--ink2)" d="${dp}"/>`;
  [...list].reverse().forEach(q => { const k = q.t.length - 1; g += `<path class="ln" stroke="${q.color}" d="${path(q.t.map(X), q.v.map(Y))}"/><circle class="dot" cx="${X(q.t[k])}" cy="${Y(q.v[k])}" r="4.5" fill="${q.color}"/>`; });
  host.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">${g}<rect class="br" y="0" height="${dTop + h2}" fill="var(--focus)" opacity=".16" visibility="hidden"/><path class="cross" d="M0 0V${dTop + h2}" visibility="hidden"/></svg>`;
  const cr = $('.cross', host), br = $('.br', host); let from = null, x1 = 0;
  crosshair(host, { n: M.t.length, xAt: i => xs[i], at: x => near(xs, x), hide: () => cr.setAttribute('visibility', 'hidden'), label: 'Simulated account over time, with falls from the previous high below',
    show: (i, x, y) => { cr.setAttribute('visibility', 'visible'); cr.setAttribute('transform', `translate(${xs[i]} 0)`);
      if (from !== null && Math.abs(x1 - from) > 8) { const A = inv(Math.min(from, x1)), B = inv(Math.max(from, x1)); return showTip(x, y, `<p>${date(A)} to ${date(B)}</p>` + tipRow(pct(M.v[near(M.t, B)] / M.v[near(M.t, A)] - 1, 1, true), 'change') + '<p style="margin:4px 0 0">Release to zoom in</p>'); }
      showTip(x, y, `<p>${date(M.t[i])}</p>` + list.map(q => tipRow(fix(q.v[near(q.t, M.t[i])], 0), q.name, q.color)).join('') + tipRow(pct(dd[i]), 'from previous high')); } });
  const lx = e => clamp(e.clientX - host.getBoundingClientRect().left, 0, w), mv = host.onpointermove, stop = () => { from = null; br.setAttribute('visibility', 'hidden'); };
  host.onpointerdown = e => { if (e.button) return; from = x1 = lx(e); host.setPointerCapture(e.pointerId); };
  host.onpointermove = e => { if (from !== null) { x1 = lx(e); br.setAttribute('visibility', 'visible'); br.setAttribute('x', Math.min(from, x1)); br.setAttribute('width', Math.abs(x1 - from)); } mv(e); };
  host.onpointerup = () => { if (from === null) return; const A = inv(Math.min(from, x1)), B = inv(Math.max(from, x1)), far = Math.abs(x1 - from) > 8; stop(); if (!far) return; if (B - A > 60 * DAY) { hideTip(); setZoom([A, B]); } else toast('That range is too short to zoom into'); };
  host.onpointercancel = stop; host.ondblclick = () => setZoom(null);
}
function paperChart(host, W) {
  const q = S.st.paper, H = 70, n = q.t.length, lo = Math.min(100, ...q.v), hi = Math.max(100, ...q.v), sp = hi - lo || 1, k = S.acct / 100;
  const X = i => 6 + i / (n - 1) * (W - 12), Y = v => 7 + (hi - v) / sp * (H - 14);
  host.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path class="axis" d="M0 ${Y(100)}H${W}"/><path class="ln" stroke="var(--ink)" d="${path(q.v.map((_, i) => X(i)), q.v.map(Y))}"/><circle class="dot" r="4.5" fill="var(--ink)"/></svg>`;
  const c = $('.dot', host), put = i => { c.setAttribute('cx', X(i)); c.setAttribute('cy', Y(q.v[i])); }; put(n - 1);
  crosshair(host, { n, xAt: X, at: x => Math.round((x - 6) / (W - 12) * (n - 1)), hide: () => put(n - 1), label: 'Simulated account value since you installed the app', show: (i, x, y) => { put(i); showTip(x, y, `<p>${date(q.t[i])}</p>` + tipRow(usd(q.v[i] * k), pct(q.v[i] / 100 - 1, 1, true) + ' since start')); } });
}

/* ---------- shared pieces ---------- */
const signOf = x => x.side === 'LONG' ? 1 : x.side === 'SHORT' ? -1 : 0;
function beam(x) {
  const bar = v => { const a = Math.abs(v) * 50; return `<div class="track" aria-hidden="true">${a > .5 ? `<u class="${v > 0 ? 'r' : 'l'}" style="width:${a}%"></u>` : ''}</div>`; };
  const pull = v => Math.abs(v) < .1 ? 'neutral' : 'leans ' + (v > 0 ? 'long' : 'short'), all = clamp(signOf(x) * x.strength, -1, 1);
  if (!x.why.length) return empty('No model readings', 'They appear after the next refresh.');
  return `<div class="beam"><div class="beam-ends" aria-hidden="true"><span><i style="font-style:normal">Short</i><i style="font-style:normal">Long</i></span></div>` +
    x.why.map(w => `<div class="beam-row"><b>${esc(modelName(w.model))}</b>${bar(w.score)}<p><span class="vh">${pull(w.score)}. </span>${esc(w.text)}</p></div>`).join('') +
    `<div class="beam-row all"><b>Together</b>${bar(all)}<span class="vh">${pull(all)}</span></div></div>`;
}
function agreement(x) { // who is behind the lean
  const g = signOf(x), n = x.why.length; if (!g || n < 2) return '';
  const w = x.why.filter(q => q.score * g >= .1), no = x.why.filter(q => q.score * g <= -.1);
  if (no.length) return 'The models disagree.'; if (w.length === n) return n === 2 ? 'Both models agree.' : `All ${n} models agree.`;
  return w.length === 1 ? `This rests on one model, ${esc(modelName(w[0].model))}.` : w.length ? `${w.length} of ${n} models are behind it, the rest are neutral.` : '';
}
const strengthWord = s => s < .34 ? 'weak' : s < .67 ? 'moderate' : 'strong';
function sizing(x) {
  const c = contracts(x), m = esc(x.micro || 'contract');
  if (x.side === 'FLAT' || !c) return { ok: false, short: 'No position', word: 'No position', text: 'The models see no clear lean here, so there is nothing to size.' };
  if (c < HALF) return { ok: false, short: 'Too small', word: 'Too small to trade', text: `The simulation holds ${cts(c)} of one ${m} contract. A whole one is about ${Math.max(2, Math.round(1 / c)).toLocaleString('en-US')} times too big for ${usd(S.acct)}.` };
  const n = Math.round(c), r = n / c; return { ok: true, short: `${n.toLocaleString('en-US')} ${m}`, word: `${n.toLocaleString('en-US')} ${m} ${n === 1 ? 'contract' : 'contracts'}`, text: `The exact figure is ${cts(c)}. ${Math.abs(r - 1) < .08 ? 'Rounding makes little difference.' : `Rounding makes it ${pct(Math.abs(r - 1), 0)} ${r > 1 ? 'bigger' : 'smaller'} than the models’ size.`}` };
}
function since(x) { if (x.side === 'FLAT' || !x.since) return ''; const d = Math.max(0, Math.round((T(S.st.data_to) - T(x.since)) / DAY)); return `since ${date(x.since)}${d ? `, ${plural(d, 'day')}` : ''}`; }
function change(x) {
  const w = S.st.series[x.id]?.w || [], b = w[w.length - 1], a = w[w.length - 2], B = SIDE[x.side][1].toLowerCase(); if (w.length < 2) return 'Now ' + B;
  const A = SIDE[sideOf(a)][1]; if (A.toLowerCase() !== B) return `${A} to ${B}`; if (x.side === 'FLAT') return 'Now flat';
  return Math.abs(b - a) < .005 ? `Still ${B}, size adjusted` : `Still ${B}, size ${Math.abs(b) > Math.abs(a) ? 'up' : 'down'} from ${share(a)} to ${share(b)}`;
}
const keyLS = `<span class="keys"><span class="key"><i style="background:var(--long);opacity:.45"></i>Simulated long</span><span class="key"><i style="background:var(--short);opacity:.45"></i>Simulated short</span></span>`;
const seg = (name, items, cur) => `<div class="chips" role="group" aria-label="${name}">${items.map(([v, l]) => `<button type="button" data-${name.toLowerCase()}="${esc(v)}" aria-pressed="${String(v) === String(cur)}">${esc(l)}</button>`).join('')}</div>`;

/* ---------- views ---------- */
const V = {};
function verdictBand() {
  const v = S.st.verdict, bad = v.status === 'failed', t = v.tests.filter(q => ok(q.end100));
  const nums = t.length ? `<ul class="spent" aria-label="What $100 became in each test">${t.map((q, i) => `<li class="${i === t.length - 1 && i ? 'last' : ''}"><b>$100 → ${usd(q.end100)}</b>${esc(q.label)}<br>${esc(q.period)}</li>`).join('')}</ul>` : '';
  return `<section class="verdict${bad ? '' : ' quiet'}"><div class="t"><h1>${bad ? WARN : ''}<span>${esc(v.headline || verdictWord())}</span></h1>${bad ? `<p>What follows is what the models think, tracked with pretend money. It is something to watch, not to copy.</p>` : ''}<button type="button" class="link" data-go="record" style="margin-top:8px">See the tests</button></div>${bad ? nums : ''}</section>`;
}
V.today = el => {
  const s = S.st, x = s.signals.find(q => q.id === WTI), p = s.paper;
  let h = verdictBand();
  if (x) {
    const z = sizing(x);
    h += `<section class="hero"><div><div class="muted">WTI crude oil: the models’ view</div><h2 class="view">${stance(x.side)}</h2>
      <p class="say">${x.side === 'FLAT' ? 'The models see no clear lean in crude.' : `A ${strengthWord(x.strength)} lean ${since(x)}. ${agreement(x)}${ok(x.pnl) ? ` The pretend position has ${x.pnl >= 0 ? 'made' : 'lost'} ${usd(Math.abs(x.pnl) * S.acct)} so far.` : ''}`}</p>${beam(x)}</div>
      <div class="hero-r"><div class="price"><b>${price(x.id, x.price)}</b><span class="muted">a barrel, ${pct(x.chg, 1, true)} on the day</span><button class="link" type="button" data-open="${esc(x.id)}">More detail</button></div>
      <div class="chart" id="c-hero"></div><div style="margin-top:6px">${keyLS}</div>
      ${allSmall() ? '' : `<div class="hero-size"><b>${z.word}</b> <span class="muted">${x.side === 'FLAT' ? '' : `at ${usd(S.acct)}. `}${z.text}</span></div>`}</div></section>`;
  } else h += `<section class="hero"><div><h2 class="view">Crude</h2>${empty('No crude oil reading', 'The last run did not produce one. Refresh to try again.')}</div></section>`;
  const others = ranked().filter(q => q.id !== WTI), cl = ['All', ...new Set(others.map(q => q.cls))]; if (!cl.includes(S.cls)) S.cls = 'All';
  const pick = others.filter(q => S.cls === 'All' || q.cls === S.cls), act = pick.filter(q => q.side !== 'FLAT'), fl = pick.filter(q => q.side === 'FLAT'), tiny = allSmall(), nz = tiny ? ' nosz' : '';
  const row = q => { const z = sizing(q); return `<li><button type="button" class="row${nz}" data-open="${esc(q.id)}"><div><b>${esc(q.name)}</b><small class="num">${px(q.price)} <span>${pct(q.chg, 1, true)}</span></small></div><div>${stance(q.side)}</div><div>${ribbon(q.id)}</div><div class="r num">${q.side === 'FLAT' ? '–' : share(q.weight * kr())}</div>${tiny ? '' : `<div class="r${z.ok ? '' : ' muted'}">${z.short}</div>`}</button></li>`; };
  h += `<div class="cols block"><section><div class="head"><h2>Other markets the models are watching</h2>${others.length ? seg('Class', cl.map(c => [c, clsName(c)]), S.cls) : ''}</div>`;
  if (tiny) h += `<p class="note">Every position, crude included, is too small for a ${usd(S.acct)} account: none reaches half a contract. <button type="button" class="link" data-go="risk">See sizes</button></p>`;
  h += others.length ? `<div class="row rowhead${nz}" aria-hidden="true"><div>Largest first</div><div>View</div><div>Past year</div><div class="r">Of account</div>${tiny ? '' : `<div class="r">For ${kusd(S.acct)}</div>`}</div><ul class="rows">${act.map(row).join('')}${S.flats ? fl.map(row).join('') : ''}</ul>${act.length ? '' : empty('No positions here', 'The models are flat in these markets.')}${fl.length ? `<button type="button" class="link more" id="flats" aria-expanded="${S.flats}">${S.flats ? 'Hide' : 'Show'} ${plural(fl.length, 'flat market')}</button>` : ''}` : empty('No other markets yet', 'Refresh to run the models.');
  const ch = ranked().filter(q => q.changed), t = p.value ?? p.v[p.v.length - 1];
  h += `</section><div class="asides"><section><h2>Simulated account</h2>${ok(t) && p.t.length ? `<div class="big">${usd(t / 100 * S.acct)}</div><p class="muted sm">${p.t.length > 1 ? `${pct(t / 100 - 1, 1, true)} from ${usd(S.acct)} on ${date(p.start || p.d[0])}. ${pct(p.today, 1, true)} on the last day.` : `Started ${date(p.start || p.d[0])}. The line begins with the next day of prices.`}</p>${p.t.length > 1 ? `<div class="chart" id="c-paper" style="margin-top:10px"></div>` : ''}<p class="hint">Pretend money, followed forward from the day you installed this.</p>` : empty('Not started', 'It starts with the first refresh and records every day after that.')}</section>
    <section><h2>Changed since yesterday</h2>${ch.length ? `<ul class="chg">${ch.map(q => `<li><button type="button" data-open="${esc(q.id)}"><b>${esc(q.name)}</b><div class="muted sm">${change(q)}</div></button></li>`).join('')}</ul>` : `<p class="muted">${s.signals.length ? 'Nothing. Every view is the same as the day before.' : 'No readings to compare yet.'}</p>`}</section></div></div>`;
  el.innerHTML = h;
  draw($('#c-hero'), priceChart(WTI, 365, 236)); if (p.t.length > 1) draw($('#c-paper'), paperChart);
};

const METRICS = [
  ['end100', '$100 became', 'What $100 at the start of the period turned into.', v => usd(v)],
  ['sharpe', 'Sharpe ratio', 'Return earned for each unit of ups and downs. Below 0 lost money; above 1 is good.', v => fix(v, 2)],
  ['ret', 'Return a year', 'Average yearly gain or loss after trading costs.', v => pct(v)],
  ['maxdd', 'Worst fall', 'The biggest drop from a high point.', v => pct(v)],
  ['vol', 'Normal yearly swing', 'How far a typical year moves, up or down.', v => pct(v)],
  ['months_up', 'Months in profit', 'Share of months that ended higher than they began.', v => pct(v, 0)],
  ['trades_won', 'Trades won', 'Share of trades that made money. Models like these lose most trades and rely on a few big winners.', v => pct(v, 0)],
  ['trades', 'Number of trades', 'More trades make the other figures more trustworthy.', v => fix(v, 0)],
  ['null', 'Beats random timing', 'Share of random versions of the same trades that did worse. Luck gives about 50%; 95% or more is strong evidence.', v => pct(v, 0)]];
function zoomItems() { const s = S.st.equity.sections, t = S.st.equity.t, e = t[t.length - 1]; return [['all', 'Everything', null], ['10', '10 years', [Math.max(t[0], e - 3652 * DAY), e]], ['3', '3 years', [Math.max(t[0], e - 1096 * DAY), e]], ...s.map((q, i) => ['s' + i, q.label, [Math.max(t[0], T(q.from)), s[i + 1] ? T(s[i + 1].from) - DAY : e]])]; }
function setZoom(z) { S.zoom = z; if (S.view === 'record') paintEquity(); }
function paintEquity() {
  const bar = $('#zoombar'), same = (a, b) => a === b || (a && b && a[0] === b[0] && a[1] === b[1]), z = zoomItems(), cur = z.find(q => same(q[2], S.zoom));
  bar.innerHTML = (cur ? '' : `<span class="muted sm">${date(S.zoom[0])} to ${date(S.zoom[1])}</span>`) + seg('Range', z.map(([k, l]) => [k, l]), cur?.[0]);
  $$('button', bar).forEach(b => b.onclick = () => { const k = b.dataset.range; setZoom(z.find(q => q[0] === k)[2]); $(`[data-range="${k}"]`, bar)?.focus(); });
  redraw('c-eq');
}
V.record = el => {
  const s = S.st, v = s.verdict, t = v.tests, has = s.equity.t.length > 1; if (has && S.zoom && S.zoom[0] >= s.equity.t[s.equity.t.length - 1]) S.zoom = null;
  el.innerHTML = `<h1>${esc(v.headline || verdictWord())}</h1><p class="lede">${esc(v.detail)}</p>
    <section class="block"><div class="head"><h2>Simulated growth of $100</h2>${has ? '<div id="zoombar" class="head" style="margin:0"></div>' : ''}</div><div class="chart" id="c-eq"></div>
    ${has ? `<p class="hint">Drag across the chart to zoom, double-click to reset. Each view restarts at 100. Equal heights are equal percentage moves.</p>
    <div class="toggles" role="group" aria-label="Lines on the chart"><span class="key" style="margin-right:4px"><i style="height:3px;background:var(--ink)"></i>${ALL}</span>${s.models.map(m => `<button type="button" data-model="${esc(m.id)}" aria-pressed="${S.on.has(m.id)}" style="--c:${m.color}"><i aria-hidden="true"></i>${esc(m.name)}</button>`).join('')}</div>
    <p class="muted" id="mtext" style="min-height:20px"></p>
    <details><summary>Year by year</summary><ul class="years num">${years().map(([y, r]) => `<li><span class="muted">${y}</span>${pct(r, 1, true)}</li>`).join('')}</ul></details>` : ''}</section>
    <section class="block"><h2>How it did in each test</h2>${t.length ? `<div class="scroll"><table class="metrics"><thead><tr><th></th>${t.map(q => `<th class="n"><b>${esc(q.label)}</b>${esc(q.period)}</th>`).join('')}<th class="n"><b>Your target</b>&nbsp;</th></tr></thead><tbody>${METRICS.filter(([k]) => t.some(q => ok(q[k]))).map(([k, n, d, f]) => `<tr><th scope="row"><b>${n}</b>${d}</th>${t.map(q => `<td class="n">${ok(q[k]) ? f(q[k]) : '–'}</td>`).join('')}<td class="n muted">${TARGET[k] ? f(TARGET[k]) : ''}</td></tr>`).join('')}</tbody></table></div><p class="hint">The models never saw the ${esc(String(t[t.length - 1].label).toLowerCase())} period while they were being built, so that column counts the most.</p>` : empty('No test results yet', 'They appear after the models have run.')}</section>
    <section class="block" id="trades"></section>`;
  draw($('#c-eq'), equityChart); if (has) paintEquity(); mtext(); paintTrades();
  $$('[data-model]', el).forEach(b => { b.onclick = () => { const k = b.dataset.model; S.on.has(k) ? S.on.delete(k) : S.on.add(k); b.setAttribute('aria-pressed', S.on.has(k)); mtext(k); redraw('c-eq'); }; b.onpointerenter = b.onfocus = () => mtext(b.dataset.model); });
};
function mtext(k) { const e = $('#mtext'), m = S.st.models.find(q => q.id === k); if (e) e.textContent = m ? `${m.name}: ${m.text}${ok(m.sharpe) ? ` On its own, Sharpe ${fix(m.sharpe, 2)} over the whole history.` : ''}` : S.st.models.length ? 'Turn a model on to compare it with the combined account.' : ''; }
function years() { const q = S.st.equity, o = new Map(); q.d.forEach((d, i) => o.set(String(d).slice(0, 4), q.v[i])); let p = q.v[0]; return [...o].map(([y, v]) => { const r = v / p - 1; p = v; return [esc(y), r]; }).reverse(); }
const held = t => Math.max(0, Math.round((T(t.out || S.st.data_to) - T(t.in)) / DAY));
const TC = [['name', 'Market'], ['side', 'Side'], ['in', 'Opened'], ['out', 'Closed'], ['entry', 'In at', 1], ['exit', 'Out at', 1], ['days', 'Days', 1], ['pnl', 'Result', 1]];
function paintTrades() {
  const box = $('#trades'), all = S.st.trades; if (!box) return;
  if (!all.length) { box.innerHTML = '<h2>Trade history</h2>' + empty('No trades yet', 'Simulated trades are listed here once the models have run.'); return; }
  const list = all.filter(t => S.tf === 'wti' ? t.id === WTI : S.tf === 'open' ? !t.out : true).map(t => ({ ...t, days: held(t) })), [k, d] = S.sort, val = t => k === 'in' || k === 'out' ? (t[k] ? T(t[k]) : Infinity) : t[k] ?? -Infinity;
  list.sort((a, b) => { const x = val(a), y = val(b); return (x < y ? -1 : x > y ? 1 : 0) * d; });
  const done = list.filter(t => t.out && ok(t.pnl)), win = done.filter(t => t.pnl > 0), lose = done.filter(t => t.pnl <= 0), avg = a => a.reduce((s, t) => s + t.pnl, 0) / a.length;
  box.innerHTML = `<div class="head"><h2>Recent simulated trades</h2>${seg('Show', [['all', 'All'], ['wti', 'Crude only'], ['open', 'Still open']], S.tf)}</div>
    <p class="muted">${done.length ? `${plural(done.length, 'closed trade')} listed, ${pct(win.length / done.length, 0)} made money.${win.length && lose.length ? ` The average winner made ${pct(avg(win), 2)} of the account, the average loser cost ${pct(-avg(lose), 2)}.` : ''}` : plural(list.length, 'open trade') + '.'}</p>
    ${list.length ? `<div class="scroll"><table class="trades"><thead><tr>${TC.map(([c, l, n]) => `<th class="${n ? 'n' : ''}" aria-sort="${k === c ? (d > 0 ? 'ascending' : 'descending') : 'none'}"><button type="button" data-sort="${c}">${l}${k === c ? (d > 0 ? ' ↑' : ' ↓') : ''}</button></th>`).join('')}</tr></thead><tbody>${list.slice(0, S.show).map(t => `<tr><td><button type="button" class="link" data-open="${esc(t.id)}">${esc(t.name)}</button></td><td>${stance(t.side)}</td><td class="num">${date(t.in)}</td><td class="num">${t.out ? date(t.out) : 'Still open'}</td><td class="n">${px(t.entry)}</td><td class="n">${px(t.exit)}</td><td class="n">${t.days}</td><td class="n">${pct(t.pnl, 2, true)}</td></tr>`).join('')}</tbody></table></div>${list.length > S.show ? `<button type="button" class="link more" id="moretr">Show ${Math.min(50, list.length - S.show)} more of ${list.length - S.show}</button>` : ''}<p class="hint">Result is the share of the whole account made or lost. For open trades, “Out at” is the latest price.</p>` : empty('None here', 'No trades match this choice.')}`;
  $$('[data-show]', box).forEach(b => b.onclick = () => { S.tf = b.dataset.show; S.show = 25; paintTrades(); $(`[data-show="${S.tf}"]`, box)?.focus(); });
  $$('[data-sort]', box).forEach(b => b.onclick = () => { const c = b.dataset.sort; S.sort = [c, k === c ? -d : c === 'name' || c === 'side' ? 1 : -1]; paintTrades(); $(`[data-sort="${c}"]`, box)?.focus(); });
  const m = $('#moretr'); if (m) m.onclick = () => { S.show += 50; paintTrades(); };
}

/* risk */
const STEPS = (() => { const o = []; [[2e3, 2e4, 500], [2e4, 5e4, 1e3], [5e4, 1e5, 2500], [1e5, 2.5e5, 1e4], [2.5e5, 1e6, 25e3]].forEach(([a, b, s]) => { for (let v = a; v < b; v += s) o.push(v); }); return [...o, 1e6]; })();
const RISKS = [[.5, 'Low'], [1, 'Normal'], [1.5, 'High']];
const riskWord = () => RISKS.find(q => q[0] === S.risk)?.[1] || S.risk + '×';
let steps = STEPS;
const lane = c => clamp((Math.log10(Math.max(c, 1e-9)) + 3) / 4.6 * 100, 1, 99); // 0.001 to 40 contracts, log scale
V.risk = el => {
  steps = [...new Set([...STEPS, S.acct])].sort((a, b) => a - b);
  const ri = RISKS.reduce((b, q, i) => Math.abs(q[0] - S.risk) < Math.abs(RISKS[b][0] - S.risk) ? i : b, 0), list = ranked().filter(q => q.side !== 'FLAT');
  el.innerHTML = `<h1>What the simulation would mean in dollars</h1><p class="lede">Move the sliders. Every figure here, and the sizes in the rest of the app, follow.${S.st.verdict.status === 'failed' ? ' The models failed their final test, so use this to understand the risk, not to choose a trade.' : ''}</p>
    <div class="controls"><div class="control"><label for="acct">Account size <output for="acct" id="acct-o"></output></label><input id="acct" type="range" min="0" max="${steps.length - 1}" step="1" value="${steps.indexOf(S.acct)}"><div class="ticks" aria-hidden="true"><span>${kusd(steps[0])}</span><span>${kusd(steps[steps.length - 1])}</span></div></div>
    <div class="control"><label for="risk">Risk level <output for="risk" id="risk-o"></output></label><input id="risk" type="range" min="0" max="2" step="1" value="${ri}"><div class="ticks" id="risk-t" aria-hidden="true">${RISKS.map(q => `<span>${q[1]}</span>`).join('')}</div></div></div>
    <div class="facts" id="facts"></div>
    <div class="two block"><section><h2 style="margin-bottom:8px">If something big happens</h2><div id="stress"></div></section><section><h2 style="margin-bottom:8px">Where the positions are</h2><div id="byc"></div></section></div>
    <section class="block"><h2 id="fit-h"></h2><p class="muted" style="margin:4px 0 14px">Futures come in whole contracts. A market left of the dashed line needs less than half of one, so it is too small to trade.</p><div id="fit"></div></section>`;
  $('#fit').innerHTML = list.length ? `<div class="fithead" style="--half:${lane(HALF)}%" aria-hidden="true"><i></i><div><span>Half a contract</span></div><i class="r" style="font-style:normal;text-align:right">Contracts</i></div><ul class="fit" style="--half:${lane(HALF)}%">${list.map(q => `<li data-fit="${esc(q.id)}"><button type="button" data-open="${esc(q.id)}"><span>${esc(q.name)}</span><span class="lane" aria-hidden="true"><i></i></span><span class="v num"></span></button></li>`).join('')}</ul>` : empty('No positions', 'The models are flat, so there is nothing to size.');
  $('#acct').oninput = e => { S.acct = steps[+e.target.value]; riskNums(); save(); }; $('#risk').oninput = e => { S.risk = RISKS[+e.target.value][0]; riskNums(); save(); };
  riskNums();
};
function dv(items, label) { // bars either side of zero
  const lo = Math.min(0, ...items.map(q => q[1])), hi = Math.max(0, ...items.map(q => q[1])), sp = hi - lo || 1, z = -lo / sp * 100;
  return `<ul class="bars">${items.map(([n, v, c]) => { const w = Math.abs(v) / sp * 100; return `<li><span>${esc(n)}</span><div class="dv" style="--z:${z}%" aria-hidden="true"><u style="width:${w}%;left:${v < 0 ? z - w : z}%;border-radius:${v < 0 ? '4px 0 0 4px' : '0 4px 4px 0'};background:${c || 'var(--ink2)'}"></u></div><b class="n">${label(v)}</b></li>`; }).join('')}</ul>`;
}
function riskNums() {
  const r = S.st.risk, k = S.acct * kr(), A = $('#acct'), R = $('#risk'); if (!A) return;
  $('#acct-o').textContent = usd(S.acct); A.setAttribute('aria-valuetext', usd(S.acct)); A.style.setProperty('--f', A.value / A.max * 100 + '%');
  $('#risk-o').textContent = riskWord(); R.setAttribute('aria-valuetext', riskWord()); R.style.setProperty('--f', R.value / 2 * 100 + '%'); $$('#risk-t span').forEach((q, i) => q.className = i === +R.value ? 'on' : '');
  const f = (v, t, d) => `<div><div class="big">${v}</div><h3 style="font-size:13px;font-weight:600;margin-top:4px">${t}</h3><p>${d}</p></div>`, $k = (v, m = 1) => ok(v) ? usd(v * m * k) : '–';
  $('#facts').innerHTML = f($k(r.vol, 1 / Math.sqrt(252)), 'Normal day, up or down', 'About two days in three move less than this.') + f($k(ok(r.worst_day) ? -Math.abs(r.worst_day) : null), 'Worst day so far', 'The worst single day in the simulation. A worse one can happen.') + f($k(r.vol), 'Normal year, up or down', 'About one year in three moves more than this.') + f($k(r.gross), 'Total positions', ok(r.gross) ? `${fix(r.gross * kr(), 1)} times the account. Futures let you hold more than you have, which adds risk.` : '');
  const list = active(), n = list.filter(q => contracts(q) >= HALF).length; $('#fit-h').textContent = !list.length ? 'Position sizes' : n ? `${n} of ${list.length} positions ${n === 1 ? 'is' : 'are'} big enough for a whole contract` : `Every position is too small for ${usd(S.acct)}`;
  const rows = $$('[data-fit]'); list.forEach(q => { const li = rows.find(e => e.dataset.fit === q.id), c = contracts(q), good = c >= HALF; if (!li) return; li.className = good ? 'ok' : ''; $('.lane i', li).style.left = lane(c) + '%'; const o = $('.v', li); o.textContent = good ? `${Math.round(c).toLocaleString('en-US')} ${q.micro || ''}` : `${cts(c)} ${q.micro || ''}`; o.className = 'v r num' + (good ? '' : ' muted'); });
  $('#stress').innerHTML = r.stress.some(q => ok(q.pnl)) ? dv(r.stress.filter(q => ok(q.pnl)).map(q => [q.name, q.pnl * k]), v => usd(v, true)) + '<p class="hint">Estimated gain or loss on today’s simulated positions, before anyone could react.</p>' : empty('No scenarios', 'They appear after the next refresh.');
  const by = Object.entries(r.by_class).map(([c, v]) => [clsName(c), (num(v) || 0) * k, v > 0 ? 'var(--long)' : 'var(--short)']).filter(q => Math.abs(q[1]) >= 1).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  $('#byc').innerHTML = by.length ? dv(by, v => usd(v)) + `<p class="hint">Longs minus shorts in each group. Right of the line is net long, left is net short.</p>` : empty('No positions', 'The models are flat.');
}
let sv; function save() { clearTimeout(sv); nav(); const id = S.saving = Date.now() + Math.random(); sv = setTimeout(async () => {
  try { const st = await api.set_settings({ account: S.acct, risk: S.risk }); if (id === S.saving) { S.saving = 0; accept(st, true); } }
  catch (e) { if (id === S.saving) S.saving = 0; toast('Could not save these settings. They apply until you close the app.'); } }, 400); }

/* ships */
V.ships = el => {
  const q = [...S.st.ships].sort((a, b) => !!b.alert - !!a.alert || Math.abs(b.vs_normal || 0) - Math.abs(a.vs_normal || 0));
  const say = x => { const v = x.vs_normal; if (!ok(v)) return 'No normal level to compare with.'; const n = v > -1 && ok(x.per_day) ? x.per_day / (1 + v) : null; return (v <= -.9 ? 'Almost no tankers are passing' : v < -.3 ? 'Far fewer tankers than normal' : v < -.1 ? 'Fewer tankers than normal' : v <= .1 ? 'About normal' : v < .3 ? 'More tankers than normal' : 'Far more tankers than normal') + (n ? `. Normal is about ${n < 10 ? n.toFixed(1) : Math.round(n)} a day` : '') + '.'; };
  el.innerHTML = `<h1>Tankers through the main sea routes</h1><p class="lede">Background only. The models do not use this. In our tests, trading on tanker counts did not beat chance, but a blocked route is still worth knowing about.</p>` + (q.length ? `<div class="mhead" aria-hidden="true"><i></i><div><span>Normal</span></div><i></i></div><ul class="ships">${q.map(x => `<li><div><h2>${esc(x.name)}</h2>${x.alert ? `<span class="alert">${WARN}Alert</span>` : ''}</div><div><div class="meter" role="img" aria-label="${ok(x.vs_normal) ? pct(1 + x.vs_normal, 0) + ' of normal' : 'Unknown'}"><u style="width:${ok(x.vs_normal) ? clamp((1 + x.vs_normal) / 1.5 * 100, .4, 100) : 0}%"></u></div><p class="muted sm" style="margin-top:7px">${say(x)}</p></div><div><b style="font-size:17px;font-weight:650">${ok(x.per_day) ? (x.per_day < 10 ? x.per_day.toFixed(1) : Math.round(x.per_day)) : '–'} a day</b><div class="muted sm">${ok(x.vs_normal) ? pct(x.vs_normal, 0, true) + ' against normal<br>' : ''}Counted to ${date(x.data_to)}</div></div></li>`).join('')}</ul><p class="hint" style="margin-top:14px">Counts come from ships’ own tracking signals, which can be switched off or jammed, and arrive several days late. <button type="button" class="link" id="src">Open the source, IMF PortWatch</button></p>` : empty('No tanker data', 'The source did not answer last time. Refresh to try again. The models are not affected.'));
  const b = $('#src'); if (b) b.onclick = () => Promise.resolve(api.open_url('https://portwatch.imf.org/')).catch(() => toast('Could not open the page'));
};

/* ---------- market detail ---------- */
const drawer = $('#drawer'), scrim = $('#scrim'); let back = null;
const order = () => ranked().map(q => q.id);
function openMarket(id, from) { if (!S.st.signals.some(q => q.id === id)) { toast('No current reading for this market'); return; } if (!S.open) back = from || document.activeElement; S.open = id; hideTip(); drawer.hidden = scrim.hidden = false; $('#app').inert = true; paintDrawer(); drawer.scrollTop = 0; drawer.focus(); }
function closeMarket() { if (!S.open) return; const id = S.open; S.open = null; drawer.hidden = scrim.hidden = true; drawer.innerHTML = ''; $('#app').inert = false; hideTip(); const b = $$('#view .row[data-open]').find(b => b.dataset.open === id) || (back && back.isConnected ? back : $('#view')); b.focus(); }
function step(d, sel) { const o = order(), i = o.indexOf(S.open) + d; if (i < 0 || i >= o.length) return; S.open = o[i]; hideTip(); paintDrawer(); drawer.scrollTop = 0; const b = sel && $(sel, drawer); b && !b.disabled ? b.focus() : drawer.focus(); }
function paintDrawer() {
  const x = S.st.signals.find(q => q.id === S.open); if (!x) return closeMarket();
  const o = order(), i = o.indexOf(x.id), z = sizing(x), c = contracts(x), q = S.st.series[x.id], tr = S.st.trades.filter(t => t.id === x.id).sort((a, b) => T(b.in) - T(a.in)).slice(0, 6), I = d => `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="${d}"/></svg>`;
  const kv = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`, mo = []; if (q) q.d.forEach((d, j) => { const m = String(d).slice(0, 7), l = mo[mo.length - 1]; if (l && l[0] === m) l[1] = j; else mo.push([m, j]); });
  const off = ' disabled style="opacity:.35"';
  drawer.innerHTML = `<div class="d-bar"><span>${esc(clsName(x.cls))}, ${i + 1} of ${o.length}. Arrow keys switch market, Esc closes.</span><button class="ic" id="d-prev" type="button" aria-label="Previous market"${i ? '' : off}>${I('M3 10l5-5 5 5')}</button><button class="ic" id="d-next" type="button" aria-label="Next market"${i < o.length - 1 ? '' : off}>${I('M3 6l5 5 5-5')}</button><button class="ic" id="d-x" type="button" aria-label="Close">${I('M4 4l8 8M12 4l-8 8')}</button></div>
    <div class="d-top"><div><h1 id="d-title">${esc(x.name)}</h1>${stance(x.side)} <span class="muted">${x.side === 'FLAT' ? 'no position' : `${strengthWord(x.strength)} lean, ${since(x) || 'new'}`}</span></div><div class="r"><div class="big">${price(x.id, x.price)}</div><span class="muted">${pct(x.chg, 1, true)} on the day</span></div></div>
    <div class="head"><h2>Price, and what the models held</h2>${seg('Span', [[91, '3 months'], [182, '6 months'], [365, '1 year'], [800, '2 years']], S.span)}</div>
    <div class="chart" id="c-price"></div><div style="margin-top:8px">${keyLS}</div>
    ${mo.length ? `<details><summary>Month-end prices as a table</summary><div class="scroll"><table><thead><tr><th>Date</th><th class="n">Price</th><th>Models</th><th class="n">Of account</th></tr></thead><tbody>${mo.reverse().map(([, j]) => `<tr><td>${date(q.d[j])}</td><td class="n">${px(q.p[j])}</td><td>${stance(sideOf(q.w[j]))}</td><td class="n">${q.w[j] ? share(q.w[j]) : '–'}</td></tr>`).join('')}</tbody></table></div></details>` : ''}
    <div class="two block"><section><h2 style="margin-bottom:10px">Why the models lean this way</h2>${beam(x)}${agreement(x) ? `<p style="margin-top:10px">${agreement(x)}</p>` : ''}</section>
    <section><h2 style="margin-bottom:10px">Size for ${usd(S.acct)}</h2><div class="sizeword">${z.word}</div><p>${z.text}</p><dl class="kv">${x.side === 'FLAT' ? '' : kv('Simulated position', usd(Math.abs(x.weight) * S.acct * kr())) + kv('Share of account', share(x.weight * kr()))}${kv(`One ${esc(x.micro || '')} contract`, usd(x.contract_usd))}${c > 0 && c < HALF ? kv('Account where it reaches one', kusd(Math.ceil(S.acct * HALF / c / 1000) * 1000)) : ''}${x.side === 'FLAT' || !ok(x.pnl) ? '' : kv('Simulated result so far', usd(x.pnl * S.acct, true))}</dl><button type="button" class="link more" data-go="risk">Change account size or risk</button></section></div>
    <section class="block"><h2>Recent simulated trades here</h2>${tr.length ? `<div class="scroll"><table class="trades"><thead><tr><th>Side</th><th>Opened</th><th>Closed</th><th class="n">In at</th><th class="n">Out at</th><th class="n">Result</th></tr></thead><tbody>${tr.map(t => `<tr><td>${stance(t.side)}</td><td>${date(t.in)}</td><td>${t.out ? date(t.out) : 'Still open'}</td><td class="n">${px(t.entry)}</td><td class="n">${px(t.exit)}</td><td class="n">${pct(t.pnl, 2, true)}</td></tr>`).join('')}</tbody></table></div><p class="hint">Result is the share of the whole account made or lost.${S.st.verdict.status === 'failed' ? ' The models failed their final test. Watch, don’t copy.' : ''}</p>` : empty('No trades listed', 'The models have not traded this market recently.')}</section>`;
  $('#d-x').onclick = closeMarket; $('#d-prev').onclick = () => step(-1, '#d-prev'); $('#d-next').onclick = () => step(1, '#d-next');
  charts = charts.filter(k => k.host.isConnected); draw($('#c-price'), (h, w) => priceChart(x.id, S.span, 300, true)(h, w));
  $$('[data-span]', drawer).forEach(b => b.onclick = () => { S.span = +b.dataset.span; $$('[data-span]', drawer).forEach(k => k.setAttribute('aria-pressed', k === b)); redraw('c-price'); });
}
scrim.onclick = closeMarket;

/* ---------- frame ---------- */
const TABS = [['today', 'Today'], ['record', 'Track record'], ['risk', 'Risk'], ['ships', 'Ships']];
function nav() {
  const s = S.st, ready = hasData(s), x = ready && s.signals.find(q => q.id === WTI), al = s ? s.ships.filter(q => q.alert).length : 0;
  const sub = ready ? { today: x ? `Crude view: ${SIDE[x.side][1].toLowerCase()}` : 'No crude reading', record: verdictWord(), risk: `${kusd(S.acct)}, ${riskWord().toLowerCase()} risk`, ships: al ? plural(al, 'alert') : 'No alerts' } : {};
  const f = document.activeElement?.dataset?.tab;
  $('#nav').innerHTML = TABS.map(([k, l], i) => `<button type="button" data-tab="${k}" ${ready ? '' : 'disabled'} ${S.view === k ? 'aria-current="page"' : ''} title="Press ${i + 1}"><b>${l}</b><span>${esc(sub[k] || '\u00a0')}</span></button>`).join('');
  if (f) $(`[data-tab="${f}"]`)?.focus();
  $('#asof').textContent = s && s.data_to ? `Prices to ${date(s.data_to)}` : '';
}
function notices() {
  const s = S.st, o = []; if (S.sample && s) o.push(['', 'Sample data. Every figure here is made up to show how the app looks.']);
  const e = S.callError || s?.error;
  if (e && e !== S.dismissed && hasData(s)) o.push([WARN, `The refresh did not finish: ${esc(e)} You are looking at the last good results.`, 'x']);
  if (s?.stale) o.push([WARN, `Prices stop at ${date(s.data_to)}. The models’ view may be out of date.`, 'r']);
  $('#notices').innerHTML = o.map(([i, t, a]) => `<div class="notice">${i}<p>${t}</p>${a ? `<button type="button" class="link" data-refresh ${S.busy ? 'disabled' : ''}>${a === 'r' ? 'Refresh now' : 'Try again'}</button>` : ''}${a === 'x' ? '<button type="button" class="link" id="dismiss">Dismiss</button>' : ''}</div>`).join('');
  const d = $('#dismiss'); if (d) d.onclick = () => { S.dismissed = e; notices(); };
}
function render() {
  nav(); notices(); charts = charts.filter(c => drawer.contains(c.host));
  const el = $('#view'), s = S.st;
  if (!hasData(s)) {
    const err = S.fatal || S.callError || s?.error, wait = S.loading || S.busy;
    el.innerHTML = `<div class="center">${wait ? `<h1>${S.busy ? 'Running the models' : 'Opening your desk'}</h1><p>Loading prices for each market and working out what the models think. This usually takes 10 to 20 seconds.</p><div class="loadbar" role="progressbar" aria-label="Loading"></div><p class="num sm" id="secs">&nbsp;</p>` : err ? `<h1>The models could not run</h1><p>${esc(err)}</p><p>Check your internet connection, then try again.</p><button type="button" class="btn" data-refresh>Try again</button>` : '<h1>No results yet</h1><p>The models need prices before they can take a view.</p><button type="button" class="btn" data-refresh>Get prices and run the models</button>'}</div>`; return;
  }
  V[S.view](el);
}
function go(v) { if (S.open) closeMarket(); S.view = v; $('#main').scrollTop = 0; hideTip(); render(); if (!document.activeElement?.dataset?.tab) $('#view').focus({ preventScroll: true }); }
function accept(raw, quiet) {
  const n = tidy(raw);
  if (n.error && !hasData(n) && hasData(S.st)) { S.callError = n.error; notices(); return false; } // keep the last good results on screen
  S.st = n; S.callError = S.fatal = null;
  if (!S.saving) { S.acct = n.settings.account; S.risk = n.settings.risk; } // sliders moved while this was loading: keep them
  if (quiet && S.view === 'risk') { nav(); notices(); riskNums(); return true; }
  const y = $('#main').scrollTop; render(); $('#main').scrollTop = y; if (S.open) { const dy = drawer.scrollTop; paintDrawer(); drawer.scrollTop = dy; }
  return !n.error;
}
let clock;
function working(on, word) { // one progress indicator for both opening and refreshing
  const b = $('#refresh'), full = () => !hasData(S.st); clearInterval(clock); b.classList.toggle('busy', on); b.disabled = on; $('#progress').hidden = !on || full();
  if (!on) { $('#refresh-label').textContent = 'Refresh'; return; }
  S.t0 = Date.now(); const tick = () => { const n = Math.round((Date.now() - S.t0) / 1000); $('#refresh-label').textContent = `${word}, ${n} s`; const e = $('#secs'); if (e) e.textContent = n > 40 ? `${n} seconds. Slower than usual, still working.` : plural(n, 'second'); }; tick(); clock = setInterval(tick, 1000);
}
async function refresh() {
  if (S.busy || S.loading) return; if (!api) return boot();
  S.busy = true; S.callError = S.dismissed = null; working(true, 'Refreshing'); if (hasData(S.st)) notices(); else render();
  let good = false;
  try { const r = await api.refresh(); if (!r || typeof r !== 'object') throw new Error('No results came back.'); S.busy = false; good = accept(r); }
  catch (e) { S.busy = false; S.callError = String(e?.message || e || 'Unknown problem.'); if (hasData(S.st)) notices(); else render(); }
  working(false); if (good && hasData(S.st)) toast(`Up to date. Prices to ${date(S.st.data_to)}`);
}
let tt; function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), 3200); }

/* ---------- input ---------- */
document.addEventListener('click', e => {
  const q = s => e.target.closest(s); let b;
  if ((b = q('[data-tab]'))) go(b.dataset.tab); else if ((b = q('[data-go]'))) go(b.dataset.go); else if ((b = q('[data-open]'))) openMarket(b.dataset.open, b);
  else if ((b = q('[data-class]'))) { S.cls = b.dataset.class; render(); $$('[data-class]').find(k => k.dataset.class === S.cls)?.focus(); }
  else if (q('#flats')) { S.flats = !S.flats; render(); $('#flats')?.focus(); } else if (q('[data-refresh]') || q('#refresh')) refresh();
});
document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'r') { e.preventDefault(); refresh(); return; }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (S.open) {
    if (e.key === 'Escape') { e.preventDefault(); closeMarket(); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowRight') { e.preventDefault(); step(1); } else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') { e.preventDefault(); step(-1); }
    else if (e.key === 'Tab') { const f = $$('button:not([disabled]),[tabindex="0"],summary', drawer).filter(k => k.offsetParent), a = f[0], z = f[f.length - 1], c = document.activeElement; if (e.shiftKey && (c === a || c === drawer)) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && c === z) { e.preventDefault(); a.focus(); } }
    return;
  }
  const n = +e.key, c = document.activeElement; if (n >= 1 && n <= TABS.length && hasData(S.st)) go(TABS[n - 1][0]);
  else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && c?.matches('.row,[data-tab]')) { const l = $$(c.matches('.row') ? 'button.row' : '[data-tab]'), k = l[l.indexOf(c) + (e.key === 'ArrowDown' ? 1 : -1)]; if (k) { e.preventDefault(); k.focus(); } }
});
$('#main').addEventListener('scroll', hideTip); drawer.addEventListener('scroll', hideTip);

/* ---------- connection ---------- */
const nativeReady = () => typeof window.pywebview?.api?.get_state === 'function';
function connect() { // resolves to the app's functions, null in a plain browser, undefined if the app window never answers
  return new Promise(res => {
    if (nativeReady()) return res(window.pywebview.api);
    const t0 = Date.now(), iv = setInterval(() => { const inApp = window.pywebview || window.webkit?.messageHandlers; if (nativeReady()) fin(window.pywebview.api); else if (Date.now() - t0 > (inApp ? 30000 : 1200)) fin(inApp ? undefined : null); }, 50);
    const fin = v => { clearInterval(iv); res(v); };
  });
}
async function sampleApi() {
  const st = await (await fetch('sample_state.json')).json(), wait = ms => new Promise(r => setTimeout(r, ms)), copy = () => JSON.parse(JSON.stringify(st));
  return { get_state: async () => copy(), refresh: async () => { await wait(2500); return copy(); }, open_url: async u => { window.open(u, '_blank', 'noopener'); },
    set_settings: async ({ account, risk }) => { const k = risk / st.settings.risk, a = account / st.settings.account; st.signals.forEach(x => { x.weight *= k; x.contracts *= k * a; }); ['vol', 'gross', 'worst_day'].forEach(q => st.risk[q] *= k); st.risk.stress.forEach(q => q.pnl *= k); Object.keys(st.risk.by_class).forEach(q => st.risk.by_class[q] *= k); st.settings = { account, risk }; return copy(); } };
}
async function boot() {
  if (S.loading) return; S.fatal = null; S.loading = true; working(true, 'Opening'); render(); let first = false;
  try {
    const a = await connect(); if (a === undefined) throw new Error('The window could not reach the models. Close the app and open it again.');
    api = a || await sampleApi(); const st = await api.get_state(); S.sample = !a; S.loading = false; accept(st); first = !hasData(S.st) && !S.st.error;
  } catch (e) { api = null; S.loading = false; S.fatal = String(e?.message || e); render(); }
  working(false); if (first) refresh();
}
addEventListener('pywebviewready', () => { if (S.sample && nativeReady()) { S.sample = false; api = null; S.st = null; boot(); } });
boot();
})();
