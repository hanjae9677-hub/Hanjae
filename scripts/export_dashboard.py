"""Turn candle_backtest --suite output dirs into dashboard JSON files.
Usage: python3 scripts/export_dashboard.py var-month OUT_DIR
       python3 scripts/export_dashboard.py OUT_DIR var-6m="A 그대로" var-6m-b="B 운영자 재개"
Writes summary.json, symbols.json, trades.json, equity.json, each {rows, meta}.
With variants, every row also has `variant` and a unique `key`."""
import json, os, sys
from datetime import datetime, timezone

if any("=" in a for a in sys.argv[2:]):
    OUT = sys.argv[1]
    RUNS = [tuple(a.split("=", 1)) for a in sys.argv[2:]]
else:
    OUT, RUNS = sys.argv[2], [(sys.argv[1], None)]
CODE = open(os.path.abspath(__file__)).read()
CLASSES = {"crypto": "가상화폐", "gold_commodities": "금·원자재", "korea": "한국 주식", "us_equities": "미국 주식",
           "dydx_crypto": "dYdX 가상화폐"}
NAMES = {"BTC": "비트코인", "ETH": "이더리움", "HYPE": "하이퍼리퀴드", "xyz:GOLD": "금", "xyz:SILVER": "은",
         "xyz:CL": "WTI 원유", "xyz:KR200": "코스피200", "xyz:SMSN": "삼성전자", "xyz:SKHX": "SK하이닉스",
         "xyz:SP500": "S&P 500", "xyz:XYZ100": "나스닥100", "xyz:NVDA": "엔비디아",
         "BTC-USD": "비트코인 (dYdX)", "ETH-USD": "이더리움 (dYdX)", "SOL-USD": "솔라나 (dYdX)"}
iso = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
CASH = 10_000.0


def why(reason, action):
    if reason.startswith("exit stop"): return "손절"
    if reason.startswith("exit target"): return "익절"
    if reason.startswith("exit time"): return "4시간 만기"
    if reason.startswith("trim"): return "한도 초과 축소"
    if reason.startswith("kill"): return "킬스위치"
    if action == "TRADE": return "반대 신호 전환"
    return "기타 청산"


summary, symbols, trades, equity = [], [], [], []
for SRC, VARIANT in RUNS:
  for cls, label in CLASSES.items():
      d = os.path.join(SRC, cls)
      if not os.path.exists(f"{d}/result.json"):
          continue
      res = json.load(open(f"{d}/result.json"))
      recs = [json.loads(l) for l in open(f"{d}/decisions.jsonl")]
      last_px = {}
      for r in recs:
          last_px[r["sym"]] = r["snap"]["mid"]
      per = {c: [] for c in res["coins"]}
      state = {c: {"pos": 0.0, "avg": 0.0, "t0": None, "pnl": 0.0, "fees": 0.0, "qmax": 0.0} for c in res["coins"]}

      def close(c, ts, px, reason):
          s = state[c]
          per[c].append({"variant": VARIANT, "class": label, "symbol": c, "name": NAMES.get(c, c),
                         "side": "롱" if s["side"] > 0 else "숏", "entry_time": iso(s["t0"]),
                         "exit_time": iso(ts) if ts else "보유 중", "entry_price": round(s["entry0"], 4),
                         "exit_price": round(px, 4), "notional": round(s["qmax"] * s["entry0"], 2),
                         "pnl": round(s["pnl"] - s["fees"], 2), "exit_reason": reason,
                         "hours": round(((ts or res["end"]) - s["t0"]) / 3.6e6, 1)})
          state[c] = {"pos": 0.0, "avg": 0.0, "t0": None, "pnl": 0.0, "fees": 0.0, "qmax": 0.0}

      for r in recs:
          if "fill" not in r:
              continue
          f, c = r["fill"], r["sym"]
          q = f["qty"] if f["side"] == "buy" else -f["qty"]
          s = state[c]
          if s["pos"] == 0:
              s.update(t0=f["ts_ms"], side=1 if q > 0 else -1, entry0=f["price"])
          if s["pos"] == 0 or (s["pos"] > 0) == (q > 0):          # open or add
              s["avg"] = (s["avg"] * abs(s["pos"]) + f["price"] * abs(q)) / (abs(s["pos"]) + abs(q))
              s["pos"] += q; s["fees"] += f["fee"]; s["qmax"] = max(s["qmax"], abs(s["pos"]))
              continue
          closed = min(abs(q), abs(s["pos"]))
          frac_fee = f["fee"] * closed / abs(q)
          s["pnl"] += closed * (f["price"] - s["avg"]) * (1 if s["pos"] > 0 else -1)
          s["fees"] += frac_fee
          s["pos"] += q if abs(q) <= abs(s["pos"]) else -s["pos"]
          if abs(s["pos"]) < 1e-12:
              close(c, f["ts_ms"], f["price"], why(r["reason"], r["action"]))
              rest = abs(q) - closed
              if rest > 1e-12:                                     # flip: open the other side
                  state[c].update(t0=f["ts_ms"], side=1 if q > 0 else -1, entry0=f["price"], avg=f["price"],
                                  pos=rest * (1 if q > 0 else -1), fees=f["fee"] - frac_fee, qmax=rest)
      for c, s in state.items():
          if abs(s["pos"]) > 1e-12:                                # mark open position
              s["pnl"] += abs(s["pos"]) * (last_px[c] - s["avg"]) * (1 if s["pos"] > 0 else -1)
              close(c, None, last_px[c], "보유 중(평가)")

      n_all = w_all = 0
      for c in res["coins"]:
          t = per[c]; n = len(t); w = sum(1 for x in t if x["pnl"] > 0)
          n_all += n; w_all += w
          cnt = lambda k: sum(1 for x in t if x["exit_reason"] == k)
          symbols.append({"variant": VARIANT, "class": label, "symbol": c, "name": NAMES.get(c, c), "trips": n, "wins": w,
                          "win_rate": round(w / n * 100, 1) if n else None,
                          "pnl": round(sum(x["pnl"] for x in t), 2),
                          "long": sum(1 for x in t if x["side"] == "롱"), "short": sum(1 for x in t if x["side"] == "숏"),
                          "stop": cnt("손절"), "target": cnt("익절"), "time": cnt("4시간 만기"),
                          "other": n - cnt("손절") - cnt("익절") - cnt("4시간 만기"),
                          "buy_hold_pct": round(res["buy_hold"][c] * 100, 2)})
          trades.extend(t)
      summary.append({"variant": VARIANT, "class": label, "start": iso(res["start"]), "end": iso(res["end"]),
                      "equity_end": res["equity"], "return_pct": round((res["equity"] / CASH - 1) * 100, 2),
                      "max_dd_pct": round(res["max_dd"] * 100, 2), "trips": n_all,
                      "win_rate": round(w_all / n_all * 100, 1) if n_all else None, "fees": res["fees"],
                      "brier": round(res["brier"], 3),
                      "buy_hold_avg_pct": round(sum(res["buy_hold"].values()) / len(res["buy_hold"]) * 100, 2),
                      "kill_switch": "발동" if res["killed"] else "없음",
                      "venue": "dYdX" if res.get("venue") == "dydx" else "Hyperliquid"})
      curve = json.load(open(f"{d}/equity.json"))
      last_h = None
      for ts, v in curve:
          bucket = 3_600_000 * (4 if res["end"] - res["start"] > 60 * 86_400_000 else 1)
          h = ts // bucket
          if h != last_h:
              equity.append({"variant": VARIANT, "class": label, "time": iso(h * bucket), "equity": v}); last_h = h

if RUNS[0][1] is not None:
    for rows, k in ((summary, "class"), (symbols, "symbol")):
        for r in rows:
            r["key"] = r["variant"] + "|" + r[k]
trades.sort(key=lambda x: (x.get("variant") or "", x["entry_time"]))
for i, t in enumerate(trades, 1):
    t["id"] = i
meta = [{"label": "export_dashboard.py", "value": CODE, "type": "code", "lang": "python"},
        {"label": "Input", "value": "scripts/candle_backtest.py --suite (Hyperliquid 15m candles, stub model)"}]
os.makedirs(OUT, exist_ok=True)
for name, rows in (("summary", summary), ("symbols", symbols), ("trades", trades), ("equity", equity)):
    json.dump({"rows": rows, "meta": meta}, open(f"{OUT}/{name}.json", "w"), ensure_ascii=False)
    print(name, len(rows))
for s in summary:
    tot = sum(x["pnl"] for x in symbols if x["class"] == s["class"] and x["variant"] == s["variant"])
    print(s["variant"] or "", s["class"], s["equity_end"], round(tot + CASH, 2))
