"""One step of the conservative v2 paper run (src/jevtrader/paper_v2.py).

  python3 scripts/paper_v2_step.py var-paper          # creates the book on first run

Each run: live prices (Hyperliquid allMids, dYdX oracle), book realised hourly funding
since the last run, mark the book, apply the stops, then (first run or Mondays) rebuild
targets, and (once per UTC day) work one tranche toward them. Safe to run more than
once a day: funding is booked by timestamp, tranches by date. No orders are sent.
Writes <dir>/state.json and <dir>/report.json.
"""
import json, os, sys, time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from collect_bigdata import post  # noqa: E402
from jevtrader import paper_v2 as pv  # noqa: E402
from jevtrader.tsmom import book_returns, closes, raw_weights  # noqa: E402
from jevtrader.venues.dydx import _get, iso_ms  # noqa: E402

HOUR, DAY = pv.HOUR, pv.DAY
day_of = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def hl_funding(coin, since):
    out, t = [], since + 1
    while True:
        page = post({"type": "fundingHistory", "coin": coin, "startTime": t})
        if not page:
            break
        out += [(int(f["time"]), float(f["fundingRate"])) for f in page]
        nxt = max(int(f["time"]) for f in page) + 1
        if len(page) < 500 or nxt <= t:
            break
        t = nxt
    return sorted(x for x in out if x[0] > since)


def dydx_funding(coin, since):
    out, before = [], None
    while True:
        q = f"/historicalFunding/{coin}-USD?limit=100" + (f"&effectiveBeforeOrAt={before}" if before else "")
        page = _get(q)["historicalFunding"]
        if not page:
            break
        rows = [(iso_ms(r["effectiveAt"]), float(r["rate"])) for r in page]
        out += rows
        oldest = min(t for t, _ in rows)
        if oldest <= since or len(page) < 100:
            break
        before = datetime.fromtimestamp((oldest - 1) / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return sorted(x for x in set(out) if x[0] > since)


def prices_now():
    mids = post({"type": "allMids"})
    mk = _get("/perpetualMarkets")["markets"]
    p = {}
    for c in set(pv.B_COINS) | set(pv.C_COINS):
        if c in mids:
            p[f"hl:{c}"] = p[f"hlc:{c}"] = float(mids[c])
        t = mk.get(f"{c}-USD")
        if t and t.get("status") == "ACTIVE":
            p[f"dydx:{c}"] = float(t["oraclePrice"])
    return p


def m7_spread(now):
    since = now - 7 * DAY
    m7 = {}
    for c in pv.B_COINS:
        try:
            h = dict((t // HOUR * HOUR, r) for t, r in hl_funding(c, since))
            d = dict((t // HOUR * HOUR, r) for t, r in dydx_funding(c, since))
        except Exception as e:
            print("funding fetch failed", c, e); continue
        common = sorted(set(h) & set(d))
        if len(common) >= 150:
            m7[c] = sum(h[t] - d[t] for t in common) / len(common)
        time.sleep(0.15)
    return m7


def tsmom_now(now):
    end = now // DAY * DAY
    daily = {}
    for c in pv.C_COINS:
        cand = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "1d", "startTime": end - 200 * DAY, "endTime": end}})
        daily[c] = [k for k in cand if int(k["T"]) < end]
        time.sleep(0.15)
    P = closes(daily)
    t = P.index[-1]
    w = raw_weights(P, t)
    br = book_returns(P, t)
    vol = float(br.iloc[-60:].std() * (365 ** 0.5)) if len(br) >= 20 else None
    return {c: float(x) for c, x in w.items() if abs(x) > 1e-9}, vol, str(t.date())


def main():
    d = sys.argv[1]; os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "state.json")
    now = int(time.time() * 1000)
    st = json.load(open(path)) if os.path.exists(path) else pv.new_state(now_ms=now)
    first = st["last_step"] is None
    px = prices_now()
    log = {"ts": now, "funding": {}, "events": []}
    # 1. funding since last booking, per held position
    for key in list(st["positions"]):
        venue, coin = key.split(":")
        since = st["last_funding_ts"].get(key, st["last_step"] or now)
        rates = dydx_funding(coin, since) if venue == "dydx" else hl_funding(coin, since)
        if rates and key in px:
            amt = pv.book_funding(st, key, rates, px[key])
            log["funding"][key] = round(amt, 4)
            st["last_funding_ts"][key] = rates[-1][0]
    eq = pv.equity(st, px)
    today = day_of(now)
    if first or day_of(st["last_step"]) != today:
        st["day_start"] = eq
    # 2. stops
    if not st["halted"]:
        why = pv.check_stops(st, eq, px, now)
        if why:
            log["events"].append("STOP: " + why)
    # 3. targets: first run or Monday, once per day
    if not st["halted"] and (first or (datetime.now(timezone.utc).weekday() == 0 and st.get("last_rebalance") != today)):
        m7 = m7_spread(now)
        pv.b_targets(st, m7, px, eq)
        w, vol, asof = tsmom_now(now)
        pv.c_targets(st, w, vol, px, eq)
        st["last_rebalance"] = today
        st["last_signals"] = {"m7_bps_week": {c: round(v * 168 * 1e4, 2) for c, v in m7.items()},
                              "b_sides": st["b_sides"], "tsmom_asof": asof, "tsmom_book_vol": vol,
                              "tsmom_weights": {c: round(x, 4) for c, x in w.items()}}
        log["events"].append(f"rebalance: B {st['b_sides']} · C {len(w)} coins (book vol {vol})")
    # 4. one tranche per UTC day
    if not st["halted"] and st.get("last_tranche_day") != today:
        n0 = len(st["trades"])
        pv.work_tranches(st, px, now)
        st["last_tranche_day"] = today
        log["events"].append(f"tranche: {len(st['trades']) - n0} fills")
    # new positions start their funding clock now
    for key in st["positions"]:
        st["last_funding_ts"].setdefault(key, now)
    eq = pv.equity(st, px)
    st["peak"] = max(st["peak"], eq)
    gross = {s: sum(abs(p["qty"]) * px.get(k, 0) for k, p in st["positions"].items() if k.split(":")[0] in v)
             for s, v in (("B", ("hl", "dydx")), ("C", ("hlc",)))}
    net_c = sum(p["qty"] * px.get(k, 0) for k, p in st["positions"].items() if k.startswith("hlc:"))
    st["history"].append({"ts": now, "equity": round(eq, 2), "cash": round(st["cash"], 2),
                          "funding_total": round(st["funding_total"], 4), "fees_total": round(st["fees_total"], 4),
                          "gross_B": round(gross["B"], 2), "gross_C": round(gross["C"], 2), "net_C": round(net_c, 2)})
    st["last_step"] = now
    json.dump(st, open(path, "w"), indent=1)
    rep = {"as_of": datetime.fromtimestamp(now / 1000, timezone.utc).isoformat(timespec="minutes"),
           "equity": round(eq, 2), "start": pv.CFG.equity0, "pnl": round(eq - pv.CFG.equity0, 2),
           "funding_total": round(st["funding_total"], 2), "fees_total": round(st["fees_total"], 2),
           "halted": st["halted"], "events": log["events"], "funding_this_step": log["funding"],
           "positions": {k: {"qty": round(p["qty"], 6), "avg": p["avg"], "px": px.get(k),
                             "upnl": round(p["qty"] * (px.get(k, p["avg"]) - p["avg"]), 2),
                             "notional": round(p["qty"] * px.get(k, p["avg"]), 2)} for k, p in st["positions"].items()},
           "targets_left": {k: st["tranches_left"].get(k) for k in st["targets"]},
           "gross_B": round(gross["B"], 2), "gross_C": round(gross["C"], 2), "net_C": round(net_c, 2)}
    json.dump(rep, open(os.path.join(d, "report.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("positions",)}, indent=1))


if __name__ == "__main__":
    main()
