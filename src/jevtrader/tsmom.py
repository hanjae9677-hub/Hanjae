"""Time-series momentum (TSMOM) on daily bars, the one directional rule that held up
in research (scripts/trend_daily.py, trend_robust.py, portfolio_mix.py).

Rule (fixed in research, not tuned here):
  - Rebalance weekly (Monday). For each coin with 60+ days of history:
    raw weight = sign(28-day return) * 0.4 / annualised 30-day volatility.
  - Scale so gross exposure <= 1.
  - Portfolio volatility target: multiply by min(1, 20% / trailing 60-day realised
    vol of the strategy itself), using only past data.
  - Then the hard risk limits apply on top (risk.py / config.RISK): per-symbol cap and
    gross cap. With the default 30% gross cap the book runs at most ~30% of the
    exposure the research tested, so expect roughly that fraction of its returns
    and drawdowns. Raising the cap is an operator decision, not this module's.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import RISK, RiskLimits

LOOKBACK, VOL_WIN, MIN_HIST = 28, 30, 60
COIN_VOL_TARGET, BOOK_VOL_TARGET, BOOK_VOL_WIN = 0.4, 0.20, 60


def closes(daily: dict[str, list[dict]]) -> pd.DataFrame:
    """{coin: [candle dicts with 't' (open ms) and 'c']} -> close-price frame by UTC day."""
    cols = {c: pd.Series({pd.Timestamp(int(k["t"]), unit="ms"): float(k["c"]) for k in v}) for c, v in daily.items() if v}
    return pd.DataFrame(cols).sort_index()


def raw_weights(P: pd.DataFrame, t: pd.Timestamp) -> pd.Series:
    """Unscaled-by-book-vol TSMOM weights as of day t's close (gross <= 1)."""
    hist = P.loc[:t]
    if len(hist) <= MIN_HIST:
        return pd.Series(0.0, index=P.columns)
    ok = hist.iloc[-1].notna() & hist.shift(MIN_HIST).iloc[-1].notna()
    ret = hist.iloc[-1] / hist.shift(LOOKBACK).iloc[-1] - 1
    vol = np.log(hist).diff().iloc[-VOL_WIN:].std() * np.sqrt(365)
    w = (np.sign(ret) * (COIN_VOL_TARGET / vol)).where(ok, 0.0).replace([np.inf, -np.inf], 0.0).fillna(0.0)
    g = w.abs().sum()
    return w / g if g > 1 else w


def book_returns(P: pd.DataFrame, end: pd.Timestamp, days: int = BOOK_VOL_WIN + 10) -> pd.Series:
    """Daily returns of the weekly-rebalanced raw book over the last `days`, for the
    volatility target. Uses only data up to `end`."""
    hist = P.loc[:end]
    idx = hist.index[-(days + 1):]
    R = hist.pct_change()
    w = pd.Series(0.0, index=P.columns); out = []
    for i, t in enumerate(idx):
        if i > 0:
            out.append(float((w * R.loc[t].fillna(0.0)).sum()))
        if t.dayofweek == 0 or i == 0:
            w = raw_weights(hist, t)
    return pd.Series(out, index=idx[1:])


def target_weights(P: pd.DataFrame, t: pd.Timestamp | None = None, limits: RiskLimits = RISK) -> dict:
    """Target weights (fraction of equity, signed) as of day t, after the book vol
    target and the hard limits. Returns weights plus the scaling that was applied."""
    t = t or P.index[-1]
    w = raw_weights(P, t)
    br = book_returns(P, t)
    vol = br.iloc[-BOOK_VOL_WIN:].std() * np.sqrt(365) if len(br) >= 20 else np.nan
    scale = 1.0 if not np.isfinite(vol) or vol <= 0 else min(1.0, BOOK_VOL_TARGET / vol)
    w = w * scale
    w = w.clip(-limits.max_position_frac * 0.999, limits.max_position_frac * 0.999)
    g = w.abs().sum()
    cap = limits.max_gross_frac * 0.999
    gross_scale = min(1.0, cap / g) if g > 0 else 1.0
    w = w * gross_scale
    return {"as_of": str(t.date()), "weights": {c: round(float(x), 5) for c, x in w.items() if abs(x) > 1e-6},
            "book_vol": None if not np.isfinite(vol) else round(float(vol), 4), "vol_scale": round(scale, 4),
            "gross_cap_scale": round(gross_scale, 4), "gross": round(float(w.abs().sum()), 4),
            "net": round(float(w.sum()), 4)}
