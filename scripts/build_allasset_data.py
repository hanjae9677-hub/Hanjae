"""Data files for the all-asset dashboard, from the research outputs in var-ml.

  python3 scripts/build_allasset_data.py var-ml var-report

Inputs (each made by the script named):
  multi_asset.json        scripts/multi_asset.py        FRED daily series, design 1990-2007, test 2008-2026
  cross_asset_day.json    scripts/cross_asset_day.py    Hyperliquid xyz perps, ~1 year of 2h bars
  cross_asset_robust.json scripts/cross_asset_robust.py cost, neighbour, leave-one-out checks
  xyz_depth.json          live order books, 2026-11-29
  portfolio_v3.json       scripts/portfolio_v3.py       crypto sources and v3.1 profiles, 2024-11 to 2026-11
  day_trading.json, im_deep.json                        crypto day trading, design vs test
Each output is {"rows": [...], "meta": [...]}; meta carries this script's own text.
"""
import json, os, sys

SRC, OUT = sys.argv[1], sys.argv[2]
CODE = open(os.path.abspath(__file__)).read()
J = lambda n: json.load(open(os.path.join(SRC, n)))
MA, XD, XR, DEP, PV, DT, IM = (J("multi_asset.json"), J("cross_asset_day.json"), J("cross_asset_robust.json"), J("xyz_depth.json"),
                               J("portfolio_v3.json"), J("day_trading.json"), J("im_deep.json"))


def write(name, rows, inputs):
    meta = [{"label": "build_allasset_data.py", "value": CODE, "type": "code", "lang": "python"},
            {"label": "Input", "value": inputs}]
    json.dump({"rows": rows, "meta": meta}, open(os.path.join(OUT, name + ".json"), "w"), ensure_ascii=False, indent=0)
    print(name, len(rows))


def t(asset, rule, key="test"):
    return MA["assets"][asset][rule][key]


def pf(name, key="test"):
    return MA["portfolios"][name][key]


# 1. verdict: every method, one row each
V = []
def v(cls, method, data, period, s, verdict, note):
    V.append({"id": f"v{len(V) + 1:02d}", "class": cls, "method": method, "data": data, "period": period,
              "ann_pct": s and s.get("ann_pct"), "sharpe": s and s.get("sharpe"), "max_dd_pct": s and s.get("max_dd_pct"),
              "verdict": verdict, "note": note})

prof = PV["profiles"]; src = PV["sources"]
v("코인", "v3.1 안정형 (HLP 40·스프레드 20·추세 15·BAB 5·현금 20)", "Hyperliquid·dYdX", "2024-11 ~ 2026-11", prof["안정형 v3.1 (현재 시스템)"], "통과", "모의 운영 중. 1년차 16.8%, 2년차 8.1%")
v("코인", "HLP 금고 예치", "Hyperliquid", "2024-11 ~ 2026-11", src["H"], "통과", "거래소 마켓메이킹 금고. 금고 손실 위험 있음")
v("코인", "추세추종 TSMOM (일봉, 변동성 20% 목표)", "Hyperliquid", "2024-11 ~ 2026-11", src["C"], "통과", "수익은 크지만 낙폭도 큼")
v("코인", "펀딩비 스프레드 (HL↔dYdX, BTC·ETH·SOL)", "Hyperliquid·dYdX", "2024-11 ~ 2026-11", src["B"], "통과", "지정가 주문 기준. 유동성 있는 3종목만")
v("코인", "펀딩비 캐리 (현물 매수 + 선물 매도)", "Hyperliquid", "2024-11 ~ 2026-11", src["A"], "약함", "현물 거래소 연결이 필요해 보류")
v("코인", "저베타 BAB (베타 중립)", "Hyperliquid", "2024-11 ~ 2026-11", src["D"], "약함", "1년차 +38%, 2년차 −16%")
v("코인", "데이트레이딩: 변동성 돌파 (k=0.5)", "Hyperliquid 일봉 24종목", "2021~23 → 2024~26", DT["vb (15bps)"]["book_test"], "실패", f"설계구간 연 {DT['vb (15bps)']['book_design']['ann_pct']}% → 검증구간 연 {DT['vb (15bps)']['book_test']['ann_pct']}%")
v("코인", "데이트레이딩: 장중 모멘텀 (12시 기준)", "dYdX → Hyperliquid", "2024~25 처음 보는 기간", IM["dydx_2024_25_unseen"]["split12_cost15_crypto"]["all"], "실패", f"HL 2025~26 연 {IM['hyperliquid_2025_26']['split12_cost15_crypto']['all']['ann_pct']}% 였지만 처음 보는 기간에서 무너짐")
N100 = "Nasdaq 100"
v("주식지수", "나스닥100 보유", "FRED 1986~", "2008 ~ 2026 검증구간", t(N100, "hold"), "통과", "배당 제외. 최대 낙폭이 큼")
v("주식지수", "나스닥100 + 200일선 (아래면 현금)", "FRED 1986~", "2008 ~ 2026 검증구간", t(N100, "ma200"), "통과", f"보유 대비 낙폭 {t(N100, 'hold')['max_dd_pct']}% → {t(N100, 'ma200')['max_dd_pct']}%")
v("주식지수", "나스닥100 추세추종 (12-1개월)", "FRED 1986~", "2008 ~ 2026 검증구간", t(N100, "tsmom_12_1"), "약함", "보유보다 수익 낮음")
v("주식지수", "할로윈 (11~4월만 보유)", "FRED 나스닥100", "2008 ~ 2026 검증구간", t(N100, "halloween"), "약함", "두 구간 모두 플러스지만 보유보다 낮음")
v("주식지수", "월말·월초 효과", "FRED 나스닥100", "2008 ~ 2026 검증구간", t(N100, "turn_of_month"), "약함", "시장에 있는 날이 적어 수익이 작음")
v("주식지수", "RSI(2) 단기 반등", "FRED 나스닥100", "2008 ~ 2026 검증구간", t(N100, "rsi2"), "약함", "나스닥100에서만 두 구간 통과")
v("주식지수", "닛케이225 보유", "FRED 1949~", "2008 ~ 2026 검증구간", t("Nikkei 225", "hold"), "약함", "낙폭 52%")
v("자산배분", "60/40 (나스닥100 60 · 미국 10년물 40)", "FRED", "2008 ~ 2026 검증구간", pf("60/40 (나스닥100 / 미국 10년물)"), "통과", "가장 단순하고 견고")
v("자산배분", "리스크 패리티 (나스닥100·10년물·원유)", "FRED", "2008 ~ 2026 검증구간", pf("리스크 패리티 (나스닥100·10년물·원유)"), "약함", f"설계구간 연 {pf('리스크 패리티 (나스닥100·10년물·원유)', 'design')['ann_pct']}%에서 절반으로")
v("자산배분", "분산 추세추종 (16개 자산 동일 위험)", "FRED", "2008 ~ 2026 검증구간", pf("분산 추세추종 (코인 제외, 자산 동일 위험)"), "약함", "낙폭 대비 수익 작음")
v("채권", "미국 2년물 추세추종", "FRED 1976~", "2008 ~ 2026 검증구간", t("미국 2년물", "tsmom_12_1"), "약함", "안정적이지만 수익률이 낮음")
v("채권", "미국 10년물 보유", "FRED 1962~", "2008 ~ 2026 검증구간", t("미국 10년물", "hold"), "약함", "금리 상승기 낙폭 26%")
v("환율", "FX 캐리 (금리 높은 통화 매수)", "FRED 7개 통화", "2008 ~ 2026 검증구간", pf("FX 캐리 (금리 높은 통화 롱)"), "실패", f"설계구간 연 {pf('FX 캐리 (금리 높은 통화 롱)', 'design')['ann_pct']}% → 검증구간 마이너스")
v("환율", "통화 추세추종 (8개 통화)", "FRED", "2008 ~ 2026 검증구간", None, "실패", "8개 중 엔화·위안만 통과. 나머지는 마이너스")
v("원자재", "원유·천연가스 보유와 추세추종", "FRED 현물가", "2008 ~ 2026 검증구간", t("WTI 원유", "hold"), "실패", "최대 낙폭 90% 이상")
X = XD["classes"]
# xyz day trading at 10 bps per round trip (taker 4.5 bps x 2 + ~1 bps spread); 6 bps assumed one maker side
c10 = lambda k: {"ann_pct": XR[k]["cost"]["10bps"]["ann"], "sharpe": XR[k]["cost"]["10bps"]["sh"], "max_dd_pct": XR[k]["cost"]["10bps"]["dd"]}
v("주식(종목)", "변동성 돌파 (24시간 무기한선물 15종목)", "Hyperliquid xyz", "2025-11 ~ 2026-11 (1년)", c10("stock_vb"), "검증 중",
  f"비용 10bps 기준. 강건성 검사 대부분 통과, 처음 보는 기간 없음 → 2026-11-30부터 실시간 검증")
v("원자재", "장중 모멘텀 (12시 기준, 8종목)", "Hyperliquid xyz", "2025-12 ~ 2026-11 (1년)", c10("commodity_im"), "검증 중",
  f"기준 시각을 바꾸면 무너짐. 비용 15bps면 연 {XR['commodity_im']['cost']['15bps']['ann']}%")
v("원자재", "변동성 돌파 (8종목)", "Hyperliquid xyz", "2025-12 ~ 2026-11", c10("commodity_vb"), "실패", "비용 10bps면 거의 0")
v("주식지수", "변동성 돌파 (지수 무기한선물 8종목)", "Hyperliquid xyz", "2025-10 ~ 2026-11", c10("index_vb"), "실패", "대만·한국 ETF만 플러스")
v("주식(종목)", "장중 모멘텀 (15종목)", "Hyperliquid xyz", "2025-11 ~ 2026-11", c10("stock_im"), "실패", "")
v("주식(종목)", "미국 정규장 시간만 보유", "Hyperliquid xyz", "2025-11 ~ 2026-11", X["stock"]["us_hours_6bps"]["all"], "실패", "낙관적 비용 6bps에서도 마이너스")
v("주식(종목)", "정규장 밖(야간)만 보유", "Hyperliquid xyz", "2025-11 ~ 2026-11", X["stock"]["off_hours_6bps"]["all"], "실패", "주식의 야간 효과가 무기한선물에서는 안 보임 (6bps)")
v("환율", "데이트레이딩 전 규칙 (유로·엔·파운드)", "Hyperliquid xyz", "2025-12 ~ 2026-11", X["fx"]["vb_6bps"]["all"], "실패", "변동이 작아 비용을 못 넘음 (6bps에서도)")
write("verdict", V, "multi_asset.json, cross_asset_day.json, portfolio_v3.json, day_trading.json, im_deep.json")

# 2. long-history heat map: test-window Sharpe, one row per asset
RULES = ["hold", "tsmom_12_1", "tsmom_3m", "tsmom_1m", "ma200", "rsi2", "turn_of_month", "halloween"]
H = []
for a, x in MA["assets"].items():
    row = {"asset": a, "class": x["class"], "start": x["start"][:4]}
    for r in RULES:
        s = x.get(r, {}).get("test") if isinstance(x.get(r), dict) else None
        row[r] = s["sharpe"] if s else None
        row[r + "_ann"] = s["ann_pct"] if s else None
    H.append(row)
write("heat", H, "multi_asset.json (FRED, test window 2008-2026)")

# 3. portfolio curves, monthly, rebased to 1 at the first month from 1990
C = []
for name, pts in MA["equity_curves"].items():
    pts = [p for p in pts if p[0] >= "1990-01-01"]
    if not pts: continue
    b = pts[0][1]
    short = name.split(" (")[0]
    for d, val in pts:
        C.append({"date": d[:7], "series": short, "value": round(val / b, 4)})
write("curves", C, "multi_asset.json equity_curves (month-end, rebased to 1.0 at 1990-01)")

# 4. xyz class table, annual return at 6 bps (and 15 bps for the rules that trade)
KO = {"stock": "주식 종목 (15)", "index": "주식지수 (8)", "commodity": "원자재 (8)", "fx": "환율 (3)"}
XC = []
for cls in ("stock", "index", "commodity", "fx"):
    y = X[cls]; g = lambda k: y[k]["all"]["ann_pct"] if y.get(k) and y[k]["all"] else None
    XC.append({"class": KO[cls], "hold": g("hold_6bps"), "vb": g("vb_6bps"), "vb15": g("vb_15bps"), "im12": g("im12_6bps"),
               "im12_15": g("im12_15bps"), "us_hours": g("us_hours_6bps"), "off_hours": g("off_hours_6bps")})
write("xyz_class", XC, "cross_asset_day.json (equal-weight class books, ~1 year)")

# 5. cost sensitivity
TK = {"stock_vb": "주식 종목 · 변동성 돌파", "commodity_im": "원자재 · 장중 모멘텀", "commodity_vb": "원자재 · 변동성 돌파",
      "index_vb": "주식지수 · 변동성 돌파", "stock_im": "주식 종목 · 장중 모멘텀"}
CC = []
for k, ko in TK.items():
    for c, s in XR[k]["cost"].items():
        CC.append({"test": ko, "cost_bps": int(c.replace("bps", "")), "ann_pct": s["ann"], "sharpe": s["sh"]})
write("cost_curve", CC, "cross_asset_robust.json (cost per round trip, bps)")

# 6. per-asset first vs second half Sharpe with live book cost
dep = {r[0]: (r[1], r[2]) for r in DEP}
XA = []
for k, ko in (("stock_vb", "주식 · 변동성 돌파"), ("commodity_im", "원자재 · 장중 모멘텀")):
    for a, s in XR[k]["per_asset"].items():
        if not (s["H1"] and s["H2"]): continue
        sp, dp = dep.get(a, (None, None))
        XA.append({"key": f"{k}:{a}", "asset": a, "rule": ko, "h1_sharpe": s["H1"]["sh"], "h2_sharpe": s["H2"]["sh"],
                   "ann_6bps": s["all"]["ann"], "ann_15bps": s["c15"]["ann"] if s["c15"] else None,
                   "spread_bps": sp, "depth_usd": dp if isinstance(dp, (int, float)) else None})
write("xyz_assets", XA, "cross_asset_robust.json per_asset, xyz_depth.json (order books 2026-11-29)")

# 7. robustness checklist
sv, ci = XR["stock_vb"], XR["commodity_im"]
loo = lambda r: min(x["ann"] for x in r["loo"].values() if x)
R = [
 ("주식 종목 · 변동성 돌파", "현실적 비용 10bps (시장가 왕복)", f"연 {sv['cost']['10bps']['ann']}%", "통과"),
 ("주식 종목 · 변동성 돌파", "비용 15bps (호가가 얇을 때)", f"연 {sv['cost']['15bps']['ann']}%", "통과"),
 ("주식 종목 · 변동성 돌파", "돌파 계수 k 0.3 / 0.7 (6bps)", f"연 {sv['neighbours']['k=0.3']['ann']}% / {sv['neighbours']['k=0.7']['ann']}%", "통과"),
 ("주식 종목 · 변동성 돌파", "한 종목씩 빼도 유지 (6bps)", f"최저 연 {loo(sv)}%", "통과"),
 ("주식 종목 · 변동성 돌파", "같은 비중으로 그냥 보유했을 때 (비용 0)", f"연 {sv['hold_same_exposure_ann']}% (시장 상승 덕이 아님)", "통과"),
 ("주식 종목 · 변동성 돌파", "앞 절반 / 뒤 절반 샤프 (6bps)", f"{X['stock']['vb_6bps']['H1']['sharpe']} / {X['stock']['vb_6bps']['H2']['sharpe']}", "통과"),
 ("주식 종목 · 변동성 돌파", "월별 플러스 (6bps)", sv["months_positive"] + "개월", "통과"),
 ("주식 종목 · 변동성 돌파", "처음 보는 기간", "데이터 없음 (상장 1년)", "미확인"),
 ("주식 종목 · 변동성 돌파", "같은 규칙의 코인 결과", "설계 연 26.6% → 검증 연 -1.6%", "경고"),
 ("원자재 · 장중 모멘텀", "현실적 비용 10bps", f"연 {ci['cost']['10bps']['ann']}%", "통과"),
 ("원자재 · 장중 모멘텀", "비용 15bps", f"연 {ci['cost']['15bps']['ann']}%", "실패"),
 ("원자재 · 장중 모멘텀", "기준 시각 8 / 10 / 14 / 16시 (6bps)", " / ".join(f"{ci['neighbours'][f'split={h}']['ann']}%" for h in (8, 10, 14, 16)), "실패"),
 ("원자재 · 장중 모멘텀", "한 종목씩 빼도 유지 (6bps)", f"최저 연 {loo(ci)}%", "통과"),
 ("원자재 · 장중 모멘텀", "앞 절반 / 뒤 절반 샤프 (6bps)", f"{X['commodity']['im12_6bps']['H1']['sharpe']} / {X['commodity']['im12_6bps']['H2']['sharpe']}", "통과"),
 ("원자재 · 장중 모멘텀", "종목별 플러스 (6bps)", f"{sum(1 for s in ci["per_asset"].values() if s["all"] and s["all"]["sh"] > 0)}/{len(ci["per_asset"])}종목", "통과"),
 ("원자재 · 장중 모멘텀", "처음 보는 기간", "데이터 없음", "미확인"),
]
write("robust", [{"id": f"r{i + 1:02d}", "test": a, "check": b, "value": c, "result": d} for i, (a, b, c, d) in enumerate(R)],
      "cross_asset_robust.json, cross_asset_day.json, day_trading.json")

# 8. crypto v3.1 sleeves
NM = {"H": "HLP 금고 예치", "B": "펀딩비 스프레드", "C": "추세추종 TSMOM", "D": "저베타 BAB", "A": "펀딩비 캐리 (보류)"}
ws, wb = prof["안정형 v3.1 (현재 시스템)"]["weights"], prof["균형형 v3.1 (현재 시스템)"]["weights"]
CR = []
for k in ("H", "B", "C", "D", "A"):
    s = src[k]
    CR.append({"sleeve": NM[k], "w_stable": round(ws.get(k, 0) * 100), "w_balanced": round(wb.get(k, 0) * 100),
               "ann_pct": s["ann_pct"], "sharpe": s["sharpe"], "max_dd_pct": s["max_dd_pct"], "y1_pct": s["y1_pct"], "y2_pct": s["y2_pct"]})
for nm, key in (("v3.1 안정형 합계", "안정형 v3.1 (현재 시스템)"), ("v3.1 균형형 합계", "균형형 v3.1 (현재 시스템)")):
    s = prof[key]
    CR.append({"sleeve": nm, "w_stable": round(sum(v for k, v in s["weights"].items() if k != "cash") * 100) if "안정" in nm else None,
               "w_balanced": round(sum(v for k, v in s["weights"].items() if k != "cash") * 100) if "균형" in nm else None,
               "ann_pct": s["ann_pct"], "sharpe": s["sharpe"], "max_dd_pct": s["max_dd_pct"], "y1_pct": s["y1_pct"], "y2_pct": s["y2_pct"]})
write("crypto", CR, "portfolio_v3.json (2024-11-28 to 2026-11-28)")

# 9-10. daily 1-2% target: leverage and take-profit tests (scripts/daily_target.py)
if os.path.exists(os.path.join(SRC, "daily_target.json")):
    DTG = J("daily_target.json")
    LR = []
    for strat, x in DTG["leverage"].items():
        for r in x["rows"]:
            LR.append({"key": f"{strat}|{r['L']}", "strategy": strat, "L": r["L"], "avg_day_pct": r["avg_day_pct"], "geo_day_pct": r["geo_day_pct"],
                       "cagr_pct": r["cagr_pct"], "max_dd_pct": r["max_dd_pct"], "worst_day_pct": r["worst_day_pct"],
                       "days_ge_1pct": r["days_ge_1pct"], "wiped": "청산" if r["wiped"] else ""})
    write("leverage", LR, "daily_target.json (scripts/daily_target.py: daily returns x L, costs scale with L)")
    lab = lambda v, s: "없음" if v is None else f"{s}{v * 100:.0f}%"
    TR = [{"key": k, "tp": lab(x["tp"], "+"), "sl": lab(x["sl"], "-"), "cagr_pct": x["cagr_pct"], "sharpe": x["sharpe"],
           "max_dd_pct": x["max_dd_pct"], "avg_day_pct": x["avg_day_pct"]} for k, x in DTG["targets"].items()]
    write("targets", TR, "daily_target.json (stock-perp volatility breakout with take-profit / stop inside the day, 2h bars, 10 bps)")

# 11-12. day trading judged day by day (scripts/daily_stats.py)
if os.path.exists(os.path.join(SRC, "daily_stats.json")):
    DS = J("daily_stats.json")
    write("daystats", DS["stats"], "daily_stats.json (scripts/daily_stats.py: per-day results of the day-trading rules)")
    write("dayseries", DS["daily"], "daily_stats.json daily returns: stock_vb and commodity_im at 10 bps, crypto_vb at 15 bps")
