"""Home page of the local paper-trading tool: DATA/index.html (one file, no internet needed).
Called by scripts/auto_daily.py after each daily cycle; can also be run alone:

  python3 scripts/build_local_home.py ~/jev-trader-data
"""
import html, json, os, sys

DASHBOARD_URL = "https://claude.ai/artifact/3qZ4aHMNfmB7EhkfCQcCLy"
LABELS = {"v2": "v2 보수형", "v3": "v3.1 안정형"}
FWD = [("stock_vb", "주식 무기한선물 · 변동성 돌파", "연 +19.8%"), ("stock_vb_weekdays", "같은 규칙, 평일만 (참고)", "—"),
       ("commodity_im", "원자재 무기한선물 · 장중 모멘텀", "연 +23.7%")]
E = html.escape


def money(v, sign=False):
    if v is None:
        return "—"
    return (f"{v:+,.2f}" if sign else f"{v:,.2f}") + "달러"


def cls(v):
    return "" if v is None else ("pos" if v >= 0 else "neg")


def chart(history):
    pts = {k: [(i, r[k]) for i, r in enumerate(history) if r.get(k) is not None] for k in ("v2", "v3")}
    n = len(history)
    if n < 2 or not any(len(p) >= 2 for p in pts.values()):
        return '<p class="muted small">기록이 이틀 이상 쌓이면 자산 변화 그래프가 여기에 나옵니다.</p>'
    vals = [v for p in pts.values() for _, v in p] + [10000.0]
    lo, hi = min(vals), max(vals)
    pad = max(5.0, (hi - lo) * 0.15)
    lo, hi = lo - pad, hi + pad
    W, H, L, R, T, B = 720, 220, 64, 12, 10, 26
    x = lambda i: L + (W - L - R) * (i / (n - 1))
    y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))
    ticks = [lo + (hi - lo) * k / 4 for k in range(5)]
    g = "".join(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
                f'<text x="{L - 6}" y="{y(t) + 4:.1f}" text-anchor="end">{t:,.0f}</text>' for t in ticks)
    g += f'<line class="base" x1="{L}" x2="{W - R}" y1="{y(10000):.1f}" y2="{y(10000):.1f}"/>'
    for i in sorted({0, n // 2, n - 1}):
        g += f'<text x="{x(i):.1f}" y="{H - 6}" text-anchor="middle">{E(history[i]["date"][5:])}</text>'
    for k, c in (("v2", "s2"), ("v3", "s3")):
        p = pts[k]
        if len(p) >= 2:
            d = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in p)
            g += f'<polyline class="{c}" fill="none" points="{d}"/><circle class="{c}f" cx="{x(p[-1][0]):.1f}" cy="{y(p[-1][1]):.1f}" r="3.5"/>'
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="날짜별 모의 장부 자산 (점선은 시작 금액 10,000달러)">{g}</svg>'
            '<div class="legend small"><span><i class="sw s2b"></i>v2 보수형</span><span><i class="sw s3b"></i>v3.1 안정형</span>'
            '<span><i class="sw baseb"></i>시작 10,000달러</span></div>')


def book_card(name, b):
    if not b:
        return f'<div class="card"><h3>{LABELS[name]}</h3><p class="muted">아직 결과가 없습니다.</p></div>'
    halted = b.get("halted")
    pill = f'<span class="pill bad">정지됨: {E(str(halted))}</span>' if halted else '<span class="pill ok">정상 운영</span>'
    rows = [("순 펀딩", money(b.get("funding_total"), True)), ("낸 수수료", money(b.get("fees_total")))]
    if b.get("hlp_earned") is not None:
        rows.append(("HLP 수익", money(b.get("hlp_earned"), True)))
    rows.append(("펀딩비 스프레드 보유", ", ".join(b.get("b_coins") or []) or "없음"))
    ev = b.get("events") or []
    return (f'<div class="card book"><div class="row"><h3>{LABELS[name]}</h3>{pill}</div>'
            f'<div class="big">{money(b.get("equity"))}</div>'
            f'<div class="{cls(b.get("pnl"))}">시작 10,000달러 대비 {money(b.get("pnl"), True)}</div>'
            '<dl>' + "".join(f"<dt>{E(k)}</dt><dd>{E(v)}</dd>" for k, v in rows) + '</dl>'
            + (f'<p class="small muted">오늘 이벤트: {E(", ".join(map(str, ev)))}</p>' if ev else "")
            + f'<a href="{"paper" if name == "v2" else "paper3"}/report.html">자세한 장부 보기 →</a></div>')


def fwd_table(fwd):
    if not fwd:
        return '<p class="muted small">2026-11-30부터 하루가 끝날 때마다 채점합니다. 첫 결과는 그다음 실행에서 나옵니다.</p>'
    rows = ""
    for key, label, ref in FWD:
        a, b = fwd.get(key + "_10bps") or {}, fwd.get(key + "_6bps") or {}
        rows += (f'<tr><td class="l">{E(label)}</td><td>{a.get("days", 0)}일</td>'
                 f'<td class="{cls(a.get("return_pct"))}">{a.get("return_pct", 0):+.2f}%</td>'
                 f'<td class="{cls(b.get("return_pct"))}">{b.get("return_pct", 0):+.2f}%</td><td>{ref}</td></tr>')
    days = (fwd.get("stock_vb_10bps") or {}).get("days", 0)
    note = "아직 판단하기에는 너무 짧습니다. 약 60거래일이 쌓여야 합니다." if days < 60 else "60거래일이 넘었습니다. 백테스트 기대치와 비교해 판단할 수 있습니다."
    return ('<div class="scroll"><table><thead><tr><th class="l">규칙</th><th>채점한 날</th><th>누적 (10bps)</th><th>누적 (6bps)</th>'
            f'<th>백테스트 기대 (10bps)</th></tr></thead><tbody>{rows}</tbody></table></div><p class="small muted">{note}</p>')


def build(data, result, history):
    books = result.get("books") or {}
    errs = result.get("errors") or []
    halted = [LABELS[k] for k, b in books.items() if b and b.get("halted")]
    banner = ""
    if errs:
        banner += f'<div class="banner bad">이번 실행에서 문제가 있었습니다: {E("; ".join(errs))}. 인터넷 연결을 확인하고 <code>jev run</code>으로 다시 실행하세요. 자세한 내용은 <a href="logs/daily.log">로그</a>에 있습니다.</div>'
    if halted:
        banner += (f'<div class="banner bad">{E(", ".join(halted))} 장부가 위험 한도에 걸려 정지됐습니다. 자동으로 다시 켜지지 않습니다. '
                   '장부를 검토한 뒤에만 재개하세요.</div>')
    page = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>jev-trader 모의운영</title>
<style>
:root{{--fg:#1c2024;--muted:#5d666f;--bg:#f4f5f2;--panel:#fff;--line:#dfe3df;--ok:#2b7a4b;--bad:#b23b3b;--s2:#3f6fb5;--s3:#c0702c;--grid:#e9ece9;color-scheme:light;
--sans:-apple-system,"Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif}}
@media (prefers-color-scheme: dark){{:root:not([data-theme="light"]){{--fg:#e4e7e5;--muted:#9aa29e;--bg:#141716;--panel:#1c201f;--line:#2e3432;--ok:#6cc08b;--bad:#ec7b7b;--s2:#86aee8;--s3:#e8a46a;--grid:#262b29;color-scheme:dark}}}}
:root[data-theme="dark"]{{--fg:#e4e7e5;--muted:#9aa29e;--bg:#141716;--panel:#1c201f;--line:#2e3432;--ok:#6cc08b;--bad:#ec7b7b;--s2:#86aee8;--s3:#e8a46a;--grid:#262b29;color-scheme:dark}}
body{{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:15px;line-height:1.55}}
.wrap{{max-width:980px;margin:0 auto;padding:24px max(16px,env(safe-area-inset-right,0px)) 48px max(16px,env(safe-area-inset-left,0px));display:flex;flex-direction:column;gap:22px}}
h1{{font-size:26px;margin:0;font-weight:650}} h2{{font-size:17px;margin:0}} h3{{font-size:15px;margin:0}}
p{{margin:0;max-width:72ch}} .muted{{color:var(--muted)}} .small{{font-size:12.5px}} a{{color:inherit}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;min-width:0;display:flex;flex-direction:column;gap:8px}}
.grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:14px}}
.row{{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}}
.big{{font-size:28px;font-weight:600;font-variant-numeric:tabular-nums}}
.pos{{color:var(--ok)}} .neg{{color:var(--bad)}}
.pill{{font-size:12px;padding:1px 9px;border-radius:999px;border:1px solid currentColor}} .pill.ok{{color:var(--ok)}} .pill.bad{{color:var(--bad)}}
.banner{{border:1px solid currentColor;border-radius:10px;padding:12px 14px}} .banner.bad{{color:var(--bad)}}
dl{{display:grid;grid-template-columns:auto 1fr;gap:3px 14px;margin:0;font-size:13.5px}} dt{{color:var(--muted)}} dd{{margin:0;text-align:right;font-variant-numeric:tabular-nums}}
table{{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}} th,td{{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}
th{{color:var(--muted);font-weight:600}} .l{{text-align:left}} .scroll{{overflow-x:auto}}
svg{{width:100%;height:auto;display:block}} svg text{{fill:var(--muted);font-size:11px}} .grid{{stroke:var(--grid)}} .base{{stroke:var(--muted);stroke-dasharray:4 4}}
.s2{{stroke:var(--s2);stroke-width:2}} .s3{{stroke:var(--s3);stroke-width:2}} .s2f{{fill:var(--s2)}} .s3f{{fill:var(--s3)}}
.legend{{display:flex;gap:14px;flex-wrap:wrap;color:var(--muted)}} .legend span{{display:inline-flex;align-items:center;gap:6px}}
.sw{{width:10px;height:10px;border-radius:2px;display:inline-block}} .s2b{{background:var(--s2)}} .s3b{{background:var(--s3)}} .baseb{{background:var(--muted)}}
code{{font-family:ui-monospace,Menlo,monospace;font-size:13px;background:var(--grid);padding:1px 5px;border-radius:4px}}
ul{{margin:0;padding-left:1.2em;display:flex;flex-direction:column;gap:5px}}
</style></head><body><div class="wrap">
<header style="display:flex;flex-direction:column;gap:6px">
  <h1>jev-trader 모의운영</h1>
  <p class="muted">매일 아침 자동으로 실행되는 모의 투자입니다. 실제 주문은 나가지 않습니다. 마지막 실행: <span data-utc="{E(result.get('finished', ''))}">{E(result.get('finished', ''))}</span></p>
</header>
{banner}
<section class="grid2">{book_card("v2", books.get("v2"))}{book_card("v3", books.get("v3"))}</section>
<section class="card"><h2>자산 변화</h2>{chart(history)}</section>
<section class="card"><h2>데이트레이딩 실시간 검증</h2>{fwd_table(result.get("forward"))}</section>
<section class="card"><h2>최종 결론 (2026-11-29)</h2><ul>
  <li><b>코인 v3.1 안정형</b>이 가장 믿을 만한 조합입니다. 백테스트 연 12.4%, 최대 낙폭 3.3%. 지금 이 툴이 모의로 돌리는 장부입니다.</li>
  <li><b>장기 투자</b>는 60/40(연 9.7%)이나 나스닥100 + 200일선(연 10.7%, 낙폭 22%)이 검증을 통과했습니다. 일반 증권 계좌용입니다.</li>
  <li><b>데이트레이딩</b>은 하루 평균 0.05% 수준입니다. 코인은 수익이 없고, 주식 무기한선물 변동성 돌파만 후보로 남아 실시간 검증 중입니다.</li>
  <li><b>하루 1~2% 목표는 불가능</b>합니다. 레버리지 20배면 계좌가 사라집니다.</li>
  <li>약 60거래일 모의 결과가 백테스트와 비슷하면, 그때 소액 실거래를 따로 결정합니다.</li>
</ul><p class="small muted">전체 연구 결과: <a href="{DASHBOARD_URL}">전 자산 투자 검증 보고서</a></p></section>
<section class="card"><h2>명령어</h2><ul class="small">
  <li><code>~/jev-trader/mac/jev status</code> 오늘 결과 요약</li>
  <li><code>~/jev-trader/mac/jev run</code> 지금 바로 실행 (하루에 여러 번 해도 분할 매수는 하루 한 번만 진행)</li>
  <li><code>~/jev-trader/mac/jev open</code> 이 화면 열기 · <code>~/jev-trader/mac/jev logs</code> 실행 기록 보기</li>
  <li><code>~/jev-trader/mac/jev stop</code> 자동 실행 끄기 · <code>~/jev-trader/mac/jev start</code> 다시 켜기</li>
</ul></section>
</div>
<script>document.querySelectorAll('[data-utc]').forEach(function(e){{var d=new Date(e.getAttribute('data-utc'));if(!isNaN(d))e.textContent=d.toLocaleString('ko-KR');}});</script>
</body></html>"""
    open(os.path.join(data, "index.html"), "w").write(page)


if __name__ == "__main__":
    d = os.path.abspath(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/jev-trader-data"))
    res = json.load(open(os.path.join(d, "last_run.json")))
    hist = json.load(open(os.path.join(d, "history.json"))) if os.path.exists(os.path.join(d, "history.json")) else []
    build(d, res, hist)
    print(os.path.join(d, "index.html"))
