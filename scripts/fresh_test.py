"""Test a config chosen by walk_forward on a period nobody looked at.

  python3 scripts/fresh_test.py var-wf-1y-v2 2024-11-28 2025-11-28 [config]

dYdX BTC/ETH/SOL 2h candles (built from 1h) for the given window, which lies
entirely before every period used to choose the rules. The calibrator is the
one fitted on the walk-forward's in-sample period; nothing is refit here.
"""
import json, os, sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts")); sys.path.insert(0, os.path.join(ROOT, "src"))
wfdir, d0, d1 = sys.argv[1], sys.argv[2], sys.argv[3]
picked = sys.argv[4] if len(sys.argv) > 4 else None
sys.argv = [sys.argv[0], wfdir, "--data", "var-1y", "--dydx", "var-1y-dydx", "--bar", "2h"]
import walk_forward as wf  # noqa: E402
from candle_backtest import fetch_dydx  # noqa: E402

ms = lambda d: int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
t0, t1 = ms(d0), ms(d1)
res = json.load(open(os.path.join(wfdir, "walk_forward.json")))
chosen = picked or res["best_global"]
fresh = os.path.join(ROOT, f"var-fresh-dydx-{d0}")
os.makedirs(os.path.join(fresh, "dydx_crypto"), exist_ok=True)
cache = os.path.join(fresh, "dydx_crypto", "candles.json")
if not os.path.exists(cache):
    json.dump(fetch_dydx(["BTC-USD", "ETH-USD", "SOL-USD"], "2h", t0 - 86_400_000, t1), open(cache, "w"))

out = {}
for name, key in (("chosen", chosen), ("current", "momentum|conf0.8|stop0.02|rr1.5|holdnone|oppexit")):
    d, conf, stop, rr, hold, opp = key.split("|")
    cfg = {"direction": d, "conf": float(conf[4:]), "bracket": (float(stop[4:]), float(rr[2:])),
           "hold_h": None, "opposite": opp == "oppexit"}
    base = os.path.join(wfdir, f"base_{d}", "dydx_crypto",
                        wf.cfg_key({"direction": d, "conf": 0.8, "bracket": (0.02, 1.5), "hold_h": None}).replace("|", "_"),
                        "decisions.jsonl")
    cal, n = wf.label_and_fit(base, cfg, "dydx_crypto")          # fitted on the 1-year in-sample
    wf.CLASSES["dydx_crypto"] = os.path.relpath(os.path.join(fresh, "dydx_crypto"), ROOT)
    r = wf.sim("dydx_crypto", cfg, cal, t0, t1, os.path.join(fresh, "runs", name))
    wf.CLASSES["dydx_crypto"] = "var-1y-dydx/dydx_crypto"
    data = json.load(open(cache))
    bh = {c: round(float(v["candles"][-1]["c"]) / float(v["candles"][0]["c"]) - 1, 4) for c, v in data.items()}
    out[name] = {"config": key, "labels": n, **r, "buy_hold": bh}
    print(name, key, r, bh, flush=True)
json.dump({"window": [d0, d1], **out}, open(os.path.join(fresh, "result.json"), "w"), indent=1)
