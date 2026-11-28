"""Which chart "moments" are followed by real upside? Event study on 2h bars.

  python3 scripts/event_study.py var-big var-ml
  python3 scripts/event_study.py var-big var-ml --fresh "var-fresh-dydx-2024-11-28/dydx_crypto/candles.json,var-fresh-dydx-2024-11-28/more/*.json"
  python3 scripts/event_study.py var-min/15m var-ml --bar 15m --fresh "var-fresh-dydx-15m/2025-01-05/*.json;var-fresh-dydx-15m/2025-04-01/*.json;var-fresh-dydx-15m/2025-08-01/*.json"

Ten common long setups, defined before looking at results (see EVENTS). For every
event: forward 4h / 12h / 24h log return, the same minus the equal-weight market
average over the same window (excess), and the 2%/3% bracket outcome net of cost.
Events re-fire on an asset only after 12 bars (24h) without one. Significance is
clustered by UTC day (one crash makes every coin "oversold" at once; it counts as one
observation), t = mean of daily means / its standard error.

Pass rule, fixed in advance: in BOTH halves, mean raw return at the primary horizon
(24h on 2h bars, 4h on 15m/5m bars) net of 18 bps cost > 0 AND mean excess return
there > 0 with day-clustered t > 2.  --bar 15m|5m runs the same setups on minute bars.
--fresh repeats the measurement on dYdX 2024-11 -> 2025-11 (never used before).
"""
import argparse, glob, json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import bracket_labels, candles_frame, features  # noqa: E402

COST = 0.0018
# Per bar size: forward horizons (in bars), re-fire gap, bracket, and the primary
# horizon the pass rule uses. Minute bars: 1%/1.5% bracket, 24h horizon, 4h primary.
BARS = {"2h": {"H": {"4h": 2, "12h": 6, "24h": 12}, "gap": 12, "bracket": (0.02, 1.5, 84), "primary": "24h"},
        "15m": {"H": {"1h": 4, "4h": 16, "24h": 96}, "gap": 16, "bracket": (0.01, 1.5, 96), "primary": "4h"},
        "5m": {"H": {"1h": 12, "4h": 48, "24h": 288}, "gap": 48, "bracket": (0.01, 1.5, 288), "primary": "4h"}}
CFG = BARS["2h"]
H = CFG["H"]
STOP, RR, HORIZON = CFG["bracket"]


def frame(coin, candles, funding, mk):
    df = candles_frame(candles)
    f = features(df, funding, mk)
    lab = bracket_labels(df, STOP, RR, HORIZON)
    x = pd.concat([f, lab, df[["c", "h", "l", "v"]]], axis=1)
    x["coin"] = coin
    for k, n in H.items():
        x[f"fwd_{k}"] = np.log(df["c"].shift(-n) / df["c"])
    return x


def events(x):
    """Boolean columns, one per setup, computed per asset on causal features."""
    p = x.shift(1)
    prev_high20 = x["h"].shift(1).rolling(20).max()
    e = pd.DataFrame(index=x.index)
    e["rsi_oversold_cross"] = (p["rsi14"] < -0.2) & (x["rsi14"] >= -0.2)            # RSI back above 30
    e["bb_lower_reentry"] = (p["bb_pctb"] < -0.5) & (x["bb_pctb"] >= -0.5)           # back inside lower band
    e["breakout_volume"] = (x["c"] > prev_high20) & (x["vol_z"] > 2)                  # 20-bar high on volume
    e["golden_cross"] = (p["ema_spread"] <= 0) & (x["ema_spread"] > 0)               # EMA20 over EMA50
    e["macd_turn_up"] = (p["macd_hist"] <= 0) & (x["macd_hist"] > 0)
    e["capitulation"] = x["r24"] < -0.08                                              # -8% in 48h
    e["funding_squeeze"] = (x["funding_z"] < -2) & (x["funding"] < 0)                 # crowded shorts
    e["volume_spike_bull"] = (x["vol_z"] > 2.5) & (x["r1"] > 0) & ((x["c"] - x["l"]) / (x["h"] - x["l"]) > 0.8)
    e["stoch_cross_up"] = (p["stoch14"] < -0.4) & (x["stoch14"] >= -0.3)
    e["uptrend_pullback"] = (x["ema50_dist"] > 0) & (x["ema_spread"] > 0) & (x["rsi14"] < -0.1)
    return e.fillna(False)


def debounce(flag, gap=None):
    gap = gap or CFG["gap"]
    out, last = np.zeros(len(flag), bool), -10**9
    for i, v in enumerate(flag):
        if v and i - last >= gap:
            out[i], last = True, i
    return out


def load(paths, market):
    raw = {}
    for p in paths:
        d = json.load(open(p))
        if "candles" in d:                       # var-big format
            raw[d["coin"]] = (d["candles"], d.get("funding"))
        else:                                    # candle_backtest/dYdX cache {coin: {"candles"}}
            for c, v in d.items():
                raw[c] = (v["candles"], None)
    raw = {c: v for c, v in raw.items() if len(v[0]) >= min(1500, 0.6 * max(len(x[0]) for x in raw.values()))}
    mk = candles_frame(raw[market][0])
    frames = []
    for c, (cand, fund) in raw.items():
        x = frame(c, cand, fund, mk)
        ev = events(x)
        for col in ev:
            x["ev_" + col] = debounce(ev[col].to_numpy())
        frames.append(x)
    X = pd.concat(frames, ignore_index=True)
    for k in H:                                  # equal-weight market move over the same window
        X[f"mkt_{k}"] = X.groupby("ts")[f"fwd_{k}"].transform("mean")
        X[f"exc_{k}"] = X[f"fwd_{k}"] - X[f"mkt_{k}"]
    X["day"] = X["ts"] // 86_400_000
    return X


def measure(X, ev):
    s = X[X["ev_" + ev]].dropna(subset=["fwd_24h"])
    if len(s) < 20:
        return {"n": int(len(s))}
    r = {"n": int(len(s)), "days": int(s["day"].nunique())}
    for k in H:
        d = s.groupby("day")[f"exc_{k}"].mean()
        r[f"raw_{k}_bps"] = round(s[f"fwd_{k}"].mean() * 1e4, 1)
        r[f"exc_{k}_bps"] = round(s[f"exc_{k}"].mean() * 1e4, 1)
        r[f"exc_{k}_t"] = round(d.mean() / (d.std() / np.sqrt(len(d))), 2) if len(d) > 2 and d.std() > 0 else None
    P = CFG["primary"]
    r["raw_24h_net_bps"] = round((s["fwd_24h"].mean() - COST) * 1e4, 1)
    r["primary"] = P
    r["raw_primary_net_bps"] = round((s[f"fwd_{P}"].mean() - COST) * 1e4, 1)
    b = s["ret_long"].dropna()
    r["bracket_net_bps"] = round((b.mean() - COST) * 1e4, 1) if len(b) else None
    r["bracket_hit"] = round((b > 0).mean() * 100, 1) if len(b) else None
    return r


def passes(r):
    P = CFG["primary"]
    return bool(r.get("n", 0) >= 20 and r["raw_primary_net_bps"] > 0 and r[f"exc_{P}_bps"] > 0
                and (r[f"exc_{P}_t"] or 0) > 2)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("out")
    ap.add_argument("--fresh", default=None); ap.add_argument("--bar", default="2h", choices=list(BARS))
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    global CFG, H, STOP, RR, HORIZON
    CFG = BARS[a.bar]; H = CFG["H"]; STOP, RR, HORIZON = CFG["bracket"]
    X = load(sorted(glob.glob(os.path.join(a.data, "*.json"))), "BTC")
    mid = X["ts"].median()
    evs = [c[3:] for c in X.columns if c.startswith("ev_")]
    res = {}
    for ev in evs:
        h1, h2 = measure(X[X["ts"] < mid], ev), measure(X[X["ts"] >= mid], ev)
        res[ev] = {"H1": h1, "H2": h2, "pass": passes(h1) and passes(h2)}
        print(f"{ev:20s} pass={res[ev]['pass']!s:5s} H1 {json.dumps(h1)}\n{'':20s}            H2 {json.dumps(h2)}", flush=True)
    base = {"H1": {k: round(X[X['ts'] < mid][f'fwd_{k}'].mean() * 1e4, 1) for k in H},
            "H2": {k: round(X[X['ts'] >= mid][f'fwd_{k}'].mean() * 1e4, 1) for k in H}}
    print("unconditional raw mean bps", base)
    out = {"events": res, "unconditional_raw_bps": base}
    if a.fresh:
        # groups separated by ";" (loaded separately, e.g. non-adjacent windows), files by ","
        groups = [[p for pat in g.split(",") for p in sorted(glob.glob(pat))] for g in a.fresh.split(";")]
        F = pd.concat([load(g, "BTC-USD") for g in groups if g], ignore_index=True)
        out["fresh"] = {ev: measure(F, ev) for ev in evs}
        out["fresh_assets"] = int(F["coin"].nunique())
        for ev in evs:
            print("FRESH", f"{ev:20s}", json.dumps(out["fresh"][ev]), flush=True)
    json.dump(out, open(os.path.join(a.out, f"event_study_{a.bar}.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
