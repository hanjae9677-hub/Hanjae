"""Do technical indicators predict trade outcomes after costs? Walk-forward test.

  python3 scripts/ml_walkforward.py var-big var-ml          # Hyperliquid, 1 year, 2h
  python3 scripts/ml_walkforward.py var-big var-ml --fresh var-fresh-dydx-2024-11-28/dydx_crypto/candles.json

Design (all fixed before looking at results):
  - Features: src/jevtrader/indicators.py (28 causal indicators incl. funding).
  - Label: enter at a bar's close, stop 2%, target 3% (1.5R, the system's bracket),
    resolved on later bars' open/high/low, 7-day horizon. Net return = return - cost
    (16 bps fees+slippage round trip + 2 bps spread).
  - Models: gradient boosting regressor of net return (long and short separately),
    and logistic regression as a simple baseline.
  - Walk-forward: monthly folds after a 4-month warm-up. A model for month m is
    trained only on rows whose label had fully resolved before month m starts.
  - Rule: take the side with the higher predicted net return if it is > +20 bps
    (GBM) or if the predicted win probability is > 0.55 (logistic). One position
    per asset at a time; the next entry waits for the trade to resolve.
  - Baselines: the same rule on shuffled predictions, and always-long.
  - --fresh: train on the whole Hyperliquid year (price features only, no funding)
    and trade dYdX BTC/ETH/SOL 2024-11 -> 2025-11, a period nobody looked at.
"""
import argparse, glob, json, os, sys
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from jevtrader.indicators import FEATURES, PRICE_ONLY, bracket_labels, candles_frame, features  # noqa: E402

STOP, RR, HORIZON = 0.02, 1.5, 84          # 84 x 2h = 7 days
COST = 0.0018
BAR = 7_200_000
MONTH = 30 * 86_400_000
GBM_MIN, LOGIT_MIN = 0.0020, 0.55


def build(files, market_coin="BTC"):
    raw = {}
    for p in files:
        d = json.load(open(p))
        if len(d["candles"]) < 1500:
            continue
        raw[d["coin"]] = d
    mk = candles_frame(raw[market_coin]["candles"])
    rows = []
    for coin, d in raw.items():
        df = candles_frame(d["candles"])
        f = features(df, d.get("funding"), mk)
        lab = bracket_labels(df, STOP, RR, HORIZON)
        x = pd.concat([f, lab], axis=1)
        x["coin"] = coin
        rows.append(x)
    return pd.concat(rows, ignore_index=True)


def gbm():
    return HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200,
                                         l2_regularization=1.0, min_samples_leaf=200, random_state=0)


def logit():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(C=0.1, max_iter=500))


def fit_predict(train, test, feats):
    out = {}
    tl, ts_ = train.dropna(subset=["ret_long"]), train.dropna(subset=["ret_short"])
    for side, tr in (("long", tl), ("short", ts_)):
        y = tr[f"ret_{side}"] - COST
        g = gbm().fit(tr[feats], y)
        out[f"gbm_{side}"] = g.predict(test[feats])
        l = logit().fit(tr[feats], (y > 0).astype(int))
        out[f"logit_{side}"] = l.predict_proba(test[feats])[:, 1]
    return pd.DataFrame(out, index=test.index)


def trade(df, score_long, score_short, threshold):
    """One position per asset; enter the better side if its score clears the bar."""
    trades = []
    for coin, g in df.groupby("coin", sort=False):
        g = g.sort_values("ts")
        sl, ss = score_long.loc[g.index].to_numpy(), score_short.loc[g.index].to_numpy()
        busy_until = -1
        for j, (idx, r) in enumerate(g.iterrows()):
            if r["ts"] < busy_until:
                continue
            side = "long" if sl[j] >= ss[j] else "short"
            s = max(sl[j], ss[j])
            ret = r[f"ret_{side}"]
            if s > threshold and not np.isnan(ret):
                trades.append({"coin": coin, "ts": int(r["ts"]), "side": side, "net": ret - COST})
                busy_until = r["ts"] + int(r[f"bars_{side}"]) * BAR
    return pd.DataFrame(trades)


def stats(t):
    if t is None or len(t) == 0:
        return {"trades": 0}
    m, s = t["net"].mean(), t["net"].std()
    return {"trades": int(len(t)), "mean_net_bps": round(m * 1e4, 1), "hit": round((t["net"] > 0).mean() * 100, 1),
            "t_stat": round(m / (s / np.sqrt(len(t))), 2) if s > 0 else None,
            "pnl_usd_at_1000_per_trade": round(t["net"].sum() * 1000, 0),
            "long_share": round((t["side"] == "long").mean() * 100, 1)}


def walk_forward(data, feats):
    start = data["ts"].min() + 4 * MONTH
    end = data["ts"].max()
    preds = []
    m0 = start
    while m0 < end:
        m1 = m0 + MONTH
        resolved = data["ts"] + data[["bars_long", "bars_short"]].max(axis=1).fillna(HORIZON) * BAR
        train = data[resolved < m0]
        test = data[(data["ts"] >= m0) & (data["ts"] < m1)]
        if len(test) and len(train) > 5000:
            preds.append(fit_predict(train, test, feats))
            print(f"fold {pd.to_datetime(m0, unit='ms').date()} train {len(train)} test {len(test)}", flush=True)
        m0 = m1
    P = pd.concat(preds)
    T = data.loc[P.index]
    rng = np.random.default_rng(0)
    res = {
        "gbm": stats(trade(T, P["gbm_long"], P["gbm_short"], GBM_MIN)),
        "logit": stats(trade(T, P["logit_long"], P["logit_short"], LOGIT_MIN)),
        "gbm_shuffled": stats(trade(T, pd.Series(rng.permutation(P["gbm_long"].values), P.index),
                                    pd.Series(rng.permutation(P["gbm_short"].values), P.index), GBM_MIN)),
        "always_long": stats(trade(T, pd.Series(1.0, P.index), pd.Series(0.0, P.index), 0.5)),
    }
    # how well the predicted net return ranks the realised one (out of sample)
    for side in ("long", "short"):
        ok = T[f"ret_{side}"].notna()
        res[f"rank_corr_{side}"] = round(float(pd.Series(P.loc[ok, f"gbm_{side}"]).rank().corr(
            (T.loc[ok, f"ret_{side}"]).rank())), 4)
    return res, P, T


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data"); ap.add_argument("out")
    ap.add_argument("--fresh", default=None)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    data = build(sorted(glob.glob(os.path.join(a.data, "*.json"))))
    print("rows", len(data), "assets", data["coin"].nunique(), flush=True)
    out = {"assets": sorted(data["coin"].unique().tolist()), "rows": int(len(data)),
           "label": {"stop": STOP, "rr": RR, "horizon_bars": HORIZON, "cost": COST}}
    res, P, T = walk_forward(data, FEATURES)
    out["walk_forward"] = res
    print(json.dumps(res, indent=1), flush=True)
    by_coin = trade(T, P["gbm_long"], P["gbm_short"], GBM_MIN)
    if len(by_coin):
        out["gbm_by_coin"] = by_coin.groupby("coin")["net"].agg(["count", "mean"]).round(5).reset_index().to_dict("records")
        by_coin.to_csv(os.path.join(a.out, "gbm_trades.csv"), index=False)
    if a.fresh:
        fr = json.load(open(a.fresh))
        mk = candles_frame(fr["BTC-USD"]["candles"])
        rows = []
        for coin, v in fr.items():
            df = candles_frame(v["candles"])
            x = pd.concat([features(df, None, mk), bracket_labels(df, STOP, RR, HORIZON)], axis=1)
            x["coin"] = coin; rows.append(x)
        F = pd.concat(rows, ignore_index=True)
        p = fit_predict(data, F, PRICE_ONLY)
        rng = np.random.default_rng(1)
        out["fresh"] = {
            "gbm": stats(trade(F, p["gbm_long"], p["gbm_short"], GBM_MIN)),
            "logit": stats(trade(F, p["logit_long"], p["logit_short"], LOGIT_MIN)),
            "gbm_shuffled": stats(trade(F, pd.Series(rng.permutation(p["gbm_long"].values), F.index),
                                        pd.Series(rng.permutation(p["gbm_short"].values), F.index), GBM_MIN)),
            "always_long": stats(trade(F, pd.Series(1.0, F.index), pd.Series(0.0, F.index), 0.5)),
        }
        print("FRESH", json.dumps(out["fresh"], indent=1), flush=True)
    json.dump(out, open(os.path.join(a.out, "result.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
