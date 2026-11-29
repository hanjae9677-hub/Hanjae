"""Final briefing of the money-making research (all rounds) as an HTML page.
  python3 scripts/build_briefing.py var-ml SCRATCH OUT_BODY.html OUT_STANDALONE.html
OUT_BODY is a page body for the artifact viewer (title/style at the top, no <html>);
OUT_STANDALONE is a full document that opens on its own."""
import json, os, sys

SRC, SCR, OUT_BODY, OUT_FULL = sys.argv[1:5]
J = lambda p: json.load(open(p)) if os.path.exists(p) else None
v3 = J(os.path.join(SRC, "portfolio_v3.json"))
carry = {t: J(os.path.join(SRC, f"funding_carry_{t}.json")) for t in ("2023", "old", "last")}
carry_m = {t: J(os.path.join(SCR, f"funding_carry_maker_{t}.json")) for t in ("2023", "old", "last")}
spread = {t: J(os.path.join(SCR, f"funding_spread_liq_taker_{t}.json")) for t in ("2023", "old", "last")}
spread_m = {t: J(os.path.join(SCR, f"funding_spread_liq_maker_{t}.json")) for t in ("2023", "old", "last")}
spread_alt = {t: J(os.path.join(SCR, f"funding_spread_maker_{t}.json")) for t in ("old", "last")}
mix = J(os.path.join(SRC, "portfolio_mix.json"))
bab = J(os.path.join(SRC, "bab_check.json"))
hlp = J(os.path.join(SRC, "hlp_vault.json"))
books = {k: J(f"/home/user/jev-trader/{d}/report.json") for k, d in (("v2", "var-paper"), ("v3", "var-paper3"))}
P = lambda d, k: (d or {}).get(k) or {}
SHOW = ["안정형 v3.1 (현재 시스템)", "균형형 v3.1 (현재 시스템)", "균형형 (+현물 거래소)", "HLP만"]
data = {
    "profiles": {k: v3["profiles"][k] for k in SHOW}, "equity": {k: v3["equity"][k] for k in SHOW},
    "sources": v3["sources"], "period": v3["period"],
    "carry": {t: {"apr": P(carry[t], "top10").get("apr_pct"), "dd": P(carry[t], "top10").get("max_drawdown_pct"),
                  "maker_apr": P(carry_m[t], "top10").get("apr_pct")} for t in carry},
    "spread": {t: {"apr": P(spread[t], "all").get("apr_pct"), "maker_apr": P(spread_m[t], "all").get("apr_pct")} for t in spread},
    "spread_alt": {t: P(spread_alt[t], "top5").get("apr_pct") for t in spread_alt},
    "tsmom_years": {y: v["return_pct"] for y, v in mix["tsmom_vt20"]["by_year"].items()},
    "bab_years": bab["majors"]["by_year"], "hlp_apr_now": hlp.get("apr"),
    "books": {k: ({x: b.get(x) for x in ("as_of", "equity", "pnl", "funding_total", "fees_total", "hlp_value", "halted")} if b else None) for k, b in books.items()},
}

BODY = r"""<title>jev-trader 수익화 연구 결과</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
:root{--fg:#1b1f24;--muted:#5b646e;--bg:#f5f6f3;--panel:#fff;--line:#dde2de;--ok:#2c7a4b;--warn:#a3701a;--bad:#b13a3a;--accent:#2f5d9e;
--c1:#2c7a4b;--c2:#2f5d9e;--c3:#c0702a;--c4:#7a5aa8;--c5:#8a8f94;--grid:#e8ebe9;
--sans:"IBM Plex Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;--serif:"IBM Plex Serif",Georgia,serif}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--warn:#e0b25a;--bad:#ec7b7b;--accent:#7fa7e0;--c1:#6cc08b;--c2:#7fa7e0;--c3:#e8a066;--c4:#b89ae0;--c5:#a7adb2;--grid:#252a28;color-scheme:dark}}
:root[data-theme="dark"]{--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--warn:#e0b25a;--bad:#ec7b7b;--accent:#7fa7e0;--c1:#6cc08b;--c2:#7fa7e0;--c3:#e8a066;--c4:#b89ae0;--c5:#a7adb2;--grid:#252a28;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:14.5px;line-height:1.6}
.wrap{max-width:1080px;margin:0 auto;padding-block:28px 56px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:30px}
h1{font-family:var(--serif);font-weight:400;font-size:32px;margin:0;text-wrap:balance}
h2{font-size:18px;margin:0;font-weight:600;text-wrap:balance}h3{font-size:15px;margin:0;font-weight:600}
p{margin:0;max-width:76ch}.muted{color:var(--muted)}.small{font-size:12.5px}
.sec{display:flex;flex-direction:column;gap:12px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px 18px;min-width:0}.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:7px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}
th.l,td.l{text-align:left}td.wrap-cell{white-space:normal;min-width:240px}.pos{color:var(--ok)}.neg{color:var(--bad)}
.answer{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:12px}
.answer .card{display:flex;flex-direction:column;gap:4px}.answer .k{font-family:var(--serif);font-size:26px;font-variant-numeric:tabular-nums}
.pill{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid currentColor}
.chart{position:relative;min-height:280px}.chart svg{display:block;width:100%}.chart text{fill:var(--muted);font-size:11.5px;font-family:var(--sans)}
.tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.12);white-space:nowrap}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin:0 0 6px;padding:0;list-style:none}
.legend span{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
ol,ul{margin:6px 0 0;padding-left:1.3em}li{margin:4px 0}.rec{border-left:4px solid var(--accent)}
</style>
<div class="wrap">
<header class="sec"><h1>jev-trader 수익화 연구 결과</h1><p id="lede"></p>
<p class="small muted">검증 원칙: 규칙은 결과를 보기 전에 정하고, 설계한 기간과 다른 기간(처음 보는 기간)에서도 수익이 나야 통과. 모든 수익은 비용 차감 후, 자본 대비. 실제 주문은 넣지 않았습니다.</p></header>

<section class="sec" id="answer"><h2>한 줄 답</h2><div class="answer" id="ans"></div></section>

<section class="sec" id="sources"><h2>통과한 수익원 5개</h2>
<div class="card scroll"><table id="srcTable"></table></div>
<p class="small muted">A는 현물을 살 거래소가 따로 필요합니다(Hyperliquid 현물은 해당 코인 거래가 거의 없음). 나머지 B·C·D·H는 지금 시스템(Hyperliquid + dYdX)으로 가능합니다.</p></section>

<section class="sec" id="profiles"><h2>묶었을 때 (2024-11 ~ 2026-11, 자본 대비)</h2>
<div class="card scroll"><table id="profTable"></table></div>
<div class="card"><ul class="legend" id="legend"></ul><div class="chart" id="eqChart"></div></div>
<p class="small muted">수익원끼리 상관계수가 거의 0이라 섞으면 낙폭이 줄어듭니다. v3.1은 B가 약하다는 걸 확인한 뒤 비중을 HLP·현금으로 옮긴 구성이라, 위험을 줄이는 선택이지 최적값이 아닙니다. 2년차가 1년차보다 낮았고, 시장 열기가 식으면 펀딩비·HLP 수익도 줄어듭니다.</p></section>

<section class="sec" id="asked"><h2>요청하신 방법들의 결과</h2><div class="card scroll"><table id="askTable"></table></div></section>

<section class="sec" id="log"><h2>시험한 전체 방법 (총 __N__가지)</h2><div class="card scroll"><table id="logTable"></table></div></section>

<section class="sec" id="running"><h2>지금 돌고 있는 것</h2><div class="card scroll"><table id="bookTable"></table></div>
<p class="small muted">매일 09:23(한국 시간)에 두 장부를 실제 시세·펀딩비·HLP 손익으로 갱신하고 현황을 보내드립니다. 기대 수익이 하루 $1~4 수준이라 최소 4~8주는 봐야 판단할 수 있습니다.</p></section>

<section class="sec" id="decide"><h2>결정이 필요한 것</h2><div class="card rec" id="decideBox"></div></section>
</div>
<script>
const D = __DATA__, $ = (i) => document.getElementById(i);
const f1 = (v) => v == null ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1);
const cls = (v) => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
const pct = (v) => ({ t: v == null ? '—' : f1(v) + '%', c: cls(v) });
function table(el, head, rows) { el.replaceChildren(); const tr = el.createTHead().insertRow();
  head.forEach(([t, l]) => { const th = document.createElement('th'); th.textContent = t; if (l) th.className = 'l'; tr.appendChild(th); });
  const tb = el.createTBody(); rows.forEach((r) => { const row = tb.insertRow(); r.forEach((c, i) => { const td = row.insertCell();
    if (c && typeof c === 'object') { td.textContent = c.t; if (c.c) td.className = c.c; } else td.textContent = c ?? '—';
    if (head[i][1]) td.classList.add('l'); if (head[i][2]) td.classList.add('wrap-cell'); }); }); }
const COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)'];
function lineChart(el, series) {
  const W = el.clientWidth || 700, H = 280, m = { t: 10, r: 14, b: 26, l: 48 };
  const all = series.flatMap((s) => s.pts); const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let y0 = Math.min(0, ...ys), y1 = Math.max(...ys); const pad = (y1 - y0) * 0.06; y0 -= pad; y1 += pad;
  const X = (v) => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = (v) => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'); svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H);
  svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', '구성별 누적 수익률');
  const mk = (t, a) => { const e = document.createElementNS(ns, t); Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v)); svg.appendChild(e); return e; };
  for (let i = 0; i <= 4; i++) { const v = y0 + (y1 - y0) * i / 4; mk('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: 'var(--grid)' }); mk('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }).textContent = (v >= 0 ? '+' : '') + v.toFixed(0) + '%'; }
  const nx = Math.max(2, Math.floor((W - m.l - m.r) / 110));
  for (let i = 0; i <= nx; i++) { const v = x0 + (x1 - x0) * i / nx, d = new Date(v); mk('text', { x: X(v), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === nx ? 'end' : 'middle' }).textContent = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`; }
  series.forEach((s) => mk('polyline', { points: s.pts.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' '), fill: 'none', stroke: s.color, 'stroke-width': 1.9 }));
  const guide = mk('line', { y1: m.t, y2: H - m.b, stroke: 'var(--muted)', 'stroke-dasharray': '3 3', visibility: 'hidden' });
  const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true;
  const hit = mk('rect', { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent' });
  hit.addEventListener('pointermove', (ev) => { const r = svg.getBoundingClientRect(); const xv = x0 + ((ev.clientX - r.left) * W / r.width - m.l) / (W - m.l - m.r) * (x1 - x0);
    const near = (pts) => pts.reduce((a, b) => Math.abs(b[0] - xv) < Math.abs(a[0] - xv) ? b : a); const p0 = near(series[0].pts);
    guide.setAttribute('x1', X(p0[0])); guide.setAttribute('x2', X(p0[0])); guide.setAttribute('visibility', 'visible'); tip.replaceChildren();
    const h = document.createElement('div'); h.className = 'muted'; h.textContent = new Date(p0[0]).toISOString().slice(0, 10); tip.appendChild(h);
    series.forEach((s) => { const row = document.createElement('div'); const v = near(s.pts)[1]; row.textContent = `${s.name}: ${(v >= 0 ? '+' : '') + v.toFixed(1)}%`; row.style.color = s.color; tip.appendChild(row); });
    tip.hidden = false; tip.style.left = Math.min(X(p0[0]) / W * r.width + 12, r.width - tip.offsetWidth - 4) + 'px'; tip.style.top = '8px'; });
  hit.addEventListener('pointerleave', () => { tip.hidden = true; guide.setAttribute('visibility', 'hidden'); });
  el.replaceChildren(svg, tip);
}
function render() {
  const pr = D.profiles, st = pr['안정형 v3.1 (현재 시스템)'], bal = pr['균형형 v3.1 (현재 시스템)'], c = D.carry, s = D.spread, h = D.sources.H;
  $('lede').textContent = `차트를 보고 방향을 맞히는 방식(보조지표·매수 신호·손실 구간 금지·반대 매매 포함)은 처음 보는 기간에서 모두 실패했습니다. 돈이 된 건 시장 구조에서 나오는 수익(펀딩비, Hyperliquid 금고)과 느린 일봉 추세추종이었습니다. 이것들을 묶으면 지난 2년 연 ${st.ann_pct}%(안정형, 최대 낙폭 ${st.max_dd_pct}%) ~ ${bal.ann_pct}%(균형형, 최대 낙폭 ${bal.max_dd_pct}%)였고, 지금 시스템만으로 가능합니다. 안정형은 실제 시세로 모의 운영을 시작했습니다. 연구 도중 dYdX 호가가 BTC·ETH·SOL 외에는 거의 비어 있다는 걸 확인해, 그 부분 수익을 낮춰 다시 계산한 결과입니다.`;
  const A = [['안정형 v3.1 (지금 시스템)', `연 ${f1(st.ann_pct)}%`, `최대 낙폭 ${st.max_dd_pct}% · 최악의 달 ${f1(st.worst_month_pct)}% · 1년차 ${f1(st.y1_pct)}% / 2년차 ${f1(st.y2_pct)}%`],
    ['균형형 v3.1 (지금 시스템)', `연 ${f1(bal.ann_pct)}%`, `최대 낙폭 ${bal.max_dd_pct}% · 최악의 달 ${f1(bal.worst_month_pct)}% · 1년차 ${f1(bal.y1_pct)}% / 2년차 ${f1(bal.y2_pct)}%`],
    ['가장 단순한 방법: HLP 금고 예치', `연 ${f1(h.ann_pct)}%`, `2년 기준, 최대 낙폭 ${h.max_dd_pct}%. 지금 금고가 밝힌 연 수익률 ${(D.hlp_apr_now * 100).toFixed(1)}%. 한 곳(거래소)에 모든 위험이 몰림.`],
    ['차트·신호로 방향 맞히기', '통과 0', '보조지표 28개, 매수 신호 30개 조합, 손실 구간 금지 9종, 반대 매매 4종, 페어·요일·시간대 등']];
  $('ans').replaceChildren(...A.map(([t, k, d], i) => { const cd = document.createElement('div'); cd.className = 'card'; const a = document.createElement('h3'); a.textContent = t;
    const b = document.createElement('div'); b.className = 'k ' + (i === 3 ? 'neg' : 'pos'); b.textContent = k; const p = document.createElement('p'); p.className = 'small muted'; p.textContent = d; cd.append(a, b, p); return cd; }));
  const S = D.sources;
  table($('srcTable'), [['수익원', 1], ['어떻게 버나', 1, 1], ['검증 결과', 1, 1], ['2년 연 수익률'], ['최대 낙폭']], [
    ['A 펀딩비 캐리', '현물 롱 + 선물 숏, 펀딩비 높은 10개. 롱이 내는 펀딩비를 받음', `처음 보는 기간 2개 포함 3개 기간 모두 플러스: 연 ${f1(c['2023'].apr)}% / ${f1(c.old.apr)}% / ${f1(c.last.apr)}%, 낙폭 0.5% 이하`, pct(S.A.ann_pct), S.A.max_dd_pct + '%'],
    ['B 거래소 간 펀딩비 차익', 'Hyperliquid·dYdX 중 펀딩비 높은 쪽 숏, 낮은 쪽 롱. BTC·ETH·SOL만(다른 코인은 dYdX 호가가 비어 있음), 지정가 주문', `3개 기간 모두 플러스지만 작음: 지정가 연 ${f1(s['2023'].maker_apr)}% / ${f1(s.old.maker_apr)}% / ${f1(s.last.maker_apr)}% (시장가 ${f1(s['2023'].apr)} / ${f1(s.old.apr)} / ${f1(s.last.apr)}%). 알트코인까지 넣은 이전 결과(연 ${f1(D.spread_alt.old)}% / ${f1(D.spread_alt.last)}%)는 실제로 체결이 불가능해 폐기`, pct(S.B.ann_pct), S.B.max_dd_pct + '%'],
    ['C 일봉 추세추종', '28일 추세 방향으로 롱/숏, 변동성 20% 목표, 주 1회', '2021~26: ' + Object.entries(D.tsmom_years).map(([y, v]) => `${y} ${f1(v)}%`).join(' · '), pct(S.C.ann_pct), S.C.max_dd_pct + '%'],
    ['D BAB', '저베타(BTC·BNB 등) 롱, 고베타 알트 숏, 시장 중립', '2021~26: ' + Object.entries(D.bab_years).map(([y, v]) => `${y} ${f1(v)}%`).join(' · ') + ' (최근 약세, 소액만)', pct(S.D.ann_pct), S.D.max_dd_pct + '%'],
    ['H HLP 금고', 'Hyperliquid 자체 시장조성·청산 금고에 USDC 예치', '2023(5월~) +19.6% · 2024 +79.1% · 2025 +19.0% · 2026 +9.7%. 규모가 커지며 수익률 하락', pct(S.H.ann_pct), S.H.max_dd_pct + '%']]);
  const names = Object.keys(pr);
  table($('profTable'), [['구성', 1], ['연 수익률'], ['최대 낙폭'], ['최악의 달'], ['1년차'], ['2년차'], ['비중', 1]], names.map((n) => { const p = pr[n], w = p.weights;
    return [n, pct(p.ann_pct), p.max_dd_pct + '%', pct(p.worst_month_pct), pct(p.y1_pct), pct(p.y2_pct), Object.entries(w).filter(([, v]) => v).map(([k, v]) => `${k === 'cash' ? '현금' : k} ${Math.round(v * 100)}%`).join(' · ')]; }));
  $('legend').replaceChildren(...names.map((n, i) => { const li = document.createElement('li'); const sp = document.createElement('span'); sp.style.background = COLORS[i]; li.append(sp, document.createTextNode(n)); return li; }));
  lineChart($('eqChart'), names.map((n, i) => ({ name: n, color: COLORS[i], pts: D.equity[n].map(([d, e]) => [Date.parse(d + 'T00:00:00Z'), (e - 1) * 100]) })));
  table($('askTable'), [['요청', 1], ['시험한 것', 1, 1], ['결과', 1, 1], ['판정', 1]], [
    ['1년 이상 백테스트', '1년(2시간봉), 2년(펀딩비), 3개 기간(펀딩비 2023~26), 6년(일봉 2021~26)', '통과한 것은 모두 여러 해에서 확인', { t: '반영', c: 'pos' }],
    ['손실 구간 매매 금지', '최근 60/20일 손실이면 중단, 고점 대비 10% 하락 시 중단, BTC 200일선·변동성 국면, 펀딩 전략 28일 손실 시 중단', '모두 그냥 두는 것보다 수익이 줄거나 다른 해에 악화. 추세추종은 손실 뒤 반등을 놓침', { t: '실패', c: 'neg' }],
    ['리버스 (반대로 매매)', '최근 손실이면 반대 포지션(60/20일), 단기 반전 → 단기 모멘텀, 페어 평균회귀 → 페어 추세, 지표 모델 반대', '2024~26년 손실이거나 효과 소멸. 지표 모델은 반대로 해도 비용 전 +5bps뿐', { t: '실패', c: 'neg' }],
    ['분봉 진입', '15분봉·5분봉 매수 신호 10가지, 처음 보는 기간 dYdX 15분봉', '통과 0', { t: '실패', c: 'neg' }],
    ['아주 보수적·분할', '현금 비중, 3일 분할 진입, 낙폭 5%·하루 2% 정지', '모의 운영 2개에 적용', { t: '반영', c: 'pos' }]]);
  const LOG = [
    ['규칙 기반 단기 판단 (손절·익절·만기 조정)', '1년 −$3,182 ~ −$3,609', '실패'], ['설정 탐색 36·32가지 (역추세·손절 5% 등)', '처음 보는 해 −6.7%', '실패'],
    ['보조지표 28개 머신러닝', '거래당 −23bps (무작위 −20bps)', '실패'], ['매수 신호 10가지 × 2시간·15분·5분봉', '30개 조합 중 통과 0', '실패'],
    ['종목 간 반전 (지표별)', '비용 후 하루 −2 ~ −59bps', '실패'], ['교차 모멘텀 28일', '메이저만 쓰면 2024~26 손실', '실패'],
    ['거래소 간 가격 차익', '가격 차이 ~5bps < 비용 25~30bps', '실패'], ['Hyperliquid 펀딩비 교차 (롱 저펀딩/숏 고펀딩)', '해마다 −23% / +37%', '실패'],
    ['손실 구간 매매 금지 7종 (추세추종)', '모두 기본보다 나쁨', '실패'], ['손실 구간 매매 금지 (펀딩 전략)', '한 해 개선, 다른 해 악화', '실패'],
    ['반대 매매 2종 (추세추종)', '2024 −27%, 2025 −20%', '실패'], ['추세추종 기간 앙상블', '기본 규칙보다 약함', '실패'],
    ['단기 반전 1·7일', '매년 큰 손실', '실패'], ['단기 모멘텀 3·7·14일 (반전의 반대)', '메이저만 쓰면 손실', '실패'],
    ['저변동성', '손실', '실패'], ['변동성 돌파', '2021~23 손실', '실패'], ['BTC 200일선 추세', '2021~23 −56%', '실패'],
    ['페어 평균회귀 (메이저 105쌍)', '매년 손실', '실패'], ['페어 추세 (반대)', '2024년 이후 효과 소멸', '실패'],
    ['요일 효과', '반대 기간 손실', '실패'], ['시간대 효과 (2시간 단위)', '반대 기간 손실', '실패'],
    ['B 알트코인 포함 펀딩비 차익', 'dYdX 알트 호가 스프레드 22~282bps, 깊이 거의 0 → 체결 불가', '폐기'],
    ['A 펀딩비 캐리', '3개 기간 모두 플러스', '통과'], ['B 거래소 간 펀딩비 차익 (BTC·ETH·SOL, 지정가)', '3개 기간 플러스, 연 2~6%', '통과 (작음)'],
    ['C 일봉 추세추종', '2023~26 매년 플러스', '통과'], ['D BAB', '2021~25 플러스, 2026 손실', '통과 (소액)'], ['H HLP 금고', '2023~26 매년 플러스', '통과']];
  table($('logTable'), [['방법', 1, 1], ['결과', 1, 1], ['판정', 1]], LOG.map(([a, b, v]) => [a, b, { t: v, c: v.startsWith('통과') ? 'pos' : 'neg' }]));
  const B = D.books;
  table($('bookTable'), [['모의 장부', 1], ['구성', 1, 1], ['기준 시각', 1], ['자산'], ['손익'], ['상태', 1]], [
    ['v2 보수형', '현금 40% · 펀딩비 차익 40% (BTC·ETH·SOL, 시장가 비용) · 추세추종 20%', B.v2 ? B.v2.as_of.replace('T', ' ').slice(0, 16) : '—', B.v2 ? '$' + B.v2.equity.toLocaleString('en-US') : '—', B.v2 ? pct(B.v2.pnl / 100) : '—', B.v2 && B.v2.halted ? { t: '정지', c: 'neg' } : { t: '운영 중', c: 'pos' }],
    ['v3.1 안정형', 'HLP 40% · 펀딩비 차익 20% (BTC·ETH·SOL, 지정가) · 추세추종 15% · BAB 5% · 현금 20%', B.v3 ? B.v3.as_of.replace('T', ' ').slice(0, 16) : '—', B.v3 ? '$' + B.v3.equity.toLocaleString('en-US') : '—', B.v3 ? pct(B.v3.pnl / 100) : '—', B.v3 && B.v3.halted ? { t: '정지', c: 'neg' } : { t: '운영 중', c: 'pos' }]]);
  const box = $('decideBox'); box.replaceChildren();
  const p = document.createElement('p'); p.textContent = '권장: v3.1 안정형을 4~8주 모의로 지켜본 뒤, 결과가 백테스트와 비슷하면 소액 실거래로 넘어가는 순서입니다. 아래는 직접 정하실 부분입니다.'; box.appendChild(p);
  const ol = document.createElement('ol'); [
    '실거래 시작 여부와 금액: 지갑 서명(주문) 기능을 새로 만들어야 하고, 소액으로 시작합니다. 지금은 어떤 돈도 움직이지 않습니다.',
    'HLP 금고 실제 예치: 가장 단순하고 최근 연 10~16%였지만, Hyperliquid 한 곳에 위험이 몰리고 출금 대기 기간이 있습니다.',
    '현물 거래소 연결(선택): 펀딩비 캐리(A)를 쓰려면 현물을 살 거래소 계좌가 필요합니다. 쓰실 거래소를 알려주시면 연결합니다.',
    '리스크 한도 구조: 펀딩비 차익은 같은 코인을 롱·숏으로 들어 총 노출이 커서, 실거래 전에 지금의 총 노출 30% 한도를 전략별 한도로 바꿔야 합니다.'
  ].forEach((t) => { const li = document.createElement('li'); li.textContent = t; ol.appendChild(li); }); box.appendChild(ol);
  const n = document.createElement('p'); n.className = 'small muted'; n.textContent = '과거 수익은 미래를 보장하지 않습니다. 특히 펀딩비 수익은 시장 열기에 따라 크게 달라지고(2023~24 연 26% → 2025~26 연 9%), HLP는 거래소 사고나 큰 청산 손실 위험이 있습니다.'; box.appendChild(n);
}
render(); let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(render, 150); });
</script>"""
n_methods = 27
body = BODY.replace("__DATA__", json.dumps(data, ensure_ascii=False)).replace("__N__", str(n_methods))
open(OUT_BODY, "w").write(body)
full = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        + body.split("<div class=\"wrap\">")[0] + '</head><body><div class="wrap">' + body.split("<div class=\"wrap\">", 1)[1] + '</body></html>')
open(OUT_FULL, "w").write(full)
print("wrote", OUT_BODY, OUT_FULL)
