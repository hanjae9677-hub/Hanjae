"""Technical indicators as model features. Every value at bar t uses only data up
to and including bar t's close (causal), so a feature row can be acted on at that
close. Prices are normalised (returns, %, z-scores) so one model can be trained
across assets with very different price levels.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FEATURES = [
    "r1", "r3", "r6", "r12", "r24", "rv12", "rsi14", "stoch14", "macd_hist", "bb_pctb",
    "bb_width", "atr_pct", "adx14", "ema20_dist", "ema50_dist", "ema_spread", "vol_z",
    "obv_slope", "range_pct", "dist_high20", "dist_low20", "funding", "funding_24h",
    "funding_z", "mkt_r6", "rel_r24", "hour", "dow",
]
PRICE_ONLY = [f for f in FEATURES if not f.startswith("funding")]


def _ema(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(span=n, adjust=False).mean()


def _rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _adx(h, l, c, n=14):
    up, dn = h.diff(), -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pd.Series(pdm, index=c.index).ewm(alpha=1 / n, adjust=False).mean() / atr
    mdi = 100 * pd.Series(mdm, index=c.index).ewm(alpha=1 / n, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), atr


def candles_frame(candles: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(candles)
    df = df.rename(columns={"t": "open_ts", "T": "close_ts"})
    for k in "ohlcv":
        df[k] = df[k].astype(float)
    df["ts"] = df["close_ts"].astype("int64") + 1           # decision time = bar close
    return df[["ts", "o", "h", "l", "c", "v"]].reset_index(drop=True)


def features(df: pd.DataFrame, funding: list | None = None, market: pd.DataFrame | None = None) -> pd.DataFrame:
    """df: one asset's bars (ts, o, h, l, c, v). funding: [[ts_ms, rate], ...].
    market: a reference asset's bars (e.g. BTC) for market return features."""
    c, h, l, v = df["c"], df["h"], df["l"], df["v"]
    lr = np.log(c).diff()
    f = pd.DataFrame({"ts": df["ts"]})
    for n in (1, 3, 6, 12, 24):
        f[f"r{n}"] = np.log(c / c.shift(n))
    f["rv12"] = lr.rolling(12).std()
    f["rsi14"] = _rsi(c) / 100 - 0.5
    lo14, hi14 = l.rolling(14).min(), h.rolling(14).max()
    f["stoch14"] = (c - lo14) / (hi14 - lo14).replace(0, np.nan) - 0.5
    macd = _ema(c, 12) - _ema(c, 26)
    f["macd_hist"] = (macd - _ema(macd, 9)) / c
    ma, sd = c.rolling(20).mean(), c.rolling(20).std()
    f["bb_pctb"] = (c - (ma - 2 * sd)) / (4 * sd).replace(0, np.nan) - 0.5
    f["bb_width"] = 4 * sd / ma
    adx, atr = _adx(h, l, c)
    f["adx14"] = adx / 100
    f["atr_pct"] = atr / c
    e20, e50 = _ema(c, 20), _ema(c, 50)
    f["ema20_dist"], f["ema50_dist"], f["ema_spread"] = c / e20 - 1, c / e50 - 1, e20 / e50 - 1
    lv = np.log1p(v)
    f["vol_z"] = (lv - lv.rolling(50).mean()) / lv.rolling(50).std()
    obv = (np.sign(c.diff()).fillna(0) * v).cumsum()
    f["obv_slope"] = (obv - obv.shift(12)) / v.rolling(12).sum().replace(0, np.nan)
    f["range_pct"] = (h - l) / c
    f["dist_high20"] = c / h.rolling(20).max() - 1
    f["dist_low20"] = c / l.rolling(20).min() - 1
    if funding:
        fu = pd.DataFrame(funding, columns=["fts", "rate"]).sort_values("fts")
        m = pd.merge_asof(f[["ts"]], fu, left_on="ts", right_on="fts", direction="backward")
        rate = m["rate"]
        f["funding"] = rate.values
        f["funding_24h"] = rate.rolling(12, min_periods=1).mean().values       # 12 x 2h
        f["funding_z"] = ((rate - rate.rolling(84).mean()) / rate.rolling(84).std()).values  # 7 days
    else:
        f["funding"] = f["funding_24h"] = f["funding_z"] = np.nan
    if market is not None:
        mk = market[["ts", "c"]].rename(columns={"c": "mc"})
        m = pd.merge_asof(f[["ts"]], mk, on="ts", direction="backward")
        f["mkt_r6"] = np.log(m["mc"] / m["mc"].shift(6)).values
        f["rel_r24"] = f["r24"] - np.log(m["mc"] / m["mc"].shift(24)).values
    else:
        f["mkt_r6"] = f["rel_r24"] = np.nan
    dt = pd.to_datetime(f["ts"], unit="ms", utc=True)
    f["hour"], f["dow"] = dt.dt.hour / 23 - 0.5, dt.dt.dayofweek / 6 - 0.5
    return f.replace([np.inf, -np.inf], np.nan)


def bracket_labels(df: pd.DataFrame, stop: float, rr: float, horizon_bars: int) -> pd.DataFrame:
    """Outcome of entering at each bar's close, long and short, with a stop at
    -stop and a target at +rr*stop, walking later bars' open/high/low (gap at the
    open fills at the open; both in one bar counts as the stop). Returns per-bar
    long/short return (fraction of notional, before costs) and whether it was
    resolved by a barrier; unresolved at the horizon uses the horizon close."""
    o, h, l, c = (df[k].to_numpy() for k in "ohlc")
    n = len(df)
    out = np.full((n, 4), np.nan)      # ret_long, ret_short, bars_long, bars_short
    for i in range(n - 1):
        e = c[i]
        for side, col in ((1, 0), (-1, 1)):
            up = e * (1 + rr * stop) if side > 0 else e * (1 + stop)
            dn = e * (1 - stop) if side > 0 else e * (1 - rr * stop)
            res, k = None, i + 1
            while k < n and k <= i + horizon_bars:
                if side > 0:
                    if o[k] <= dn: res = o[k] / e - 1
                    elif o[k] >= up: res = o[k] / e - 1
                    elif l[k] <= dn: res = -stop
                    elif h[k] >= up: res = rr * stop
                else:
                    if o[k] >= up: res = 1 - o[k] / e
                    elif o[k] <= dn: res = 1 - o[k] / e
                    elif h[k] >= up: res = -stop
                    elif l[k] <= dn: res = rr * stop
                if res is not None:
                    break
                k += 1
            if res is None:
                if i + horizon_bars >= n:
                    continue                         # not resolved yet: no label
                k = i + horizon_bars
                res = side * (c[k] / e - 1)
            out[i, col] = res
            out[i, 2 + col] = k - i
    return pd.DataFrame(out, columns=["ret_long", "ret_short", "bars_long", "bars_short"])
