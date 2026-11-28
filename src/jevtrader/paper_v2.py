"""Very conservative forward paper run of strategy v2 (docs/STRATEGY_V2.md), on live
prices and live funding, one step per day. No orders are sent anywhere.

Configuration (fixed before any forward result):
  - 40% of equity stays in cash, never deployed.
  - B sleeve, 40% of equity: cross-venue funding spread (Hyperliquid vs dYdX) on the
    coins with a tradable dYdX book (BTC, ETH, SOL), up to 3, 2x per leg (margin =
    notional over both legs). Selection as in scripts/funding_spread.py.
  - C sleeve, 20% of equity: TSMOM (tsmom.raw_weights) at a 10% book-vol target
    (half the research setting), Hyperliquid only, at most 2% of equity per coin.
  - Split execution: every change of target is worked in 3 equal daily tranches.
  - Stops: portfolio drawdown 5% from peak or daily loss 2% -> flatten everything and
    halt until an operator resets (reset_halt with the exact phrase).
  - Costs per leg-trade: Hyperliquid 4.5 bps fee + 3 bps slippage, dYdX 5 + 10 bps.
Funding: each step books the realised hourly funding since the previous step:
payment = -qty * price * rate (a long pays a positive rate, a short receives it).
"""
from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

LEG_COST = {"hl": 0.00075, "dydx": 0.0015}
# Only coins whose dYdX book is tradable: on 2026-11-28 BTC/ETH/SOL had 1.5-4 bps spreads and
# $0.7-1.1M within 10 bps; every other overlapping coin had 22-282 bps spreads and ~no depth.
B_COINS = ["BTC", "ETH", "SOL"]
C_COINS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "AVAX", "LINK", "BNB", "LTC", "TRX", "UNI", "AAVE",
           "CRV", "NEAR", "SUI", "HYPE", "ENA", "TAO", "ONDO", "WLD", "ARB", "kPEPE", "ZEC", "XMR"]
HOUR, DAY = 3_600_000, 86_400_000
RESET_PHRASE = "I have reviewed the breach"


@dataclass(frozen=True)
class Config:
    equity0: float = 10_000.0
    cash_reserve: float = 0.40
    b_capital: float = 0.40
    b_leverage: float = 2.0
    b_top: int = 3
    c_capital: float = 0.20
    c_vol_target: float = 0.10
    c_max_coin: float = 0.02
    tranches: int = 3
    max_dd: float = 0.05
    max_daily_loss: float = 0.02
    min_trade: float = 5.0            # USD; smaller differences are not traded


CFG = Config()


def new_state(cfg: Config = CFG, now_ms: int | None = None) -> dict:
    return {"version": 1, "created": now_ms or int(time.time() * 1000), "cash": cfg.equity0,
            "positions": {},            # "venue:COIN" -> {"qty": float, "avg": float}
            "targets": {},              # "venue:COIN" -> target qty
            "tranches_left": {},        # "venue:COIN" -> remaining tranches for current target
            "b_sides": {},              # COIN -> +1 (short HL / long dYdX) or -1
            "last_step": None, "last_funding_ts": {}, "peak": cfg.equity0, "day_start": cfg.equity0,
            "halted": None, "history": [], "trades": [], "funding_total": 0.0, "fees_total": 0.0}


# ---------- ledger (pure) ----------

def trade(state: dict, key: str, dqty: float, px: float, ts: int, why: str) -> None:
    """Apply a fill of dqty at px (before cost) to the ledger."""
    if abs(dqty) < 1e-12:
        return
    venue = key.split(":")[0]
    cost = abs(dqty) * px * LEG_COST[venue]
    p = state["positions"].get(key, {"qty": 0.0, "avg": 0.0})
    q0, avg = p["qty"], p["avg"]
    q1 = q0 + dqty
    if q0 == 0 or (q0 > 0) == (dqty > 0):                    # open / add
        avg = (avg * abs(q0) + px * abs(dqty)) / abs(q1)
    else:                                                    # reduce / close / flip
        closed = min(abs(dqty), abs(q0))
        state["cash"] += closed * (px - avg) * (1 if q0 > 0 else -1)
        if abs(dqty) > abs(q0):                              # flipped: remainder opens at px
            avg = px
    state["cash"] -= cost
    state["fees_total"] += cost
    if abs(q1) < 1e-12:
        state["positions"].pop(key, None)
    else:
        state["positions"][key] = {"qty": q1, "avg": avg}
    state["trades"].append({"ts": ts, "key": key, "qty": round(dqty, 8), "px": px, "cost": round(cost, 4), "why": why})


def book_funding(state: dict, key: str, rates: list[tuple[int, float]], px: float) -> float:
    """Book hourly funding payments for the position at `key`; returns the total."""
    q = state["positions"].get(key, {}).get("qty", 0.0)
    total = -q * px * sum(r for _, r in rates) if q else 0.0
    state["cash"] += total
    state["funding_total"] += total
    return total


def equity(state: dict, prices: dict[str, float]) -> float:
    return state["cash"] + sum(p["qty"] * (prices[k] - p["avg"]) for k, p in state["positions"].items() if k in prices)


def work_tranches(state: dict, prices: dict[str, float], ts: int, cfg: Config = CFG) -> None:
    """Move each position one tranche toward its target."""
    for key, tgt in list(state["targets"].items()):
        if key not in prices:
            continue
        cur = state["positions"].get(key, {}).get("qty", 0.0)
        left = state["tranches_left"].get(key, cfg.tranches)
        diff = tgt - cur
        if abs(diff) * prices[key] < cfg.min_trade or left <= 0:
            state["tranches_left"][key] = 0
            if abs(tgt) < 1e-12 and abs(cur) * prices[key] < cfg.min_trade and cur:
                trade(state, key, -cur, prices[key], ts, "close dust")
            continue
        step = diff / left
        trade(state, key, step, prices[key], ts, f"tranche {cfg.tranches - left + 1}/{cfg.tranches}")
        state["tranches_left"][key] = left - 1
    for key in [k for k, v in state["targets"].items() if abs(v) < 1e-12 and k not in state["positions"]]:
        state["targets"].pop(key); state["tranches_left"].pop(key, None)


def set_target(state: dict, key: str, qty: float, cfg: Config = CFG) -> None:
    old = state["targets"].get(key)
    if old is None or abs(old - qty) > 1e-12:
        state["targets"][key] = qty
        state["tranches_left"][key] = cfg.tranches


def check_stops(state: dict, eq: float, prices: dict[str, float], ts: int, cfg: Config = CFG) -> str | None:
    state["peak"] = max(state["peak"], eq)
    why = None
    if 1 - eq / state["peak"] >= cfg.max_dd:
        why = f"drawdown {1 - eq / state['peak']:.2%} >= {cfg.max_dd:.0%}"
    elif 1 - eq / state["day_start"] >= cfg.max_daily_loss:
        why = f"daily loss {1 - eq / state['day_start']:.2%} >= {cfg.max_daily_loss:.0%}"
    if why:
        for key, p in list(state["positions"].items()):
            if key in prices:
                trade(state, key, -p["qty"], prices[key], ts, "stop: " + why)
        state["targets"], state["tranches_left"], state["b_sides"] = {}, {}, {}
        state["halted"] = {"ts": ts, "reason": why}
    return why


def reset_halt(state: dict, phrase: str) -> None:
    if phrase != RESET_PHRASE:
        raise PermissionError("reset requires the exact operator phrase")
    state["halted"] = None


# ---------- target construction (pure, given data) ----------

def b_targets(state: dict, m7: dict[str, float], prices: dict[str, float], eq: float, cfg: Config = CFG) -> None:
    """Cross-venue spread: keep a coin while its sign holds and it stays in the top 2N by
    |m7|; add the strongest that clear the hurdle up to N. m7 = mean(HL - dYdX) hourly."""
    hurdle = 2 * (LEG_COST["hl"] + LEG_COST["dydx"]) / 2
    ranked = sorted(m7, key=lambda c: -abs(m7[c]))
    keep = {c: s for c, s in state["b_sides"].items() if c in m7 and s * m7[c] > 0 and c in ranked[: 2 * cfg.b_top]}
    for c in ranked:
        if len(keep) >= cfg.b_top:
            break
        if c not in keep and abs(m7[c]) * 168 > hurdle:
            keep[c] = 1 if m7[c] > 0 else -1
    per_leg = eq * cfg.b_capital * cfg.b_leverage / 2 / cfg.b_top        # notional per coin per leg
    for c in set(state["b_sides"]) | set(keep):
        s = keep.get(c, 0)
        for venue, sign in (("hl", -s), ("dydx", s)):       # s=+1: short HL, long dYdX
            key = f"{venue}:{c}"
            px = prices.get(key)
            if px:
                set_target(state, key, sign * per_leg / px if s else 0.0, cfg)
    state["b_sides"] = keep


def c_targets(state: dict, weights: dict[str, float], book_vol: float | None, prices: dict[str, float],
              eq: float, cfg: Config = CFG) -> None:
    scale = 1.0 if not book_vol or not np.isfinite(book_vol) else min(1.0, cfg.c_vol_target / book_vol)
    current = {k.split(":")[1] for k in state["targets"] if k.startswith("hlc:")}
    for c in set(weights) | current:
        w = float(np.clip(weights.get(c, 0.0) * scale * cfg.c_capital, -cfg.c_max_coin, cfg.c_max_coin))
        key = f"hlc:{c}"
        px = prices.get(key)
        if px:
            set_target(state, key, w * eq / px, cfg)


LEG_COST["hlc"] = LEG_COST["hl"]          # C sleeve trades on Hyperliquid, booked separately from B's HL leg
