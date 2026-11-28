"""Walk-forward result -> dashboard JSON files (wf_configs.json, wf_oos.json).
Usage: python3 scripts/export_walkforward.py var-wf-1y OUT_DIR"""
import json, os, sys
from datetime import datetime, timezone

SRC, OUT = sys.argv[1], sys.argv[2]
CODE = open(os.path.abspath(__file__)).read()
NAMES = {"crypto": "가상화폐", "gold_commodities": "금·원자재", "korea": "한국 주식",
         "us_equities": "미국 주식", "dydx_crypto": "dYdX 가상화폐"}
TESTS = {"oos_current": "현재 설정 + 학습된 보정값", "oos_global": "앞 기간 1위 설정 (전 분류 공통)",
         "oos_perclass": "앞 기간 분류별 1위 설정"}
DIR = {"momentum": "추세 추종", "contrarian": "역추세"}
iso = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")
r = json.load(open(os.path.join(SRC, "walk_forward.json")))


def parse(k):
    d, conf, stop, rr, hold = k.split("|")
    return {"direction": DIR[d], "conf": float(conf[4:]), "stop_pct": round(float(stop[4:]) * 100, 2),
            "rr": float(rr[2:]), "hold_h": int(hold[4:-1])}


configs = []
for rank, (k, v) in enumerate(sorted(r["is_pooled"].items(), key=lambda kv: -kv[1]), 1):
    row = {"config": k, "rank": rank, **parse(k), "is_pnl": round(v, 2)}
    for c, res in r["is"][k].items():
        row["is_" + c] = round(res["equity"] - 10_000, 2)
    configs.append(row)
oos = []
for tag, label in TESTS.items():
    tot = 0.0
    for c, res in r["oos"][tag].items():
        pnl = round(res["equity"] - 10_000, 2); tot += pnl
        oos.append({"key": f"{tag}|{c}", "test": label, "class": NAMES[c], "config": res["config"],
                    "pnl": pnl, "max_dd_pct": round(res["max_dd"] * 100, 2), "fills": res["fills"]})
    oos.append({"key": f"{tag}|total", "test": label, "class": "합계", "config": "", "pnl": round(tot, 2),
                "max_dd_pct": None, "fills": sum(x["fills"] for x in r["oos"][tag].values())})
s, sp, e = r["split"]
meta = [{"label": "export_walkforward.py", "value": CODE, "type": "code", "lang": "python"},
        {"label": "Input", "value": f"scripts/walk_forward.py · in-sample {iso(s)}→{iso(sp)}, out-of-sample {iso(sp)}→{iso(e)}"}]
os.makedirs(OUT, exist_ok=True)
for name, rows in (("wf_configs", configs), ("wf_oos", oos)):
    json.dump({"rows": rows, "meta": meta}, open(f"{OUT}/{name}.json", "w"), ensure_ascii=False)
    print(name, len(rows))
print(iso(s), iso(sp), iso(e))
