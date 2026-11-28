"""Build a standalone HTML report of the money-making strategy search from var-ml/*.json.
  python3 scripts/build_strategy_report.py var-ml var-daily-live/target.json OUT.html
No network needed to view it (no external scripts; fonts fall back to system faces)."""
import json, os, sys

SRC, TARGET, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
J = lambda n: json.load(open(os.path.join(SRC, n))) if os.path.exists(os.path.join(SRC, n)) else None
data = {
    "carry_last": J("funding_carry_last.json"), "carry_old": J("funding_carry_old.json"),
    "spread_last": J("funding_spread_last.json") or J("funding_spread_preview.json"),
    "spread_old": J("funding_spread_old.json"),
    "spread_is_preview": not os.path.exists(os.path.join(SRC, "funding_spread_last.json")),
    "trend": J("trend_daily.json"), "robust": J("trend_robust.json"), "mix": J("portfolio_mix.json"),
    "ml": J("result.json"), "target": json.load(open(TARGET)) if os.path.exists(TARGET) else None,
}
ev = {}
for bar in ("2h", "15m", "5m"):
    e = J(f"event_study_{bar}.json")
    if e:
        ev[bar] = {"passed": sum(v["pass"] for v in e["events"].values()), "n": len(e["events"]),
                   "fresh_sig": sum(1 for v in (e.get("fresh") or {}).values()
                                    if (v.get("raw_primary_net_bps") or -1) > 0 and (v.get(f"exc_{v.get('primary','24h')}_t") or 0) > 2)}
data["events"] = ev
for k in ("carry_last", "carry_old"):          # drop bulky per-market dicts the page doesn't use
    if data[k]:
        data[k].pop("markets", None)
for k in ("tsmom", "long_trend", "xs_mom", "btc_hold"):
    if data["trend"] and k in data["trend"]:
        data["trend"][k].pop("equity", None)

HTML = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>jev-trader 수익 전략 탐색</title>
<style>
:root{--fg:#1b1f24;--muted:#5b646e;--bg:#f6f7f5;--panel:#fff;--line:#dde2de;--ok:#2c7a4b;--warn:#a3701a;--bad:#b13a3a;
--s1:#2f5d9e;--s2:#c0702a;--s3:#5b8f3a;--grid:#e8ebe9;--sans:"IBM Plex Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;
--serif:"IBM Plex Serif",Georgia,serif;color-scheme:light}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--warn:#e0b25a;--bad:#ec7b7b;--s1:#7fa7e0;--s2:#e8a066;--s3:#97c977;--grid:#252a28;color-scheme:dark}}
:root[data-theme="dark"]{--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--warn:#e0b25a;--bad:#ec7b7b;--s1:#7fa7e0;--s2:#e8a066;--s3:#97c977;--grid:#252a28;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:14.5px;line-height:1.55}
.wrap{max-width:1120px;margin:0 auto;padding-block:28px 56px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:30px}
h1{font-family:var(--serif);font-weight:400;font-size:30px;margin:0;text-wrap:balance}
h2{font-size:18px;margin:0;font-weight:600;text-wrap:balance}
h3{font-size:15px;margin:0;font-weight:600}
p{margin:0;max-width:78ch}.muted{color:var(--muted)}.small{font-size:12.5px}
.sec{display:flex;flex-direction:column;gap:12px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px 18px;min-width:0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:6px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600}th.l,td.l{text-align:left}
.pos{color:var(--ok)}.neg{color:var(--bad)}
.pill{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid currentColor}
.verdict{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(250px,100%),1fr));gap:12px}
.vcard{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:8px;padding:14px 16px;display:flex;flex-direction:column;gap:6px;min-width:0}
.vcard.ok{border-left-color:var(--ok)}.vcard.warn{border-left-color:var(--warn)}.vcard.bad{border-left-color:var(--bad)}
.vcard .big{font-family:var(--serif);font-size:24px;font-variant-numeric:tabular-nums}
.chart{position:relative;min-height:260px}.chart svg{display:block;width:100%}
.chart text{fill:var(--muted);font-size:11.5px;font-family:var(--sans)}
.tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.12);white-space:nowrap}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin:0 0 6px;padding:0;list-style:none}
.legend span{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
.callout{border:1px solid var(--line);border-left:4px solid var(--warn);background:var(--panel);border-radius:8px;padding:12px 16px}
ol,ul{margin:6px 0 0;padding-left:1.25em}li{margin:3px 0}
details summary{cursor:pointer}
</style></head><body><div class="wrap">
<header class="sec">
  <h1>jev-trader 수익 전략 탐색</h1>
  <p id="lede"></p>
  <p class="small muted">데이터: Hyperliquid 49개 종목 2시간봉·펀딩비 2년(2024-11~2026-11), 일봉 2020~2026, dYdX 펀딩비. 모든 결과는 비용(수수료·슬리피지) 차감 후. 실제 주문은 넣지 않았습니다.</p>
</header>

<section class="sec" id="verdict"><h2>전략별 판정</h2><div class="verdict" id="vcards"></div></section>

<section class="sec" id="carry">
  <h2>A. 펀딩비 캐리 (현물 롱 + 무기한선물 숏)</h2>
  <p class="muted small">매주 월요일, 최근 7일 펀딩비가 왕복 비용의 절반 이상인 코인에 들어가고, 7일 평균이 0 이하가 되면 나옵니다. 가격 변동은 현물과 선물이 상쇄하고 펀딩비만 받습니다. 아래 수익률은 선물 명목금액 기준이며, 실제 필요한 자본은 약 1.2배입니다.</p>
  <div class="card scroll"><table id="carryTable"></table></div>
  <div class="card"><ul class="legend"><li><span style="background:var(--s1)"></span>상위 10개 집중</li><li><span style="background:var(--s2)"></span>전 종목 균등</li></ul><div class="chart" id="carryChart"></div></div>
  <div class="callout small">Hyperliquid 현물은 이 코인들 거래량이 거의 없습니다(하루 수십~수천 달러). 실제로는 현물을 다른 거래소(중앙화 거래소)에서 사야 해서, 계좌·이체·거래소 위험이 생기고 지금 시스템에는 연결돼 있지 않습니다.</div>
</section>

<section class="sec" id="tsmom">
  <h2>C. 일봉 추세추종 (TSMOM)</h2>
  <p class="muted small">매주 월요일, 코인마다 28일 수익률이 플러스면 롱, 마이너스면 숏. 코인별 변동성으로 크기를 맞추고, 포트폴리오 변동성을 연 20%로 제한합니다. 롱 포지션에 펀딩비 연 10%를 비용으로 넣었습니다.</p>
  <div class="card"><ul class="legend"><li><span style="background:var(--s1)"></span>변동성 20% 목표</li><li><span style="background:var(--s2)"></span>+ 시스템 한도(종목 10%·총 30%)</li></ul><div class="chart" id="tsChart"></div></div>
  <div class="card scroll"><table id="tsYear"></table></div>
  <h3>견고성 점검 (기본 규칙 TSMOM, 연도별 수익률 %)</h3>
  <div class="card scroll"><table id="robust"></table></div>
</section>

<section class="sec" id="mix">
  <h2>TSMOM + 펀딩비 캐리 50:50 (최근 2년, 주간)</h2>
  <div class="card scroll"><table id="mixTable"></table></div>
</section>

<section class="sec" id="spread">
  <h2>B. 거래소 간 펀딩비 차익 (Hyperliquid ↔ dYdX, 선물끼리)</h2>
  <p class="muted small" id="spreadNote"></p>
  <div class="card scroll"><table id="spreadTable"></table></div>
</section>

<section class="sec" id="rejected">
  <h2>안 된 것들</h2>
  <div class="card scroll"><table id="rejTable"></table></div>
</section>

<section class="sec" id="today">
  <h2>오늘의 TSMOM 목표 포지션 (모의, 시스템 한도 적용)</h2>
  <p class="muted small" id="todayNote"></p>
  <div class="card scroll"><table id="todayTable"></table></div>
</section>

<section class="sec" id="next">
  <h2>권장안과 결정이 필요한 것</h2>
  <div class="card" id="nextBox"></div>
</section>

<details class="small muted"><summary>한계</summary><ul>
<li>코인 목록은 현재 거래량 상위 종목이라, 중간에 사라진 코인이 빠져 있습니다(생존 편향). 추세추종은 메이저 15개만으로도 비슷했지만 완전히 없앨 수는 없습니다.</li>
<li>Hyperliquid 일봉은 2023년 이전 구간도 제공되지만, 그 시기는 실제 Hyperliquid 거래가 아니었습니다. 2024년 이후 결과를 따로 표시했습니다.</li>
<li>펀딩비 캐리는 현물과 선물 가격 차이(베이시스) 변화, 급등 시 선물 증거금 추가를 모델링하지 않았습니다.</li>
<li>과거 결과는 미래 수익을 보장하지 않습니다. 특히 추세추종은 2022~2023년처럼 수익이 없거나 손실인 해가 있습니다.</li>
</ul></details>
</div>
<script>
const D = __DATA__;
const $ = (id) => document.getElementById(id);
const f1 = (v) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1);
const f2 = (v) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(2);
const cls = (v) => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
function table(el, head, rows) {
  el.replaceChildren();
  const tr = el.createTHead().insertRow();
  head.forEach(([t, l]) => { const th = document.createElement('th'); th.textContent = t; if (l) th.className = 'l'; tr.appendChild(th); });
  const tb = el.createTBody();
  rows.forEach((r) => { const row = tb.insertRow(); r.forEach((c, i) => { const td = row.insertCell();
    if (c && typeof c === 'object') { td.textContent = c.t; if (c.c) td.className = c.c; } else td.textContent = c ?? '—';
    if (head[i] && head[i][1]) td.classList.add('l'); }); });
}
const num = (v, fmt = f1, suf = '%') => v == null ? { t: '—' } : { t: fmt(v) + suf, c: cls(v) };

// line chart: series = [{name, color, pts:[[x(ms), y]]}], yfmt
function lineChart(el, series, yfmt) {
  const W = el.clientWidth || 700, H = 260, m = { t: 10, r: 14, b: 26, l: 56 };
  const all = series.flatMap((s) => s.pts);
  if (!all.length) { el.textContent = '데이터 없음'; return; }
  const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let y0 = Math.min(...ys), y1 = Math.max(...ys);
  const pad = (y1 - y0) * 0.06 || 1; y0 -= pad; y1 += pad;
  const X = (v) => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = (v) => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H); svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', series.map((s) => s.name).join(', ') + ' 추이');
  const mk = (tag, at) => { const e = document.createElementNS(ns, tag); Object.entries(at).forEach(([k, v]) => e.setAttribute(k, v)); svg.appendChild(e); return e; };
  for (let i = 0; i <= 4; i++) { const v = y0 + (y1 - y0) * i / 4, y = Y(v);
    mk('line', { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: 'var(--grid)' });
    const t = mk('text', { x: m.l - 6, y: y + 4, 'text-anchor': 'end' }); t.textContent = yfmt(v); }
  const nx = Math.max(2, Math.floor((W - m.l - m.r) / 110));
  for (let i = 0; i <= nx; i++) { const v = x0 + (x1 - x0) * i / nx; const d = new Date(v);
    const t = mk('text', { x: X(v), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === nx ? 'end' : 'middle' });
    t.textContent = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`; }
  series.forEach((s) => mk('polyline', { points: s.pts.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' '),
    fill: 'none', stroke: s.color, 'stroke-width': 1.8 }));
  const guide = mk('line', { y1: m.t, y2: H - m.b, stroke: 'var(--muted)', 'stroke-dasharray': '3 3', visibility: 'hidden' });
  const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true;
  const hit = mk('rect', { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: 'transparent' });
  hit.addEventListener('pointermove', (ev) => {
    const r = svg.getBoundingClientRect(); const px = (ev.clientX - r.left) * W / r.width; const xv = x0 + (px - m.l) / (W - m.l - m.r) * (x1 - x0);
    const near = (pts) => pts.reduce((a, b) => Math.abs(b[0] - xv) < Math.abs(a[0] - xv) ? b : a);
    const p0 = near(series[0].pts); guide.setAttribute('x1', X(p0[0])); guide.setAttribute('x2', X(p0[0])); guide.setAttribute('visibility', 'visible');
    const d = new Date(p0[0]); tip.replaceChildren(); const h = document.createElement('div'); h.className = 'muted'; h.textContent = d.toISOString().slice(0, 10); tip.appendChild(h);
    series.forEach((s) => { const p = near(s.pts); const row = document.createElement('div'); row.textContent = `${s.name}: ${yfmt(p[1])}`; row.style.color = s.color; tip.appendChild(row); });
    tip.hidden = false; const left = X(p0[0]) / W * r.width; tip.style.left = Math.min(left + 12, r.width - tip.offsetWidth - 4) + 'px'; tip.style.top = '8px';
  });
  hit.addEventListener('pointerleave', () => { tip.hidden = true; guide.setAttribute('visibility', 'hidden'); });
  el.replaceChildren(svg, tip);
}
const cum = (weekly) => { let e = 0; return weekly.map(([t, v]) => (e += v, [t, e])); };

function render() {
  const cl = D.carry_last, co = D.carry_old, mix = D.mix, tr = D.trend;
  const vt = mix.tsmom_vt20, cap = mix.tsmom_vt20_capped;
  $('lede').textContent = `차트 신호와 보조지표로 방향을 맞추는 방식은 모두 비용을 넘지 못했습니다. 대신 방향 예측이 필요 없는 펀딩비 캐리가 처음 보는 연도에도 연 ${co.top10.apr_pct.toFixed(1)}%(상위 10개, 최대 낙폭 ${co.top10.max_drawdown_pct.toFixed(2)}%)를 냈고, 일봉 추세추종(TSMOM)은 2023년 이후 매년 플러스였습니다. 두 전략을 반반 섞으면 최근 2년 연 ${mix.mix_2y.mix.ann_pct.toFixed(1)}%, 최대 낙폭 ${mix.mix_2y.mix.max_dd_pct.toFixed(1)}%였습니다.`;
  const V = [
    ['ok', '펀딩비 캐리 (A)', `연 ${co.top10.apr_pct.toFixed(1)}%`, `처음 보는 연도, 상위 10개. 최근 연도 ${cl.top10.apr_pct.toFixed(1)}%. 최대 낙폭 0.4% 미만. 현물은 다른 거래소 필요.`],
    ['warn', '일봉 추세추종 TSMOM (C)', `연 ${vt.by_year['2025'].return_pct.toFixed(0)}% (2025)`, `변동성 20% 목표. 2023~2026 매년 플러스, 최대 낙폭 ${vt.all.max_dd_pct.toFixed(0)}%. 시스템 한도 적용 시 2024~26년 +${cap.by_year['2024'].return_pct.toFixed(0)}/+${cap.by_year['2025'].return_pct.toFixed(0)}/+${cap.by_year['2026'].return_pct.toFixed(0)}%.`],
    ['warn', '거래소 간 펀딩비 차익 (B)', D.spread_old && D.spread_last ? `연 ${D.spread_old.top5.apr_pct.toFixed(1)}% / ${D.spread_last.top5.apr_pct.toFixed(1)}%` : '—',
      D.spread_is_preview ? '7개 코인 예비 결과. 전체·처음 보는 연도 검증 진행 중.' : `처음 보는 연도 / 최근 연도, 상위 5개(명목 기준). 두 해 모두 플러스지만 작고, 최근 연도 앞 절반은 ${f2(D.spread_last.top5.H1_pct)}%. 지금 시스템으로 바로 가능.`],
    ['bad', '차트 신호·보조지표 (방향 예측)', '통과 0개', '매수 신호 10가지 × 3개 봉, 지표 28개 학습 모델, 종목 간 비교 모두 비용 후 손실.'],
    ['bad', '거래소 간 가격 차익 (D)', '불가', '가격 차이 중간값 약 5bps, 왕복 비용 25~30bps.'],
  ];
  $('vcards').replaceChildren(...V.map(([k, t, big, d]) => { const c = document.createElement('div'); c.className = 'vcard ' + k;
    const a = document.createElement('h3'); a.textContent = t; const b = document.createElement('div'); b.className = 'big'; b.textContent = big;
    const p = document.createElement('p'); p.className = 'small muted'; p.textContent = d; c.append(a, b, p); return c; }));

  table($('carryTable'), [['구분', 1], ['기간', 1], ['연 수익률'], ['앞 절반'], ['뒤 절반'], ['손실 주 비율'], ['최대 낙폭'], ['수익 종목']], [
    ['상위 10개 집중', '최근 1년 (규칙 정한 기간)', num(cl.top10.apr_pct, f2), num(cl.top10.H1_pct, f2), num(cl.top10.H2_pct, f2), cl.top10.losing_weeks_pct + '%', cl.top10.max_drawdown_pct + '%', '—'],
    ['상위 10개 집중', '그 전 1년 (처음 보는 기간)', num(co.top10.apr_pct, f2), num(co.top10.H1_pct, f2), num(co.top10.H2_pct, f2), co.top10.losing_weeks_pct + '%', co.top10.max_drawdown_pct + '%', '—'],
    ['전 종목 균등', '최근 1년', num(cl.summary.book_apr_on_notional_pct, f2), num(cl.summary.H1_pct, f2), num(cl.summary.H2_pct, f2), cl.summary.losing_weeks_pct + '%', cl.summary.max_drawdown_pct + '%', `${cl.summary.markets_positive}/${cl.summary.markets}`],
    ['전 종목 균등', '그 전 1년 (처음 보는 기간)', num(co.summary.book_apr_on_notional_pct, f2), num(co.summary.H1_pct, f2), num(co.summary.H2_pct, f2), co.summary.losing_weeks_pct + '%', co.summary.max_drawdown_pct + '%', `${co.summary.markets_positive}/${co.summary.markets}`],
  ]);
  const ew = (co.weekly_book_pct || []).concat(cl.weekly_book_pct || []);
  lineChart($('carryChart'), [
    { name: '상위 10개', color: 'var(--s1)', pts: cum(co.top10.weekly.concat(cl.top10.weekly)) },
    { name: '전 종목 균등', color: 'var(--s2)', pts: cum(ew) }], (v) => v.toFixed(1) + '%');

  const eqPts = (arr) => arr.map(([d, v]) => [Date.parse(d + 'T00:00:00Z'), (v - 1) * 100]);
  lineChart($('tsChart'), [
    { name: '변동성 20%', color: 'var(--s1)', pts: eqPts(mix.equity.tsmom_vt20) },
    { name: '시스템 한도', color: 'var(--s2)', pts: eqPts(mix.equity.tsmom_vt20_capped) }], (v) => (v >= 0 ? '+' : '') + v.toFixed(0) + '%');
  const yrs = Object.keys(tr.tsmom.by_year);
  const yrow = (name, by, all) => [name, ...yrs.map((y) => num(by[y] && by[y].return_pct)), all.sharpe == null ? '—' : all.sharpe.toFixed(2), all.max_dd_pct + '%'];
  table($('tsYear'), [['전략', 1], ...yrs.map((y) => [y]), ['샤프'], ['최대 낙폭']], [
    yrow('TSMOM 기본', tr.tsmom.by_year, tr.tsmom.all),
    yrow('TSMOM 변동성 20% 목표', vt.by_year, vt.all),
    yrow('위 + 시스템 한도 (10%/30%)', cap.by_year, cap.all),
    yrow('교차 모멘텀 (기각)', tr.xs_mom.by_year, tr.xs_mom.all),
    yrow('BTC 보유', tr.btc_hold.by_year, tr.btc_hold.all)]);
  const rb = D.robust.tsmom, ry = ['2021', '2022', '2023', '2024', '2025', '2026'];
  const NAMES = { 'reference (all coins, 2021+)': '기준 (전 종목)', 'majors since 2020 only': '메이저 15개만', 'HL era 2024+': 'Hyperliquid 시기 (2024~)',
    'costs x2': '비용 2배', 'long funding 30%/yr': '롱 펀딩비 연 30%', 'lookback 14d': '기간 14일', 'lookback 56d': '기간 56일', 'majors + costs x2 + funding 30%': '메이저 + 비용 2배 + 펀딩 30%' };
  table($('robust'), [['조건', 1], ...ry.map((y) => [y]), ['최대 낙폭']], Object.entries(rb).map(([k, v]) => [NAMES[k] || k, ...ry.map((y) => num(v.by_year[y])), v.max_dd_pct + '%']));

  const m2 = mix.mix_2y;
  table($('mixTable'), [['구성', 1], ['2년 누적'], ['연 환산'], ['샤프'], ['최대 낙폭'], ['손실 주 비율']], [
    ['TSMOM (변동성 20%)', num(m2.tsmom.return_pct), num(m2.tsmom.ann_pct), m2.tsmom.sharpe.toFixed(2), m2.tsmom.max_dd_pct + '%', m2.tsmom.losing_weeks_pct + '%'],
    ['펀딩비 캐리 (상위 10)', num(m2.carry.return_pct), num(m2.carry.ann_pct), m2.carry.sharpe.toFixed(2), m2.carry.max_dd_pct + '%', m2.carry.losing_weeks_pct + '%'],
    ['50:50 혼합', num(m2.mix.return_pct), num(m2.mix.ann_pct), m2.mix.sharpe.toFixed(2), m2.mix.max_dd_pct + '%', m2.mix.losing_weeks_pct + '%']]);

  const sl = D.spread_last, so = D.spread_old;
  $('spreadNote').textContent = (D.spread_is_preview ? '예비 결과(7개 코인, 최근 1년). 나머지 코인과 처음 보는 연도는 데이터 수집 중이라 확정 전입니다. ' : '') +
    '펀딩비가 높은 거래소에서 숏, 낮은 거래소에서 롱. 같은 코인 선물끼리라 가격 변동은 상쇄됩니다. 증거금은 양쪽 합쳐 명목의 약 40%(5배)입니다.';
  const srow = (name, period, r) => r ? [name, period, num(r.apr_pct, f2), num(r.H1_pct, f2), num(r.H2_pct, f2), r.losing_weeks_pct + '%', r.max_drawdown_pct + '%', r.coins] : null;
  table($('spreadTable'), [['구분', 1], ['기간', 1], ['연 수익률'], ['앞 절반'], ['뒤 절반'], ['손실 주 비율'], ['최대 낙폭'], ['코인 수']],
    [srow('상위 5개', '최근 1년', sl && sl.top5), srow('전 코인 균등', '최근 1년', sl && sl.all), srow('상위 5개', '그 전 1년', so && so.top5), srow('전 코인 균등', '그 전 1년', so && so.all)].filter(Boolean));

  const ml = D.ml.walk_forward, mf = D.ml.fresh || {};
  const evs = D.events;
  table($('rejTable'), [['방법', 1], ['결과', 1], ['판정', 1]], [
    ['매수 신호 10가지 (RSI·볼린저·돌파·골든크로스·MACD·급락·펀딩·거래량·스토캐스틱·눌림)', Object.entries(evs).map(([b, e]) => `${b}: ${e.passed}/${e.n} 통과`).join(', ') + ' · 처음 보는 기간 유의 0개', { t: '기각', c: 'neg' }],
    ['보조지표 28개 학습 모델 (월별 검증)', `거래당 ${f1(ml.gbm.mean_net_bps)}bps (무작위 ${f1(ml.gbm_shuffled.mean_net_bps)}bps) · 처음 보는 기간 ${mf.gbm ? f1(mf.gbm.mean_net_bps) : '—'}bps`, { t: '기각', c: 'neg' }],
    ['종목 간 반전 (많이 오른 종목 숏)', '비용 후 하루 −2~−59bps', { t: '기각', c: 'neg' }],
    ['교차 모멘텀 (주간)', '메이저만 쓰면 2024~26년 손실, 기간 56일이면 거의 0', { t: '기각', c: 'neg' }],
    ['손절·익절·역추세 설정 탐색', '처음 보는 연도에서 −6.7%', { t: '기각', c: 'neg' }],
    ['거래소 간 가격 차익', '가격 차이 중간값 ~5bps, 왕복 비용 25~30bps', { t: '기각', c: 'neg' }]]);

  const t = D.target;
  if (t) {
    $('todayNote').textContent = `${t.as_of} 종가 기준, 자본 $${t.equity.toLocaleString('en-US')}. 총 노출 ${(t.gross * 100).toFixed(1)}% (변동성 목표로 ×${t.vol_scale}, 총 한도 30%로 ×${t.gross_cap_scale}), 순 노출 ${(t.net * 100).toFixed(1)}%. 주문은 보내지 않았습니다.`;
    table($('todayTable'), [['코인', 1], ['방향', 1], ['목표 비중'], ['명목 금액']],
      Object.entries(t.weights).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).map(([c, w]) => [c, w > 0 ? '롱' : '숏', { t: (w * 100).toFixed(2) + '%', c: cls(w) }, '$' + Math.round(Math.abs(w) * t.equity).toLocaleString('en-US')]));
  }
  const nb = $('nextBox'); nb.replaceChildren();
  const P = (txt, c) => { const p = document.createElement('p'); p.textContent = txt; if (c) p.className = c; nb.appendChild(p); return p; };
  P('권장: 방향 예측 대신 구조적 수익원(펀딩비)과 검증된 일봉 추세추종을 함께 쓰는 것입니다. 바로 할 수 있는 것과 결정이 필요한 것은 아래와 같습니다.');
  const ol = document.createElement('ol'); [
    'TSMOM 모의 운영: 코드와 오늘의 목표 포지션은 준비됐습니다. 주 1회 리밸런싱을 모의로 몇 주 돌려 실제 체결과 비교하는 것을 권합니다.',
    '리스크 한도: 지금 한도(총 노출 30%, 낙폭 15%에서 정지)에서는 TSMOM 수익이 연구 결과의 약 1/3이고, 2023년에는 낙폭 15%를 넘어 정지했을 것입니다. 한도를 바꿀지는 직접 정하실 부분입니다.',
    '펀딩비 캐리: 현물을 살 거래소 계좌가 필요합니다(Hyperliquid 현물은 유동성이 거의 없음). 어느 거래소를 쓸지 정해 주시면 그쪽 시세·주문 연결을 만들 수 있습니다.',
    `거래소 간 펀딩비 차익: 지금 시스템(Hyperliquid+dYdX)으로 바로 가능합니다. 명목 기준 연 ${D.spread_old.top5.apr_pct.toFixed(1)}%(처음 보는 연도), ${D.spread_last.top5.apr_pct.toFixed(1)}%(최근 연도)로 작지만 두 해 모두 플러스였습니다. 증거금이 명목의 약 40%라 자본 대비로는 약 2.5배지만, 급등락 때 한쪽 청산 위험을 관리해야 합니다.`,
    '실제 주문: 아직 어떤 전략도 실제 돈으로 돌리지 않았습니다. 실거래는 지갑 서명 기능과 별도 승인이 필요합니다.'
  ].forEach((s) => { const li = document.createElement('li'); li.textContent = s; ol.appendChild(li); }); nb.appendChild(ol);
}
render();
let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(render, 150); });
</script></body></html>"""
open(OUT, "w").write(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False)))
print("wrote", OUT, os.path.getsize(OUT))
