"""Standalone HTML for strategy v2 (portfolio_v2.json + portfolio_mix.json).
  python3 scripts/build_v2_report.py var-ml OUT.html"""
import json, os, sys

SRC, OUT = sys.argv[1], sys.argv[2]
v2 = json.load(open(os.path.join(SRC, "portfolio_v2.json")))
mix = json.load(open(os.path.join(SRC, "portfolio_mix.json")))
data = {"v2": v2, "c_years": {y: v["return_pct"] for y, v in mix["tsmom_vt20"]["by_year"].items()},
        "c_all": mix["tsmom_vt20"]["all"]}

HTML = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>jev-trader 전략 v2</title>
<style>
:root{--fg:#1b1f24;--muted:#5b646e;--bg:#f5f6f3;--panel:#fff;--line:#dde2de;--ok:#2c7a4b;--warn:#a3701a;--bad:#b13a3a;--accent:#2f5d9e;
--c1:#2c7a4b;--c2:#2f5d9e;--c3:#c0702a;--c4:#7a5aa8;--grid:#e8ebe9;
--sans:"IBM Plex Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;--serif:"IBM Plex Serif",Georgia,serif;color-scheme:light}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--warn:#e0b25a;--bad:#ec7b7b;--accent:#7fa7e0;--c1:#6cc08b;--c2:#7fa7e0;--c3:#e8a066;--c4:#b89ae0;--grid:#252a28;color-scheme:dark}}
:root[data-theme="dark"]{--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--warn:#e0b25a;--bad:#ec7b7b;--accent:#7fa7e0;--c1:#6cc08b;--c2:#7fa7e0;--c3:#e8a066;--c4:#b89ae0;--grid:#252a28;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:14.5px;line-height:1.6}
.wrap{max-width:1080px;margin:0 auto;padding-block:28px 56px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:30px}
h1{font-family:var(--serif);font-weight:400;font-size:32px;margin:0;text-wrap:balance}
h2{font-size:18px;margin:0;font-weight:600}h3{font-size:15px;margin:0;font-weight:600}
p{margin:0;max-width:76ch}.muted{color:var(--muted)}.small{font-size:12.5px}
.sec{display:flex;flex-direction:column;gap:12px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px 18px;min-width:0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:7px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}
th.l,td.l{text-align:left}.pos{color:var(--ok)}.neg{color:var(--bad)}
.diag{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:12px}
.diag .card{display:flex;flex-direction:column;gap:6px}
.diag .k{font-family:var(--serif);font-size:22px;font-variant-numeric:tabular-nums}
.arch{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:10px}
.eng{background:var(--panel);border:1px solid var(--line);border-top:4px solid var(--line);border-radius:8px;padding:12px 14px;display:flex;flex-direction:column;gap:4px;min-width:0}
.eng.a{border-top-color:var(--c1)}.eng.b{border-top-color:var(--c2)}.eng.c{border-top-color:var(--c3)}.eng.r{border-top-color:var(--bad)}
.tag{display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted);width:fit-content}
.tag.ok{color:var(--ok);border-color:currentColor}.tag.warn{color:var(--warn);border-color:currentColor}
.chart{position:relative;min-height:280px}.chart svg{display:block;width:100%}.chart text{fill:var(--muted);font-size:11.5px;font-family:var(--sans)}
.tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.12);white-space:nowrap}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin:0 0 6px;padding:0;list-style:none}
.legend span{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
ol{margin:6px 0 0;padding-left:1.3em}li{margin:4px 0}
.rec{border-left:4px solid var(--accent)}
</style></head><body><div class="wrap">
<header class="sec">
  <h1>jev-trader 전략 v2</h1>
  <p>방향을 맞히는 신호를 더 찾는 대신, 검증을 통과한 세 수익원을 한 포트폴리오로 묶어 자본 대비 수익과 위험을 설계했습니다. 기간은 2024-11-28 ~ 2026-11-28이며, 첫 해는 어떤 규칙을 정할 때도 쓰지 않은 기간입니다.</p>
</header>

<section class="sec" id="diag"><h2>왜 다시 짰나</h2><div class="diag">
  <div class="card"><h3>방향 예측은 비용 전에도 우위가 없었다</h3><div class="k neg">−5bps</div><p class="small muted">보조지표 28개 모델의 거래당 비용 전 수익. 매수 신호 30개 조합의 시장 대비 초과수익도 0 근처라, 수수료를 줄여도(지정가 주문 등) 수익이 되지 않습니다.</p></div>
  <div class="card"><h3>돈이 된 건 구조적 수익원과 느린 추세</h3><div class="k pos">3개</div><p class="small muted">펀딩비 캐리, 거래소 간 펀딩비 차익, 일봉 추세추종. 모두 처음 보는 연도에서도 플러스였습니다.</p></div>
  <div class="card"><h3>따로 보면 작아 보였다</h3><div class="k" id="corrK"></div><p class="small muted">펀딩비 수익과 추세추종 수익의 상관계수. 거의 0이라 섞으면 위험은 줄고 수익은 유지됩니다. 지금까지는 각각 명목 기준으로만 봐서 작게 보였습니다.</p></div>
</div></section>

<section class="sec" id="arch"><h2>v2 구조</h2><div class="arch">
  <div class="eng a"><h3>A. 펀딩비 캐리</h3><span class="tag warn">현물 거래소 필요</span><p class="small muted">현물 롱 + 선물 숏, 펀딩비 상위 10개, 주 1회. 자본 = 명목 × 1.2.</p></div>
  <div class="eng b"><h3>B. 거래소 간 펀딩비 차익</h3><span class="tag ok">지금 시스템으로 가능</span><p class="small muted">펀딩비 높은 거래소 숏, 낮은 거래소 롱, 상위 5개, 주 1회. 양쪽 3배 증거금.</p></div>
  <div class="eng c"><h3>C. 일봉 추세추종 (TSMOM)</h3><span class="tag ok">지금 시스템으로 가능</span><p class="small muted">28일 추세 방향, 코인별 변동성으로 크기, 포트폴리오 변동성 연 20% 목표, 주 1회.</p></div>
  <div class="eng r"><h3>배분과 리스크</h3><span class="tag">공통</span><p class="small muted">성향별 자본 비중, 전체 낙폭 한도에서 정지, 전략별 한도. 기존 단일 총노출 30% 한도는 헤지된 B와 맞지 않아 전략별로 나눠야 합니다.</p></div>
</div></section>

<section class="sec" id="profiles"><h2>성향별 결과 (자본 대비)</h2>
  <div class="card scroll"><table id="profTable"></table></div>
  <div class="card"><ul class="legend" id="legend"></ul><div class="chart" id="eqChart"></div></div>
</section>

<section class="sec" id="sources"><h2>수익원별 결과 (자본 대비, 같은 기간)</h2>
  <div class="card scroll"><table id="srcTable"></table></div>
</section>

<section class="sec" id="stress"><h2>추세추종이 나빴던 해 (변동성 20% 목표, 2021~2026)</h2>
  <p class="small muted">위 2년은 추세추종에 좋은 시기였습니다. 더 긴 기간에서는 2022년 −8%, 2023년 +12%처럼 약한 해가 있어, 공격형일수록 이런 해에 손실을 볼 수 있습니다. 펀딩비 데이터는 2024-11 이전이 없어 같은 방식으로 검증하지 못했습니다.</p>
  <div class="card scroll"><table id="cYears"></table></div>
</section>

<section class="sec" id="plan"><h2>권장안과 실행 순서</h2><div class="card rec" id="planBox"></div></section>
</div>
<script>
const D = __DATA__;
const $ = (id) => document.getElementById(id);
const f1 = (v) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1);
const cls = (v) => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
function table(el, head, rows) {
  el.replaceChildren(); const tr = el.createTHead().insertRow();
  head.forEach(([t, l]) => { const th = document.createElement('th'); th.textContent = t; if (l) th.className = 'l'; tr.appendChild(th); });
  const tb = el.createTBody();
  rows.forEach((r) => { const row = tb.insertRow(); r.forEach((c, i) => { const td = row.insertCell();
    if (c && typeof c === 'object') { td.textContent = c.t; if (c.c) td.className = c.c; } else td.textContent = c ?? '—'; if (head[i][1]) td.classList.add('l'); }); });
}
const pct = (v) => ({ t: f1(v) + '%', c: cls(v) });
const COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)'];
function lineChart(el, series, yfmt) {
  const W = el.clientWidth || 700, H = 280, m = { t: 10, r: 14, b: 26, l: 52 };
  const all = series.flatMap((s) => s.pts); const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let y0 = Math.min(...ys, 0), y1 = Math.max(...ys); const pad = (y1 - y0) * 0.06; y0 -= pad; y1 += pad;
  const X = (v) => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = (v) => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', '성향별 누적 수익률');
  const mk = (tag, at) => { const e = document.createElementNS(ns, tag); Object.entries(at).forEach(([k, v]) => e.setAttribute(k, v)); svg.appendChild(e); return e; };
  for (let i = 0; i <= 4; i++) { const v = y0 + (y1 - y0) * i / 4; mk('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: 'var(--grid)' });
    mk('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }).textContent = yfmt(v); }
  mk('line', { x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0), stroke: 'var(--muted)', 'stroke-dasharray': '2 3' });
  const nx = Math.max(2, Math.floor((W - m.l - m.r) / 110));
  for (let i = 0; i <= nx; i++) { const v = x0 + (x1 - x0) * i / nx, d = new Date(v);
    mk('text', { x: X(v), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === nx ? 'end' : 'middle' }).textContent = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`; }
  series.forEach((s) => mk('polyline', { points: s.pts.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' '), fill: 'none', stroke: s.color, 'stroke-width': 1.9 }));
  const guide = mk('line', { y1: m.t, y2: H - m.b, stroke: 'var(--muted)', 'stroke-dasharray': '3 3', visibility: 'hidden' });
  const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true;
  const hit = mk('rect', { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent' });
  hit.addEventListener('pointermove', (ev) => { const r = svg.getBoundingClientRect(); const xv = x0 + ((ev.clientX - r.left) * W / r.width - m.l) / (W - m.l - m.r) * (x1 - x0);
    const near = (pts) => pts.reduce((a, b) => Math.abs(b[0] - xv) < Math.abs(a[0] - xv) ? b : a); const p0 = near(series[0].pts);
    guide.setAttribute('x1', X(p0[0])); guide.setAttribute('x2', X(p0[0])); guide.setAttribute('visibility', 'visible');
    tip.replaceChildren(); const h = document.createElement('div'); h.className = 'muted'; h.textContent = new Date(p0[0]).toISOString().slice(0, 10); tip.appendChild(h);
    series.forEach((s) => { const row = document.createElement('div'); row.textContent = `${s.name}: ${yfmt(near(s.pts)[1])}`; row.style.color = s.color; tip.appendChild(row); });
    tip.hidden = false; tip.style.left = Math.min(X(p0[0]) / W * r.width + 12, r.width - tip.offsetWidth - 4) + 'px'; tip.style.top = '8px'; });
  hit.addEventListener('pointerleave', () => { tip.hidden = true; guide.setAttribute('visibility', 'hidden'); });
  el.replaceChildren(svg, tip);
}
function render() {
  const v = D.v2; $('corrK').textContent = `${v.corr['A-C']} / ${v.corr['B-C']}`;
  const names = Object.keys(v.profiles);
  table($('profTable'), [['성향', 1], ['연 수익률'], ['변동성'], ['최대 낙폭'], ['최악의 달'], ['1년차'], ['2년차'], ['손실 달'], ['자본 비중 A / B / C', 1]],
    names.map((n) => { const p = v.profiles[n], w = p.weights;
      return [n, pct(p.ann_pct), p.vol_pct + '%', p.max_dd_pct + '%', pct(p.worst_month_pct), pct(p.y1_pct), pct(p.y2_pct), `${p.losing_months}/${p.months}`,
        `${Math.round(w.A * 100)}% / ${Math.round(w.B * 100)}% / ${Math.round(w.C * 100)}%` + (w.C_lev !== 1 ? ` (C ×${w.C_lev})` : '')]; }));
  $('legend').replaceChildren(...names.map((n, i) => { const li = document.createElement('li'); const s = document.createElement('span'); s.style.background = COLORS[i]; li.append(s, document.createTextNode(n)); return li; }));
  lineChart($('eqChart'), names.map((n, i) => ({ name: n, color: COLORS[i], pts: v.equity[n].map(([d, e]) => [Date.parse(d + 'T00:00:00Z'), (e - 1) * 100]) })), (x) => (x >= 0 ? '+' : '') + x.toFixed(0) + '%');
  table($('srcTable'), [['수익원', 1], ['연 수익률'], ['변동성'], ['최대 낙폭'], ['최악의 달'], ['1년차'], ['2년차']],
    Object.entries(v.sources).map(([n, s]) => [n, pct(s.ann_pct), s.vol_pct + '%', s.max_dd_pct + '%', pct(s.worst_month_pct), pct(s.y1_pct), pct(s.y2_pct)]));
  const yrs = Object.keys(D.c_years);
  table($('cYears'), [['', 1], ...yrs.map((y) => [y]), ['최대 낙폭']], [['추세추종 (변동성 20%)', ...yrs.map((y) => pct(D.c_years[y])), D.c_all.max_dd_pct + '%']]);
  const pb = $('planBox'); pb.replaceChildren();
  const n = v.profiles['지금 시스템만 (B+C)'], b = v.profiles['균형형'];
  const p = document.createElement('p'); p.textContent = `권장: 지금 시스템으로 할 수 있는 B+C(연 ${n.ann_pct}%, 최대 낙폭 ${n.max_dd_pct}%)로 먼저 모의 운영을 시작하고, 현물 거래소를 연결하면 A를 더해 균형형(연 ${b.ann_pct}%, 최대 낙폭 ${b.max_dd_pct}%)으로 옮기는 순서입니다.`; pb.appendChild(p);
  const ol = document.createElement('ol'); [
    '리스크 구조 변경(승인 필요): 지금의 단일 총노출 30% 한도를 전략별 한도로 바꿉니다. B는 같은 코인 롱·숏이라 순노출은 0에 가깝지만 총노출이 커서 지금 한도에 막힙니다. 전체 낙폭 15% 정지는 유지합니다.',
    'B 엔진 구현: Hyperliquid·dYdX 펀딩비를 매시간 읽고, 매주 상위 5개 코인에 양쪽 주문(모의)을 냅니다. 한쪽만 체결되는 경우와 증거금 부족을 감시합니다.',
    'C 엔진 연결: TSMOM 모듈(완성)을 주 1회 실행해 목표 포지션까지 주문(모의)합니다.',
    '4~8주 모의 운영: 실제 체결가·펀딩비 수령액을 백테스트와 비교합니다. 차이가 크면 실거래로 넘어가지 않습니다.',
    '실거래(별도 승인): 소액으로 시작. 지갑 서명 기능이 필요합니다.',
    'A 추가(선택): 현물을 살 거래소를 정해 주시면 연결합니다.'
  ].forEach((s) => { const li = document.createElement('li'); li.textContent = s; ol.appendChild(li); }); pb.appendChild(ol);
  const note = document.createElement('p'); note.className = 'small muted'; note.textContent = '수익률은 과거 2년 기준이며 미래를 보장하지 않습니다. 공격형의 최대 낙폭(약 20%)은 지금의 15% 정지 한도를 넘습니다. 펀딩비 수익은 시장이 과열될수록 커지고 식으면 줄어듭니다.'; pb.appendChild(note);
}
render(); let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(render, 150); });
</script></body></html>"""
open(OUT, "w").write(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False)))
print("wrote", OUT, os.path.getsize(OUT))
