"""Day-trading asset analysis page (day_trading.json, im_deep.json, hl_depth.json).
  python3 scripts/build_daytrading_report.py var-ml OUT_BODY.html OUT_FULL.html"""
import json, os, sys

SRC, OUT_BODY, OUT_FULL = sys.argv[1:4]
d = json.load(open(os.path.join(SRC, "day_trading.json")))
im = json.load(open(os.path.join(SRC, "im_deep.json")))
depth = json.load(open(os.path.join(SRC, "hl_depth.json")))
vb = d["vb (15bps)"]["assets"]
vb_pts = [[c, v["design"]["sharpe"], v["test"]["sharpe"], v["design"]["ann_pct"], v["test"]["ann_pct"]]
          for c, v in vb.items() if v["design"] and v["test"]]
hl, dy = im["hyperliquid_2025_26"]["per_coin_split12"], im["dydx_2024_25_unseen"]["per_coin_split12"]
im_pts = [[c, dy[c]["sharpe"], hl[c]["sharpe"], dy[c]["ann_pct"], hl[c]["ann_pct"]] for c in hl if c in dy]
H, Y = im["hyperliquid_2025_26"], im["dydx_2024_25_unseen"]
strat = []
for name, key in (("변동성 돌파 k=0.5 (비용 15bps)", "vb (15bps)"), ("변동성 돌파 (비용 10bps)", "vb (10bps)"), ("변동성 돌파 + 5일선 필터", "vb_ma5"), ("변동성 돌파 롱·숏", "vb_ls")):
    r = d[key]
    strat.append([name, "2021~23 → 2024~26", r["book_design"]["ann_pct"], r["book_test"]["ann_pct"], r["rank_corr_design_test"],
                  ", ".join(r["top5_by_design"]), r["top5_test_ann_pct"]])
for split in (8, 12, 16):
    a = H[f"split{split}_cost15_crypto"]["all"]["ann_pct"]; b = Y[f"split{split}_cost15_crypto"]["all"]["ann_pct"]
    strat.append([f"장중 모멘텀 ({split}시 UTC 기준)", "dYdX 2024~25 → HL 2025~26", b, a, None, "", None])
data = {"vb": vb_pts, "im": im_pts, "strat": strat, "depth": depth,
        "vb_rc": d["vb (15bps)"]["rank_corr_design_test"]}

BODY = r"""<title>데이트레이딩 종목 분석</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
:root{--fg:#1b1f24;--muted:#5b646e;--bg:#f5f6f3;--panel:#fff;--line:#dde2de;--ok:#2c7a4b;--bad:#b13a3a;--accent:#2f5d9e;--dot:#2f5d9e;--grid:#e8ebe9;
--sans:"IBM Plex Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;--serif:"IBM Plex Serif",Georgia,serif}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--bad:#ec7b7b;--accent:#7fa7e0;--dot:#7fa7e0;--grid:#252a28;color-scheme:dark}}
:root[data-theme="dark"]{--fg:#e5e8e6;--muted:#9aa29f;--bg:#131615;--panel:#1b1f1e;--line:#2d3331;--ok:#6cc08b;--bad:#ec7b7b;--accent:#7fa7e0;--dot:#7fa7e0;--grid:#252a28;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:14.5px;line-height:1.6}
.wrap{max-width:1060px;margin:0 auto;padding-block:28px 56px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:flex;flex-direction:column;gap:28px}
h1{font-family:var(--serif);font-weight:400;font-size:30px;margin:0;text-wrap:balance}h2{font-size:18px;margin:0;font-weight:600;text-wrap:balance}
p{margin:0;max-width:76ch}.muted{color:var(--muted)}.small{font-size:12.5px}
.sec{display:flex;flex-direction:column;gap:12px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px 18px;min-width:0}.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:7px 9px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}th.l,td.l{text-align:left}
.pos{color:var(--ok)}.neg{color:var(--bad)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));gap:14px}
.chart{position:relative}.chart svg{display:block;width:100%}.chart text{fill:var(--muted);font-size:11px;font-family:var(--sans)}
.tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.12);white-space:nowrap}
.rec{border-left:4px solid var(--accent)}ul{margin:6px 0 0;padding-left:1.2em}li{margin:4px 0}
</style>
<div class="wrap">
<header class="sec"><h1>데이트레이딩 종목 분석</h1><p id="lede"></p>
<p class="small muted">모든 포지션은 같은 날(UTC) 안에 열고 닫습니다. 규칙은 결과를 보기 전에 정했고, 비용은 하루 왕복 15bps(수수료+슬리피지)입니다. 데이터: Hyperliquid 일봉 2021~2026(코인 24개), 2시간봉 2025~26(코인 39개), dYdX 2시간봉 2024~25(코인 15개).</p></header>
<section class="sec"><h2>전략별 결과 (코인 균등 포트폴리오, 연 수익률)</h2><div class="card scroll"><table id="strat"></table></div></section>
<section class="sec"><h2>앞에서 좋았던 코인이 뒤에서도 좋았나</h2>
<p class="small muted">점 하나가 코인 하나입니다. 가로는 앞 기간, 세로는 뒤 기간의 샤프 지수(위험 대비 수익). 좋은 코인이 계속 좋다면 점들이 오른쪽 위로 몰려야 합니다.</p>
<div class="grid2"><div class="card"><h2 class="small">변동성 돌파: 2021~23 → 2024~26</h2><div class="chart" id="sc1"></div></div>
<div class="card"><h2 class="small">장중 모멘텀(12시): dYdX 2024~25 → Hyperliquid 2025~26</h2><div class="chart" id="sc2"></div></div></div>
<div class="card scroll"><table id="coinTable"></table></div></section>
<section class="sec"><h2>데이트레이딩 비용이 가장 낮은 코인 (Hyperliquid 실시간 호가)</h2>
<p class="small muted">매일 사고파는 데이트레이딩은 비용이 수익을 좌우합니다. 스프레드가 좁고 호가가 두꺼운 코인일수록 유리합니다.</p>
<div class="card scroll"><table id="depth"></table></div></section>
<section class="sec"><h2>결론</h2><div class="card rec" id="concl"></div></section>
</div>
<script>
const D = __DATA__, $ = (i) => document.getElementById(i);
const f1 = (v) => v == null ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1);
const cls = (v) => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
const pct = (v) => ({ t: v == null ? '—' : f1(v) + '%', c: cls(v) });
function table(el, head, rows) { el.replaceChildren(); const tr = el.createTHead().insertRow();
  head.forEach(([t, l]) => { const th = document.createElement('th'); th.textContent = t; if (l) th.className = 'l'; tr.appendChild(th); });
  const tb = el.createTBody(); rows.forEach((r) => { const row = tb.insertRow(); r.forEach((c, i) => { const td = row.insertCell();
    if (c && typeof c === 'object') { td.textContent = c.t; if (c.c) td.className = c.c; } else td.textContent = c ?? '—'; if (head[i][1]) td.classList.add('l'); }); }); }
function scatter(el, pts, xl, yl) {
  const W = el.clientWidth || 460, H = Math.min(360, W * 0.8), m = { t: 12, r: 14, b: 40, l: 44 };
  const xs = pts.map((p) => p[1]), ys = pts.map((p) => p[2]);
  const lo = Math.min(-1, ...xs, ...ys), hi = Math.max(1, ...xs, ...ys); const pad = (hi - lo) * 0.08;
  const x0 = lo - pad, x1 = hi + pad;
  const X = (v) => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = (v) => H - m.b - (v - x0) / (x1 - x0) * (H - m.t - m.b);
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'); svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H);
  svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `${xl} 대비 ${yl} 코인별 샤프 지수 산점도`);
  const mk = (t, a) => { const e = document.createElementNS(ns, t); Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v)); svg.appendChild(e); return e; };
  for (let v = Math.ceil(x0); v <= Math.floor(x1); v++) {
    mk('line', { x1: X(v), x2: X(v), y1: m.t, y2: H - m.b, stroke: v === 0 ? 'var(--muted)' : 'var(--grid)' });
    mk('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: v === 0 ? 'var(--muted)' : 'var(--grid)' });
    mk('text', { x: X(v), y: H - m.b + 14, 'text-anchor': 'middle' }).textContent = v; mk('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }).textContent = v; }
  mk('text', { x: (m.l + W - m.r) / 2, y: H - 6, 'text-anchor': 'middle' }).textContent = xl;
  const yt = mk('text', { x: 12, y: (m.t + H - m.b) / 2, 'text-anchor': 'middle', transform: `rotate(-90 12 ${(m.t + H - m.b) / 2})` }); yt.textContent = yl;
  const tip = document.createElement('div'); tip.className = 'tip'; tip.hidden = true;
  pts.forEach((p) => { const c = mk('circle', { cx: X(p[1]), cy: Y(p[2]), r: 5, fill: 'var(--dot)', 'fill-opacity': 0.75 });
    const show = () => { tip.textContent = `${p[0]}: ${f1(p[3])}% → ${f1(p[4])}% (샤프 ${p[1].toFixed(2)} → ${p[2].toFixed(2)})`; tip.hidden = false;
      const r = svg.getBoundingClientRect(); tip.style.left = Math.min(X(p[1]) / W * r.width + 10, r.width - tip.offsetWidth - 4) + 'px'; tip.style.top = Math.max(0, Y(p[2]) / H * r.height - 34) + 'px'; };
    c.addEventListener('pointerenter', show); c.addEventListener('pointerleave', () => { tip.hidden = true; }); });
  el.replaceChildren(svg, tip);
}
function render() {
  $('lede').textContent = `데이트레이딩으로 돈이 계속 되는 코인은 찾지 못했습니다. 변동성 돌파는 2021~23년 연 ${f1(D.strat[0][2])}%였지만 2024~26년 ${f1(D.strat[0][3])}%로 효과가 사라졌고, 장중 모멘텀은 한 해 플러스, 다른 해 큰 손실이었습니다. 무엇보다 앞 기간에 좋았던 코인이 뒤 기간에도 좋을 확률이 동전 던지기 수준이라(순위 상관 ${D.vb_rc}), 백테스트로 "데이트레이딩하기 좋은 코인"을 고르는 것 자체가 의미가 없었습니다.`;
  table($('strat'), [['전략', 1], ['기간', 1], ['앞 기간'], ['뒤 기간'], ['코인 순위 유지(상관)'], ['앞 기간 상위 5개', 1], ['그 5개의 뒤 기간']],
    D.strat.map((r) => [r[0], r[1], pct(r[2]), pct(r[3]), r[4] == null ? '—' : r[4].toFixed(2), r[5] || '—', r[6] == null ? '—' : pct(r[6])]));
  scatter($('sc1'), D.vb, '2021~23 샤프', '2024~26 샤프'); scatter($('sc2'), D.im, 'dYdX 2024~25 샤프', 'HL 2025~26 샤프');
  table($('coinTable'), [['코인', 1], ['변동성 돌파 2021~23'], ['2024~26'], ['장중 모멘텀 dYdX 2024~25'], ['HL 2025~26']],
    D.vb.slice().sort((a, b) => b[1] - a[1]).map((v) => { const m = D.im.find((x) => x[0] === v[0]); return [v[0], pct(v[3]), pct(v[4]), m ? pct(m[3]) : '—', m ? pct(m[4]) : '—']; }));
  table($('depth'), [['코인', 1], ['스프레드'], ['±0.1% 안의 호가 금액']], D.depth.slice().sort((a, b) => b[2] - a[2]).map((r) => [r[0], r[1].toFixed(2) + 'bps', '$' + r[2].toLocaleString('en-US')]));
  const c = $('concl'); c.replaceChildren(); const ul = document.createElement('ul'); [
    '시험한 데이트레이딩 규칙(변동성 돌파 3종, 장중 모멘텀 3개 기준 시각, 앞서 시험한 분봉 매수 신호 10가지)은 처음 보는 기간에서 모두 버티지 못했습니다.',
    '코인 고르기: 앞 기간 1등이 뒤 기간에 꼴찌가 되는 경우가 흔했습니다(예: 변동성 돌파 ZRO 연 +165% → −56%, SOL +71% → −26%). 과거 성적으로 고른 코인은 믿을 수 없습니다.',
    '그래도 데이트레이딩을 한다면: 비용이 가장 낮은 BTC·ETH·SOL(Hyperliquid 스프레드 0.1~0.6bps, 호가 수십억 원)이 유리하고, 지정가 주문으로 수수료를 줄여야 합니다. 비용이 10bps에서 25bps로 늘면 변동성 돌파는 연 +6%에서 −15%로 바뀌었습니다.',
    '지금까지 검증을 통과한 건 데이트레이딩이 아닌 방식(HLP 금고, 펀딩비, 일봉 추세추종)뿐입니다. 데이트레이딩 전략을 모의 운영으로 실시간 검증해 볼 수는 있지만, 백테스트상 기대 수익은 0 근처입니다.'
  ].forEach((t) => { const li = document.createElement('li'); li.textContent = t; ul.appendChild(li); }); c.appendChild(ul);
}
render(); let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(render, 150); });
</script>"""
body = BODY.replace("__DATA__", json.dumps(data, ensure_ascii=False))
open(OUT_BODY, "w").write(body)
head, rest = body.split('<div class="wrap">', 1)
open(OUT_FULL, "w").write('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
                          + head + '</head><body><div class="wrap">' + rest + '</body></html>')
print("wrote", OUT_BODY, OUT_FULL)
