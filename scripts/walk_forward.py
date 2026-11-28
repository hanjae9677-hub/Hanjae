"""Walk-forward search: tune on the first months, test once on held-out months.

  python3 scripts/walk_forward.py var-wf                                  # 6 months, 1h
  python3 scripts/walk_forward.py var-wf-1y --data var-1y --dydx var-1y-dydx --bar 2h   # 1 year

1. In-sample (IS, first 2/3): run the stand-in model with the no-edge calibrator
   (it logs a decision every bar but cannot trade), for both signal directions.
2. For each bracket (stop, reward:risk, max hold) label every IS decision by what
   a trade would have done, using bar highs/lows (target first = win, stop first
   or both in one bar = loss, time-out = a fractional win from its return) and fit
   the calibrator from those outcomes. Simulated exits are intrabar too.
   No win rate is assumed anywhere.
3. Simulate every config on IS with its fitted calibrator; pick the best config
   by IS net P&L: one global config, and separately one per asset class.
4. Out-of-sample (OOS, last 1/3): run the picked configs ONCE, fresh $10,000,
   with the IS-fitted calibrator. Nothing is tuned on OOS.
The model is the rule-based stand-in for Jev, not Jev itself.
"""
import bisect, dataclasses, itertools, json, os, sys
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from jevtrader.calibration import BinnedCalibrator  # noqa: E402
from jevtrader.config import GATES  # noqa: E402
from jevtrader.jev_client import RuleBasedStub  # noqa: E402
from jevtrader.runner import build_agent  # noqa: E402
from jevtrader.state_engine import BookUpdate, StateEngine, Trade  # noqa: E402
from candle_backtest import intrabar_exit  # noqa: E402

import argparse
_ap = argparse.ArgumentParser()
_ap.add_argument("out"); _ap.add_argument("--data", default="var-6m")
_ap.add_argument("--dydx", default="var-6m-dydx"); _ap.add_argument("--bar", default="1h", choices=["1h", "2h"])
_ap.add_argument("--with-time-exit", action="store_true")
ARGS = _ap.parse_args() if __name__ == "__main__" else _ap.parse_args(["_"])
CLASSES = {c: f"{ARGS.data}/{c}" for c in ("crypto", "gold_commodities", "korea", "us_equities")}
CLASSES["dydx_crypto"] = f"{ARGS.dydx}/dydx_crypto"
BAR = {"1h": 3_600_000, "2h": 7_200_000}[ARGS.bar]
if ARGS.with_time_exit:
    GRID["hold_h"] = [None, 4, 12, 24]
HOUR = 3_600_000
GRID = {"direction": ["momentum", "contrarian"], "conf": [0.80, 0.90],
        "bracket": [(0.02, 1.5), (0.03, 2.0), (0.015, 2.0), (0.05, 2.0)], "hold_h": [None],
        "opposite": [True, False]}    # exit on an opposite signal, or ignore it
# hold_h None = no time exit (the default since 2026-11-28); --with-time-exit adds 4/12/24h.


class Contrarian:
    """Same features, opposite call: tests the hypothesis that hourly moves revert."""
    def __init__(self): self.inner = RuleBasedStub()
    def decide(self, state, thesis, schema):
        d = self.inner.decide(state, thesis, schema)
        sw = {"long": "short", "short": "long", "neutral": "neutral"}
        return dataclasses.replace(d, direction=sw[d.direction],
                                   direction_p={sw[k]: v for k, v in d.direction_p.items()})


def load(cls):
    data = json.load(open(os.path.join(ROOT, CLASSES[cls], "candles.json")))
    ev = []
    for c, v in data.items():
        for k in v["candles"]:
            T = int(k["T"]) + 1
            o, h, l, cl, vol = (float(k[x]) for x in "ohlcv")
            ev.append((T - 3, 2, (c, o, h, l, v["spread"])))
            tc = float(k.get("tc", cl)); frac = (tc - l) / (h - l) if h > l else 0.5
            if vol > 0:
                if frac > 0: ev.append((T - 2, 0, Trade(c, T - 2, T - 2, cl, vol * frac, True)))
                if frac < 1: ev.append((T - 1, 0, Trade(c, T - 1, T - 1, cl, vol * (1 - frac), False)))
            hs = cl * v["spread"] / 2
            ev.append((T, 1, BookUpdate(c, T, T, tuple((cl - hs - i * hs, 1.0) for i in range(5)),
                                        tuple((cl + hs + i * hs, 1.0) for i in range(5)))))
    ev.sort(key=lambda e: (e[0], e[1]))
    return list(data), ev


def gates(cfg):
    stop, rr = cfg["bracket"]
    return dataclasses.replace(GATES, min_direction_conf=cfg["conf"], stop_frac=stop,
                               reward_to_risk=rr, max_hold_ms=cfg["hold_h"] * HOUR if cfg["hold_h"] else None,
                               exit_on_opposite=cfg.get("opposite", True))


def sim(cls, cfg, calib, t0, t1, log_dir):
    coins, ev = load(cls)
    os.makedirs(log_dir, exist_ok=True)
    for f in ("decisions.jsonl", "calibrator.json"):
        if os.path.exists(os.path.join(log_dir, f)): os.remove(os.path.join(log_dir, f))
    ag = build_agent(log_dir=log_dir, use_stub=True)
    ag.engine = StateEngine(vol_window_ms=2 * BAR + 1)
    ag.theses = {c: f"{c}: stand-in model" for c in coins}
    ag.calib, ag.gates = calib, gates(cfg)
    if cfg["direction"] == "contrarian":
        ag.model = Contrarian()
    day, peak, mdd = None, 10_000.0, 0.0
    for ts, kind, e in ev:
        if ts < t0 - 6 * BAR or ts >= t1:        # 6h warm-up of features, no ticks
            continue
        if kind == 0:
            ag.engine.on_trade(e); continue
        if kind == 2:
            if ts >= t0:
                intrabar_exit(ag, *e[:4], ts, e[4])
            continue
        ag.engine.on_book(e)
        if ts < t0:
            continue
        if day is not None and ts // 86_400_000 != day:
            ag.new_day()
        day = ts // 86_400_000
        ag.tick(e.symbol, ts)
        eq = ag.broker.equity(ag._marks()); peak = max(peak, eq); mdd = max(mdd, 1 - eq / peak)
    trips = sum(len(v) for v in ag.trips.values())
    fills = sum(1 for _ in open(os.path.join(log_dir, "decisions.jsonl")) if '"fill"' in _)
    return {"equity": round(ag.broker.equity(ag._marks()), 2), "max_dd": round(mdd, 4),
            "fills": fills, "killed": ag.risk.kill.tripped}


def label_and_fit(log_path, cfg, cls):
    """Fit a calibrator from what each logged decision would have done as a trade,
    walking the following bars' open/high/low like intrabar_exit does."""
    stop, rr = cfg["bracket"]
    hold = cfg["hold_h"] * HOUR if cfg["hold_h"] else GATES.label_horizon_ms
    data = json.load(open(os.path.join(ROOT, CLASSES[cls], "candles.json")))
    bars = {c: [(int(k["T"]) + 1, float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"]))
                for k in v["candles"]] for c, v in data.items()}
    ends = {c: [b[0] for b in v] for c, v in bars.items()}
    cal = BinnedCalibrator(prior_p=1 / (1 + rr))
    n = 0
    for line in open(log_path):
        r = json.loads(line)
        d = r.get("decision")
        if not d or d["direction"] == "neutral" or r.get("exit_check"):
            continue
        b, T = bars[r["sym"]], ends[r["sym"]]
        k = bisect.bisect_right(T, r["ts"])
        entry, lng = r["snap"]["mid"], d["direction"] == "long"
        up, dn = (entry * (1 + rr * stop), entry * (1 - stop)) if lng else (entry * (1 + stop), entry * (1 - rr * stop))
        w, last = None, None
        while k < len(b) and b[k][0] <= r["ts"] + hold:
            _, o, h, l, c = b[k]
            if lng:
                w = 0.0 if (o <= dn or l <= dn) else 1.0 if (o >= up or h >= up) else None
            else:
                w = 0.0 if (o >= up or h >= up) else 1.0 if (o <= dn or l <= dn) else None
            if w is not None:
                break
            last = c; k += 1
        if w is None:
            if k >= len(b) or last is None:
                continue                         # horizon not reached: unlabeled
            x = ((last / entry - 1) * (1 if lng else -1)) / stop
            w = min(1.0, max(0.0, (x + 1) / (rr + 1)))
        i = cal._bin(d["direction_p"][d["direction"]])
        cal.counts[i] += 1; cal.wins[i] += w; n += 1
    return cal, n


def cfg_key(c):
    return f'{c["direction"]}|conf{c["conf"]}|stop{c["bracket"][0]}|rr{c["bracket"][1]}|hold{c["hold_h"] or "none"}|opp{"exit" if c.get("opposite", True) else "ignore"}'


def job(args):
    cls, cfg, out, t0, t1, cal_json, tag = args
    cal = BinnedCalibrator.load(cal_json)
    r = sim(cls, cfg, cal, t0, t1, os.path.join(out, tag, cls, cfg_key(cfg).replace("|", "_")))
    return cls, cfg_key(cfg), tag, r


def main():
    out = ARGS.out
    os.makedirs(out, exist_ok=True)
    _, ev = load("crypto")
    start, end = ev[0][0], ev[-1][0]
    split = start + (end - start) * 2 // 3
    print("IS", start, "->", split, " OOS", split, "->", end, flush=True)
    # 1. decision logs per class and direction (no-edge calibrator: no trades)
    base_jobs = [(c, {"direction": d, "conf": 0.8, "bracket": (0.02, 1.5), "hold_h": None},
                  out, start, split, BinnedCalibrator().dump(), f"base_{d}") for c in CLASSES for d in GRID["direction"]]
    with Pool(4) as p:
        p.map(job, base_jobs)
    # 2. fit calibrators per (class, direction, bracket, hold)
    cfgs = [dict(zip(GRID, v)) for v in itertools.product(*GRID.values())]
    cals, nlab = {}, {}
    for c in CLASSES:
        for cfg in cfgs:
            k = (c, cfg["direction"], cfg["bracket"], cfg["hold_h"])
            if k in cals: continue
            base = os.path.join(out, f"base_{cfg['direction']}", c,
                                cfg_key({"direction": cfg["direction"], "conf": 0.8, "bracket": (0.02, 1.5), "hold_h": None}).replace("|", "_"),
                                "decisions.jsonl")
            cals[k], nlab[k] = label_and_fit(base, cfg, c)
    # 3. IS simulation of every config
    jobs = [(c, cfg, out, start, split, cals[(c, cfg["direction"], cfg["bracket"], cfg["hold_h"])].dump(), "is")
            for c in CLASSES for cfg in cfgs]
    with Pool(4) as p:
        is_res = p.map(job, jobs)
    IS = {}
    for c, k, _, r in is_res:
        IS.setdefault(k, {})[c] = r
    pooled = {k: sum(v[c]["equity"] - 10_000 for c in v) for k, v in IS.items()}
    best_global = max(pooled, key=pooled.get)
    best_per = {c: max(IS, key=lambda k: IS[k][c]["equity"]) for c in CLASSES}
    print("best global IS:", best_global, round(pooled[best_global], 2), flush=True)
    # 4. OOS once
    by_key = {cfg_key(c): c for c in cfgs}
    oos_jobs = []
    for c in CLASSES:
        for tag, k in (("oos_global", best_global), ("oos_perclass", best_per[c])):
            cfg = by_key[k]
            oos_jobs.append((c, cfg, out, split, end, cals[(c, cfg["direction"], cfg["bracket"], cfg["hold_h"])].dump(), tag))
        cfg = {"direction": "momentum", "conf": 0.8, "bracket": (0.02, 1.5), "hold_h": None}   # current settings
        oos_jobs.append((c, cfg, out, split, end, cals[(c, "momentum", (0.02, 1.5), None)].dump(), "oos_current"))
    with Pool(4) as p:
        oos = p.map(job, oos_jobs)
    OOS = {}
    for c, k, tag, r in oos:
        OOS.setdefault(tag, {})[c] = {"config": k, **r}
    # calibrated edge per class for the global config (what the IS outcomes taught it)
    g = by_key[best_global]
    cal_view = {c: {"labels": nlab[(c, g["direction"], g["bracket"], g["hold_h"])],
                    "win_prob_by_bin": [round(cals[(c, g["direction"], g["bracket"], g["hold_h"])].win_prob(e + 1e-6), 3)
                                        for e in BinnedCalibrator().edges[:-1]]} for c in CLASSES}
    res = {"split": [start, split, end], "grid": {k: [str(x) for x in v] for k, v in GRID.items()},
           "n_configs": len(cfgs), "is": IS, "is_pooled": pooled, "best_global": best_global,
           "best_per_class": best_per, "oos": OOS, "calibration_global": cal_view}
    json.dump(res, open(os.path.join(out, "walk_forward.json"), "w"), indent=1)
    top = sorted(pooled.items(), key=lambda kv: -kv[1])[:8]
    print("top IS configs:"); [print(f"  {k:55s} {v:9.2f}") for k, v in top]
    for tag in ("oos_current", "oos_global", "oos_perclass"):
        tot = sum(v["equity"] - 10_000 for v in OOS[tag].values())
        print(tag, round(tot, 2), {c: (v["equity"], v["fills"], v["config"] if tag == "oos_perclass" else "") for c, v in OOS[tag].items()})


if __name__ == "__main__":
    main()
