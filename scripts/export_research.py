"""Research results (var-ml/*.json, *.csv) -> dashboard JSON files.
  python3 scripts/export_research.py var-ml OUT_DIR
Writes summary.json, events.json, ml.json, ic.json, xs.json, each {rows, meta}."""
import csv, json, os, sys

SRC, OUT = sys.argv[1], sys.argv[2]
CODE = open(os.path.abspath(__file__)).read()
SETUP = {"rsi_oversold_cross": "RSI 과매도 반등", "bb_lower_reentry": "볼린저 하단 복귀",
         "breakout_volume": "거래량 동반 20봉 돌파", "golden_cross": "골든크로스(EMA20>50)",
         "macd_turn_up": "MACD 히스토그램 양전환", "capitulation": "급락 후(투매)",
         "funding_squeeze": "펀딩비 과매도(숏 과밀)", "volume_spike_bull": "거래량 급증 양봉",
         "stoch_cross_up": "스토캐스틱 상향 돌파", "uptrend_pullback": "상승추세 중 눌림"}
STRAT = {"gbm": "그래디언트 부스팅 (지표 28개)", "logit": "로지스틱 회귀", "gbm_shuffled": "예측 무작위 섞기",
         "always_long": "무조건 롱"}
meta = [{"label": "export_research.py", "value": CODE, "type": "code", "lang": "python"},
        {"label": "Input", "value": "scripts/event_study.py, ml_walkforward.py, indicator_ic.py, xs_reversal.py"}]
events, n_tests, n_pass, fresh_pos = [], 0, 0, []
for bar in ("2h", "15m", "5m"):
    p = os.path.join(SRC, f"event_study_{bar}.json")
    if not os.path.exists(p):
        continue
    r = json.load(open(p))
    for ev, v in r["events"].items():
        n_tests += 1; n_pass += int(v["pass"])
        periods = [("H1", "앞 절반", v["H1"]), ("H2", "뒤 절반", v["H2"])]
        if "fresh" in r:
            periods.append(("FR", "처음 보는 기간", r["fresh"][ev]))
        for code, label, m in periods:
            prim = m.get("primary") or ("24h" if bar == "2h" else "4h")
            row = {"key": f"{bar}|{ev}|{code}", "bar": bar, "setup": ev, "setup_kr": SETUP[ev], "period": label,
                   "horizon": prim, "n": m.get("n", 0), "raw_net_bps": m.get("raw_primary_net_bps"),
                   "exc_bps": m.get(f"exc_{prim}_bps"), "t": m.get(f"exc_{prim}_t"),
                   "bracket_net_bps": m.get("bracket_net_bps"), "pass": bool(v["pass"]) if code != "FR" else None}
            events.append(row)
            if code == "FR" and (row["raw_net_bps"] or -1) > 0 and (row["t"] or 0) > 2:
                fresh_pos.append(f"{bar} {SETUP[ev]}")
ml = []
mr = json.load(open(os.path.join(SRC, "result.json")))
for test, label in (("walk_forward", "월별 검증 (1년, 49종목)"), ("fresh", "처음 보는 기간 (dYdX 2024~25)")):
    for k, v in mr.get(test, {}).items():
        if k in STRAT:
            ml.append({"key": f"{test}|{k}", "test": label, "strategy": STRAT[k], "trades": v.get("trades", 0),
                       "mean_net_bps": v.get("mean_net_bps"), "hit": v.get("hit"), "t": v.get("t_stat")})
ic = []
with open(os.path.join(SRC, "indicator_ic.csv")) as f:
    for r in csv.DictReader(f):
        ic.append({"feature": r["feature"], "ic_h1": float(r["fwd24_H1"]), "ic_h2": float(r["fwd24_H2"]),
                   "same_sign": r["same_sign_fwd24"] == "True"})
XS = {"r24": "24시간 수익률", "rsi14": "RSI(14)", "ema20_dist": "EMA20 이격도", "bb_pctb": "볼린저 %B", "rel_r24": "BTC 대비 24시간 상대강도"}
xs = []
for sig, v in json.load(open(os.path.join(SRC, "xs_reversal.json"))).items():
    for h, lab in (("H1", "앞 절반"), ("H2", "뒤 절반")):
        m = v[h]
        xs.append({"key": f"{sig}|{h}", "signal": XS.get(sig, sig), "period": lab, "ic": m["ic_mean"], "ic_t": m["ic_t"],
                   "gross_bps_day": m["gross_bps_per_day"], "net_bps_day": m["net_bps_per_day"]})
gbm = next((r for r in ml if r["key"] == "walk_forward|gbm"), {})
summary = [{"key": "tests", "label": "검증한 신호×봉 조합", "value": n_tests},
           {"key": "passed", "label": "통과", "value": n_pass},
           {"key": "fresh_positive", "label": "처음 보는 기간에서 유의한 수익", "value": len(fresh_pos)},
           {"key": "ml_net", "label": "지표 모델 거래당 순수익(bps)", "value": gbm.get("mean_net_bps")},
           {"key": "assets", "label": "종목 수", "value": len(mr.get("assets", []))},
           {"key": "rows", "label": "2시간봉 데이터 행", "value": mr.get("rows")}]
os.makedirs(OUT, exist_ok=True)
for name, rows in (("summary", summary), ("events", events), ("ml", ml), ("ic", ic), ("xs", xs)):
    json.dump({"rows": rows, "meta": meta}, open(os.path.join(OUT, f"{name}.json"), "w"), ensure_ascii=False)
    print(name, len(rows))
print("passed", n_pass, "of", n_tests, "fresh positive:", fresh_pos)
