"""Standalone HTML status page for the conservative v2 paper run.
  python3 scripts/build_paper_report.py paper paper/report.html [var-ml/conservative_backtest.json]"""
import json, os, sys

d, out = sys.argv[1], sys.argv[2]
bt = json.load(open(sys.argv[3])) if len(sys.argv) > 3 and os.path.exists(sys.argv[3]) else None
st = json.load(open(os.path.join(d, "state.json"))); rep = json.load(open(os.path.join(d, "report.json")))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from jevtrader.paper_v2 import CFG  # noqa: E402
from jevtrader.paper_v3 import CFG3  # noqa: E402
v3 = st.get("version") == 3
data = {"v3": v3, "hlp": st.get("hlp"), "cfg3": CFG3.__dict__,"rep": rep, "history": st["history"], "trades": st["trades"][-60:], "signals": st.get("last_signals", {}),
        "b_sides": st["b_sides"], "cfg": CFG.__dict__, "bt": (bt if v3 else {k: bt[k] for k in ("total", "B_sleeve", "C_sleeve")}) if bt else None,
        "created": st["created"], "n_trades": len(st["trades"])}
HTML = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--fg:#1b1f24;--muted:#5b646e;--bg:#f5f6f3;--panel:#fff;--line:#dde2de;--ok:#2c7a4b;--bad:#b13a3a;--warn:#a3701a;--accent:#2f5d9e;--grid:#e8ebe9;
--sans:"IBM Plex Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;--serif:"IBM Plex Serif",Georgia,serif;color-scheme:light}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--bad:#ec7b7b;--warn:#e0b25a;--accent:#7fa7e0;--grid:#252a28;color-scheme:dark}}
:root[data-theme="dark"]{--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--bad:#ec7b7b;--warn:#e0b25a;--accent:#7fa7e0;--grid:#252a28;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:14.5px;line-height:1.55}
.wrap{max-width:1040px;margin:0 auto;padding-block:26px 50px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:26px}
h1{font-family:var(--serif);font-weight:400;font-size:30px;margin:0}h2{font-size:17px;margin:0;font-weight:600}
p{margin:0;max-width:76ch}.muted{color:var(--muted)}.small{font-size:12.5px}
.sec{display:flex;flex-direction:column;gap:10px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px;min-width:0}.scroll{overflow-x:auto}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr));gap:10px}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;display:flex;flex-direction:column;gap:2px}
.tile .l{font-size:12.5px;color:var(--muted)}.tile .v{font-family:var(--serif);font-size:24px;font-variant-numeric:tabular-nums}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:6px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}th.l,td.l{text-align:left}
.pos{color:var(--ok)}.neg{color:var(--bad)}
.state{display:inline-block;width:fit-content;padding:2px 10px;border-radius:999px;font-size:12.5px;font-weight:600;border:1px solid currentColor}
.chart{position:relative;min-height:220px}.chart svg{display:block;width:100%}.chart text{fill:var(--muted);font-size:11.5px;font-family:var(--sans)}
ul{margin:4px 0 0;padding-left:1.2em}
</style></head><body><div class="wrap">
<header class="sec"><h1>__TITLE__</h1><p id="lede"></p><p class="small muted">실제 시세·실제 펀딩비로 하루 한 번 장부를 갱신합니다. 주문은 보내지 않습니다.</p></header>
<div class="tiles" id="tiles"></div>
<section class="sec"><h2>자산 추이</h2><div class="card"><div class="chart" id="eq"></div></div></section>
<section class="sec"><h2>거래소 간 펀딩비 차익 (B)</h2><p class="small muted" id="bNote"></p><div class="card scroll"><table id="bTable"></table></div></section>
<section class="sec"><h2>추세추종 (C)</h2><p class="small muted" id="cNote"></p><div class="card scroll"><table id="cTable"></table></div></section>
<section class="sec" id="dSec" hidden><h2>BAB (D): 저베타 롱 · 고베타 숏</h2><div class="card scroll"><table id="dTable"></table></div></section>
<section class="sec"><h2>최근 체결</h2><div class="card scroll"><table id="trades"></table></div></section>
<section class="sec"><h2>설정과 기대치</h2><div class="card small" id="cfg"></div></section>
</div><script>
const D = __DATA__, $ = (i) => document.getElementById(i);
const usd = (v, s = true) => (s && v > 0 ? '+' : v < 0 ? '−' : '') + '$' + Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const cls = (v) => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
function table(el, head, rows) { el.replaceChildren(); const tr = el.createTHead().insertRow();
  head.forEach(([t, l]) => { const th = document.createElement('th'); th.textContent = t; if (l) th.className = 'l'; tr.appendChild(th); });
  const tb = el.createTBody(); if (!rows.length) { const td = tb.insertRow().insertCell(); td.colSpan = head.length; td.className = 'l muted'; td.textContent = '없음'; }
  rows.forEach((r) => { const row = tb.insertRow(); r.forEach((c, i) => { const td = row.insertCell(); if (c && typeof c === 'object') { td.textContent = c.t; if (c.c) td.className = c.c; } else td.textContent = c ?? '—'; if (head[i][1]) td.classList.add('l'); }); }); }
function render() {
  const r = D.rep, h = D.history, days = Math.max(0, (Date.parse(r.as_of) - D.created) / 86400000);
  const halted = r.halted;
  $('lede').textContent = `${r.as_of.replace('T', ' ').slice(0, 16)} UTC 기준. 시작 ${days.toFixed(1)}일째, 자산 ${usd(r.equity, false)} (${usd(r.pnl)}). ` +
    (halted ? `정지됨: ${halted.reason}. 다시 시작하려면 직접 확인이 필요합니다.` : '정상 운영 중.');
  const T = [['자산', usd(r.equity, false)], ['손익', usd(r.pnl)], ['받은 펀딩비 (순)', usd(r.funding_total)], ['낸 수수료', usd(-r.fees_total)],
    ['B 총 명목', usd(r.gross_B, false)]].concat(D.v3 ? [['HLP 예치', usd(r.hlp_value, false)], ['HLP 수익', usd(r.hlp_earned)]] : [['C 순 노출', usd(r.net_C)]]);
  $('tiles').replaceChildren(...T.map(([l, v]) => { const d = document.createElement('div'); d.className = 'tile'; const a = document.createElement('span'); a.className = 'l'; a.textContent = l;
    const b = document.createElement('span'); b.className = 'v'; b.textContent = v; d.append(a, b); return d; }),
    (() => { const d = document.createElement('div'); d.className = 'tile'; const a = document.createElement('span'); a.className = 'l'; a.textContent = '상태'; const b = document.createElement('span');
      b.className = 'state ' + (halted ? 'neg' : 'pos'); b.textContent = halted ? '정지' : '운영 중'; d.append(a, b); return d; })());
  // equity chart
  const el = $('eq'), W = el.clientWidth || 700, H = 220, m = { t: 10, r: 12, b: 24, l: 64 };
  const pts = h.map((x) => [x.ts, x.equity]); if (pts.length === 1) pts.push([pts[0][0] + 3600000, pts[0][1]]);
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]).concat([D.cfg.equity0]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let y0 = Math.min(...ys), y1 = Math.max(...ys); const pad = Math.max(5, (y1 - y0) * 0.15); y0 -= pad; y1 += pad;
  const X = (v) => m.l + (v - x0) / ((x1 - x0) || 1) * (W - m.l - m.r), Y = (v) => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'); svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H);
  svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', '모의 자산 추이');
  const mk = (t, a) => { const e = document.createElementNS(ns, t); Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v)); svg.appendChild(e); return e; };
  for (let i = 0; i <= 3; i++) { const v = y0 + (y1 - y0) * i / 3; mk('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: 'var(--grid)' }); mk('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }).textContent = '$' + Math.round(v).toLocaleString('en-US'); }
  mk('line', { x1: m.l, x2: W - m.r, y1: Y(D.cfg.equity0), y2: Y(D.cfg.equity0), stroke: 'var(--muted)', 'stroke-dasharray': '3 3' });
  mk('polyline', { points: pts.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' '), fill: 'none', stroke: 'var(--accent)', 'stroke-width': 2 });
  pts.forEach((p) => mk('circle', { cx: X(p[0]), cy: Y(p[1]), r: 2.5, fill: 'var(--accent)' }));
  [[x0, 'start'], [x1, 'end']].forEach(([v, a]) => mk('text', { x: X(v), y: H - 6, 'text-anchor': a }).textContent = new Date(v).toISOString().slice(0, 10));
  el.replaceChildren(svg);
  // B pairs
  const P = r.positions, sides = D.b_sides, m7 = (D.signals.m7_bps_week || {});
  $('bNote').textContent = `이번 주 고른 코인 ${Object.keys(sides).length}개. 펀딩비가 높은 쪽을 숏, 낮은 쪽을 롱으로 잡아 가격 변동은 상쇄되고 펀딩비 차이만 받습니다. 진입은 3일에 나눠서 합니다.`;
  table($('bTable'), [['코인', 1], ['방향', 1], ['주간 펀딩비 차이(HL−dYdX)'], ['HL 수량'], ['dYdX 수량'], ['평가손익 합'], ['남은 분할']],
    Object.keys({ ...sides, ...Object.fromEntries(Object.keys(P).filter((k) => k.startsWith('hl:') || k.startsWith('dydx:')).map((k) => [k.split(':')[1], 1])) }).map((c) => {
      const a = P['hl:' + c], b = P['dydx:' + c]; const up = (a ? a.upnl : 0) + (b ? b.upnl : 0); const s = sides[c];
      return [c, s === 1 ? 'HL 숏 · dYdX 롱' : s === -1 ? 'HL 롱 · dYdX 숏' : '청산 중', m7[c] != null ? (m7[c] > 0 ? '+' : '') + m7[c].toFixed(1) + 'bps' : '—',
        a ? a.qty.toFixed(4) : '0', b ? b.qty.toFixed(4) : '0', { t: usd(up), c: cls(up) }, r.targets_left['hl:' + c] ?? 0]; }));
  const dpos = Object.entries(P).filter(([k]) => k.startsWith('hld:'));
  if (D.v3) { $('dSec').hidden = false;
    table($('dTable'), [['코인', 1], ['방향', 1], ['수량'], ['명목'], ['평가손익'], ['남은 분할']],
      dpos.sort((a, b) => b[1].notional - a[1].notional).map(([k, p]) => [k.split(':')[1], p.qty > 0 ? '롱' : '숏', p.qty.toFixed(4), usd(p.notional), { t: usd(p.upnl), c: cls(p.upnl) }, r.targets_left[k] ?? 0])); }
  const cpos = Object.entries(P).filter(([k]) => k.startsWith('hlc:'));
  $('cNote').textContent = `${D.signals.tsmom_asof || ''} 종가 기준 신호. 포트폴리오 변동성 ${D.signals.tsmom_book_vol ? (D.signals.tsmom_book_vol * 100).toFixed(0) + '%' : '—'} → 목표 10%에 맞춰 줄임. 코인당 최대 2%.`;
  table($('cTable'), [['코인', 1], ['방향', 1], ['수량'], ['명목'], ['평가손익'], ['남은 분할']],
    cpos.sort((a, b) => Math.abs(b[1].notional) - Math.abs(a[1].notional)).map(([k, p]) => [k.split(':')[1], p.qty > 0 ? '롱' : '숏', p.qty.toFixed(4), usd(p.notional), { t: usd(p.upnl), c: cls(p.upnl) }, r.targets_left[k] ?? 0]));
  table($('trades'), [['시각 (UTC)', 1], ['종목', 1], ['수량'], ['가격'], ['비용'], ['사유', 1]],
    D.trades.slice().reverse().slice(0, 40).map((t) => [new Date(t.ts).toISOString().slice(5, 16).replace('T', ' '), t.key.replace('hlc:', 'HL(추세) ').replace('hl:', 'HL ').replace('dydx:', 'dYdX '),
      { t: (t.qty > 0 ? '+' : '') + t.qty.toFixed(4), c: cls(t.qty) }, t.px.toLocaleString('en-US', { maximumFractionDigits: 4 }), '$' + t.cost.toFixed(2), t.why]));
  const c = D.cfg, cf = $('cfg'); cf.replaceChildren();
  const ul = document.createElement('ul');
  if (D.v3) { const k = D.cfg3; [
    `자본 배분: 거래소 간 펀딩비 차익 ${k.b_capital * 100}% (상위 ${k.b_top}개, 양쪽 ${k.b_leverage}배, 지정가 주문 비용) · HLP 예치 ${k.h_capital * 100}% · 추세추종 ${k.c_capital * 100}% · BAB ${k.d_capital * 100}% · 현금 ${Math.round((1 - k.b_capital - k.h_capital - k.c_capital - k.d_capital) * 100)}%`,
    `분할 진입 ${k.tranches}일 · 코인당 최대 ${k.coin_cap * 100}% · 정지: 낙폭 ${k.max_dd * 100}% / 하루 손실 ${k.max_daily_loss * 100}%`,
    D.bt ? `같은 구성의 지난 2년 백테스트: 연 +${D.bt.ann_pct}%, 최대 낙폭 ${D.bt.max_dd_pct}%. 하루 기대 수익 약 $${(10000 * D.bt.ann_pct / 100 / 365).toFixed(2)}.` : '',
    'HLP 수익은 Hyperliquid 금고의 실제 손익(누적 손익 ÷ 금고 자산)을 그대로 반영합니다. 실제 예치는 출금 대기 기간이 있습니다.'
  ].filter(Boolean).forEach((x) => { const li = document.createElement('li'); li.textContent = x; ul.appendChild(li); }); cf.appendChild(ul); return; }
  [
    `자본 배분: 현금 ${c.cash_reserve * 100}% · 거래소 간 펀딩비 차익 ${c.b_capital * 100}% (상위 ${c.b_top}개, 양쪽 ${c.b_leverage}배) · 추세추종 ${c.c_capital * 100}% (변동성 목표 ${c.c_vol_target * 100}%, 코인당 최대 ${c.c_max_coin * 100}%)`,
    `분할 진입: 목표가 바뀌면 ${c.tranches}일에 나눠 체결`,
    `정지: 전체 낙폭 ${c.max_dd * 100}% 또는 하루 손실 ${c.max_daily_loss * 100}%에서 전부 정리 후 정지 (직접 확인 후 재개)`,
    D.bt ? `같은 설정의 지난 2년 백테스트: 연 +${D.bt.total.ann_pct}%, 최대 낙폭 ${D.bt.total.max_dd_pct}%, 최악의 달 ${D.bt.total.worst_month_pct}%. 하루 기대 수익은 약 $${(10000 * D.bt.total.ann_pct / 100 / 365).toFixed(2)}라 며칠 단위로는 수수료·변동에 묻힙니다.` : ''
  ].filter(Boolean).forEach((s) => { const li = document.createElement('li'); li.textContent = s; ul.appendChild(li); }); cf.appendChild(ul);
}
render(); let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(render, 150); });
</script></body></html>"""
title = "jev-trader v3.1 모의 운영 (안정형)" if v3 else "jev-trader 보수형 모의 운영"
open(out, "w").write(HTML.replace("__TITLE__", title).replace("__DATA__", json.dumps(data, ensure_ascii=False)))
print("wrote", out)
