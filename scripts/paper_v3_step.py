"""One daily step of the v3 paper book (src/jevtrader/paper_v3.py). No orders are sent.
  python3 scripts/paper_v3_step.py paper3
Same cadence as paper_v2_step.py: book funding and the HLP return since the last run,
mark, stops, Monday (or first run) rebalance, one tranche per UTC day."""
import json, os, sys, time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from collect_bigdata import post  # noqa: E402
from jevtrader import paper_v2 as pv, paper_v3 as p3  # noqa: E402
from jevtrader.tsmom import book_returns, closes, raw_weights  # noqa: E402
from paper_v2_step import dydx_funding, hl_funding, m7_spread, prices_now, day_of  # noqa: E402

HLP = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"
DAY = pv.DAY


def hlp_now():
    v = post({"type": "vaultDetails", "vaultAddress": HLP})
    d = dict(v["portfolio"])["allTime"]
    return float(d["pnlHistory"][-1][1]), float(d["accountValueHistory"][-1][1]), float(v.get("apr") or 0)


def daily_closes(now):
    end = now // DAY * DAY
    daily = {}
    for c in sorted(set(pv.C_COINS) | set(p3.MAJORS)):
        cand = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1d", "startTime": end - 260 * DAY, "endTime": end}})
        daily[c] = [k for k in cand if int(k["T"]) < end]
        time.sleep(0.15)
    return closes(daily)


def book_vol(P, t, wfn, days=70):
    idx = P.loc[:t].index[-(days + 1):]
    R = P.pct_change(); w = {}; out = []
    for i, d in enumerate(idx):
        if i > 0:
            out.append(sum(w.get(c, 0.0) * (R.loc[d, c] if c in R and R.loc[d, c] == R.loc[d, c] else 0.0) for c in w))
        if d.dayofweek == 0 or i == 0:
            w = wfn(P, d)
    s = pd.Series(out)
    return float(s.iloc[-60:].std() * (365 ** 0.5)) if len(s) >= 20 else None


import pandas as pd  # noqa: E402


def main():
    d = sys.argv[1]; os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "state.json")
    now = int(time.time() * 1000)
    st = json.load(open(path)) if os.path.exists(path) else p3.new_state(now_ms=now)
    first = st["last_step"] is None
    px = prices_now()
    px.update({"hld:" + k.split(":")[1]: v for k, v in list(px.items()) if k.startswith("hl:")})
    log = {"events": [], "funding": {}}
    for key in list(st["positions"]):
        venue, coin = key.split(":")
        since = st["last_funding_ts"].get(key, st["last_step"] or now)
        rates = dydx_funding(coin, since) if venue == "dydx" else hl_funding(coin, since)
        if rates and key in px:
            log["funding"][key] = round(pv.book_funding(st, key, rates, px[key]), 4)
            st["last_funding_ts"][key] = rates[-1][0]
    pnl, av, apr = hlp_now()
    r_h = p3.hlp_accrue(st, pnl, av)
    if r_h:
        log["events"].append(f"HLP {r_h * 100:+.4f}% since last step")
    eq = p3.equity(st, px)
    today = day_of(now)
    if first or day_of(st["last_step"]) != today:
        st["day_start"] = eq
    if not st["halted"]:
        why = pv.check_stops(st, eq, px, now, p3.CFG3)
        if why:
            log["events"].append("STOP: " + why)
    if not st["halted"] and (first or (datetime.now(timezone.utc).weekday() == 0 and st.get("last_rebalance") != today)):
        m7 = m7_spread(now)
        p3.b_targets(st, m7, px, eq)
        P = daily_closes(now); t = P.index[-1]
        wc = {c: float(x) for c, x in raw_weights(P[[c for c in pv.C_COINS if c in P]], t).items() if abs(x) > 1e-9}
        vc = float(book_returns(P[[c for c in pv.C_COINS if c in P]], t).iloc[-60:].std() * 365 ** 0.5)
        p3.sleeve_targets(st, "hlc", wc, vc, p3.CFG3.c_vol_target, p3.CFG3.c_capital, px, eq)
        wd = p3.bab_weights(P, t)
        vd = book_vol(P, t, p3.bab_weights)
        p3.sleeve_targets(st, "hld", wd, vd, p3.CFG3.d_vol_target, p3.CFG3.d_capital, px, eq)
        p3.hlp_target(st, eq)
        st["last_rebalance"] = today
        st["last_signals"] = {"m7_bps_week": {c: round(v * 168 * 1e4, 2) for c, v in m7.items()}, "b_sides": st["b_sides"],
                              "asof": str(t.date()), "tsmom_book_vol": vc, "tsmom_weights": {c: round(x, 4) for c, x in wc.items()},
                              "bab_book_vol": vd, "bab_weights": {c: round(x, 4) for c, x in wd.items()}, "hlp_apr": apr}
        log["events"].append(f"rebalance: B {st['b_sides']} · C {len(wc)} coins · D {len(wd)} coins · HLP {st['hlp']['value']:.0f}")
    if not st["halted"] and st.get("last_tranche_day") != today:
        n0 = len(st["trades"])
        p3.with_maker_costs(pv.work_tranches, st, px, now, p3.CFG3)
        st["last_tranche_day"] = today
        log["events"].append(f"tranche: {len(st['trades']) - n0} fills")
    for key in st["positions"]:
        st["last_funding_ts"].setdefault(key, now)
    eq = p3.equity(st, px); st["peak"] = max(st["peak"], eq)
    gross = {s: round(sum(abs(p["qty"]) * px.get(k, 0) for k, p in st["positions"].items() if k.split(":")[0] in v), 2)
             for s, v in (("B", ("hl", "dydx")), ("C", ("hlc",)), ("D", ("hld",)))}
    st["history"].append({"ts": now, "equity": round(eq, 2), "cash": round(st["cash"], 2), "hlp": round(st["hlp"]["value"], 2),
                          "funding_total": round(st["funding_total"], 4), "fees_total": round(st["fees_total"], 4), **{f"gross_{k}": v for k, v in gross.items()}})
    st["last_step"] = now
    json.dump(st, open(path, "w"), indent=1)
    rep = {"as_of": datetime.fromtimestamp(now / 1000, timezone.utc).isoformat(timespec="minutes"), "equity": round(eq, 2),
           "start": p3.CFG3.equity0, "pnl": round(eq - p3.CFG3.equity0, 2), "funding_total": round(st["funding_total"], 2),
           "fees_total": round(st["fees_total"], 2), "hlp_value": round(st["hlp"]["value"], 2), "hlp_earned": round(st["hlp"]["earned"], 2),
           "hlp_apr": apr, "halted": st["halted"], "events": log["events"], "funding_this_step": log["funding"], **{f"gross_{k}": v for k, v in gross.items()},
           "positions": {k: {"qty": round(p["qty"], 6), "avg": p["avg"], "px": px.get(k), "upnl": round(p["qty"] * (px.get(k, p["avg"]) - p["avg"]), 2),
                             "notional": round(p["qty"] * px.get(k, p["avg"]), 2)} for k, p in st["positions"].items()},
           "targets_left": {k: st["tranches_left"].get(k) for k in st["targets"]}}
    json.dump(rep, open(os.path.join(d, "report.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "positions"}, indent=1))


if __name__ == "__main__":
    main()
