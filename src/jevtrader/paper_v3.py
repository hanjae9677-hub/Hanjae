"""Forward paper run of strategy v3.1, "stable, current system" profile
(scripts/portfolio_v3.py): everything here runs on Hyperliquid + dYdX, no outside venue.

  40% H  Hyperliquid HLP vault deposit (return = vault pnl / account value between steps)
  20% B  cross-venue funding spread on BTC/ETH/SOL (the only coins with a tradable dYdX
         book), up to 3, 2x per leg, limit (maker) execution costs
  15% C  TSMOM at a 20% book-vol target, scaled to the sleeve
   5% D  BAB (beta-neutral long low-beta / short high-beta majors), 20% vol target, scaled
  20%    cash
v3.1 moved weight from B to HLP and cash after the dYdX liquidity check showed B earns only
~2-6%/yr on liquid coins. Split execution (3 daily tranches), 5% drawdown / 2% daily-loss
stop and halt, as v2. Ledger keys: "hl:"/"dydx:" B legs, "hlc:" C, "hld:" D. Backtest of
this profile over 2024-11 -> 2026-11: +12.4%/yr, max drawdown 3.3% (not a promise).
Maker fills are assumed at the oracle/mid price plus the maker cost; in real trading some
will not fill and the leg would have to be crossed (taker) or left out.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import paper_v2 as pv

pv.LEG_COST.update({"hld": pv.LEG_COST["hl"]})
MAKER_COST = {"hl": 0.00035, "dydx": 0.0004}
MAJORS = ["BTC", "ETH", "SOL", "ADA", "DOGE", "LINK", "AVAX", "BNB", "XRP", "LTC", "TRX", "UNI", "AAVE", "CRV", "NEAR"]


@dataclass(frozen=True)
class Config3:
    equity0: float = 10_000.0
    b_capital: float = 0.20
    b_leverage: float = 2.0
    b_top: int = 3
    h_capital: float = 0.40
    c_capital: float = 0.15
    c_vol_target: float = 0.20
    d_capital: float = 0.05
    d_vol_target: float = 0.20
    coin_cap: float = 0.03
    tranches: int = 3
    max_dd: float = 0.05
    max_daily_loss: float = 0.02
    min_trade: float = 5.0


CFG3 = Config3()


def new_state(cfg: Config3 = CFG3, now_ms: int | None = None) -> dict:
    st = pv.new_state(now_ms=now_ms)
    st.update({"version": 3, "cash": cfg.equity0, "peak": cfg.equity0, "day_start": cfg.equity0,
               "hlp": {"value": 0.0, "last_pnl": None, "last_av": None, "earned": 0.0}})
    return st


def equity(st: dict, prices: dict[str, float]) -> float:
    return pv.equity(st, prices) + st["hlp"]["value"]


def hlp_accrue(st: dict, pnl_now: float, av_now: float) -> float:
    """Apply the vault's return since the last step to the paper HLP balance."""
    h = st["hlp"]
    r = 0.0
    if h["last_pnl"] is not None and h["last_av"]:
        r = (pnl_now - h["last_pnl"]) / h["last_av"]
        gain = h["value"] * r
        h["value"] += gain; h["earned"] += gain
    h["last_pnl"], h["last_av"] = pnl_now, av_now
    return r


def hlp_target(st: dict, eq: float, cfg: Config3 = CFG3) -> None:
    """Move paper cash into (or out of) the vault toward its sleeve weight. No fees."""
    want = eq * cfg.h_capital
    move = want - st["hlp"]["value"]
    if abs(move) >= cfg.min_trade:
        st["hlp"]["value"] += move; st["cash"] -= move
        st["trades"].append({"ts": None, "key": "hlp:USDC", "qty": round(move, 2), "px": 1.0, "cost": 0.0, "why": "HLP deposit" if move > 0 else "HLP withdraw"})


def bab_weights(P: pd.DataFrame, t: pd.Timestamp) -> dict[str, float]:
    """Beta-neutral BAB on majors as of day t (gross <= 1, before vol targeting)."""
    cols = [c for c in MAJORS if c in P.columns]
    hist = P.loc[:t, cols]
    lv = np.log(hist).diff().iloc[-91:]
    if len(lv) < 60 or "BTC" not in lv:
        return {}
    btc = lv["BTC"]
    beta = lv.apply(lambda s: s.cov(btc) / btc.var())
    ok = hist.iloc[-1].notna() & hist.shift(120).iloc[-1].notna()
    b = beta.where(ok).dropna()
    if len(b) < 8:
        return {}
    r = b.rank(pct=True); lo, hi = r[r <= 0.2].index, r[r > 0.8].index
    bl, bh = b[lo].mean(), b[hi].mean()
    if bl <= 0.1 or bh <= 0.1:
        return {}
    w = {c: (1 / bl) / len(lo) for c in lo}; w.update({c: -(1 / bh) / len(hi) for c in hi})
    g = sum(abs(x) for x in w.values())
    return {c: x / g for c, x in w.items()} if g > 1 else w


def sleeve_targets(st: dict, prefix: str, weights: dict[str, float], book_vol: float | None, vol_target: float,
                   capital: float, prices: dict[str, float], eq: float, cfg: Config3 = CFG3) -> None:
    scale = 1.0 if not book_vol or not np.isfinite(book_vol) else min(1.0, vol_target / book_vol)
    current = {k.split(":")[1] for k in st["targets"] if k.startswith(prefix + ":")}
    for c in set(weights) | current:
        w = float(np.clip(weights.get(c, 0.0) * scale * capital, -cfg.coin_cap, cfg.coin_cap))
        key = f"{prefix}:{c}"
        if prices.get(key):
            pv.set_target(st, key, w * eq / prices[key], cfg)


def b_targets(st: dict, m7: dict[str, float], prices: dict[str, float], eq: float, cfg: Config3 = CFG3) -> None:
    hurdle = 2 * (MAKER_COST["hl"] + MAKER_COST["dydx"]) / 2
    ranked = sorted(m7, key=lambda c: -abs(m7[c]))
    keep = {c: s for c, s in st["b_sides"].items() if c in m7 and s * m7[c] > 0 and c in ranked[: 2 * cfg.b_top]}
    for c in ranked:
        if len(keep) >= cfg.b_top:
            break
        if c not in keep and abs(m7[c]) * 168 > hurdle:
            keep[c] = 1 if m7[c] > 0 else -1
    per_leg = eq * cfg.b_capital * cfg.b_leverage / 2 / cfg.b_top
    for c in set(st["b_sides"]) | set(keep):
        s = keep.get(c, 0)
        for venue, sign in (("hl", -s), ("dydx", s)):
            key = f"{venue}:{c}"
            if prices.get(key):
                pv.set_target(st, key, sign * per_leg / prices[key] if s else 0.0, cfg)
    st["b_sides"] = keep


def with_maker_costs(fn, *a, **k):
    """Run a ledger operation with B legs charged maker costs instead of taker."""
    saved = {v: pv.LEG_COST[v] for v in MAKER_COST}
    pv.LEG_COST.update(MAKER_COST)
    try:
        return fn(*a, **k)
    finally:
        pv.LEG_COST.update(saved)
