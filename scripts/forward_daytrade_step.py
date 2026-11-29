"""Forward (live, unseen) test of the two cross-asset day-trading candidates. No orders are sent.

  python3 scripts/forward_daytrade_step.py fwd
  python3 scripts/forward_daytrade_step.py /tmp/check 2026-11-01   # check the scorer on past days

Rules are frozen as of 2026-11-29, before any of the days they are scored on:
  stock_vb   15 xyz stock perps, volatility breakout k=0.5 on UTC days: long at
             open + 0.5 x previous day's range if the day's high reaches it, sold at the day's close.
             Equal weight across stocks; a stock that does not trigger holds cash that day.
  commodity_im  8 xyz commodity perps, sign of 00:00-12:00 UTC return, held 12:00-24:00 UTC.
Each completed UTC day after START is scored once from Hyperliquid 1h candles (the day's
open/high/low/close are the same whatever the bar size), at 6 and 10 bps per round trip.
Results are appended to fwd/ledger.json; days already scored are never rewritten.
"stock_vb_weekdays" (Mon-Fri only) is tracked as a variant because it was noticed after
looking at the backtest; the rule above is the reference.
"""
import calendar, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from collect_bigdata import post  # noqa: E402

START = "2026-11-30"
DAY = 86400000
STOCKS = ["NVDA", "TSLA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "AMD", "NFLX", "TSM", "COIN", "PLTR", "SMSN", "SKHX", "HYUNDAI"]
COMMOD = ["GOLD", "SILVER", "CL", "BRENTOIL", "COPPER", "NATGAS", "PLATINUM", "PALLADIUM"]
COSTS = {"6bps": 0.0006, "10bps": 0.0010}


def day_str(ms):
    return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))


def hourly(coin, start, end):
    c = post({"type": "candleSnapshot", "req": {"coin": "xyz:" + coin, "interval": "1h", "startTime": start, "endTime": end}})
    return sorted((int(k["t"]), float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"])) for k in c)


def ohlc(bars, d0):
    b = [x for x in bars if d0 <= x[0] < d0 + DAY]
    if len(b) < 22:
        return None
    return {"o": b[0][1], "h": max(x[2] for x in b), "l": min(x[3] for x in b), "c": b[-1][4],
            "c12": next((x[4] for x in b if x[0] == d0 + 11 * 3600000), None)}


def main():
    d = sys.argv[1]; os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "ledger.json")
    L = json.load(open(path)) if os.path.exists(path) else {"start": START, "frozen": "2026-11-29", "days": {}}
    now = int(time.time() * 1000)
    last_full = now // DAY * DAY - DAY                     # most recent completed UTC day
    start = sys.argv[2] if len(sys.argv) > 2 else START          # override only for checking the scorer
    s0 = calendar.timegm(time.strptime(start, "%Y-%m-%d")) * 1000
    todo = [t for t in range(s0, last_full + 1, DAY) if day_str(t) not in L["days"]]
    if not todo:
        print("nothing to score"); json.dump(L, open(path, "w"), indent=1); return
    bars = {}
    for c in STOCKS + COMMOD:
        bars[c] = hourly(c, todo[0] - 2 * DAY, last_full + DAY)
        time.sleep(0.12)
    for t in todo:
        row = {"stock_vb": {}, "commodity_im": {}, "detail": {}}
        vb_r = {k: [] for k in COSTS}
        for c in STOCKS:
            today, prev = ohlc(bars[c], t), ohlc(bars[c], t - DAY)
            if not today or not prev:
                continue
            up = today["o"] + 0.5 * (prev["h"] - prev["l"])
            hit = today["h"] >= up
            for k, cost in COSTS.items():
                vb_r[k].append(today["c"] / up - 1 - cost if hit else 0.0)
            if hit:
                row["detail"][c] = round((today["c"] / up - 1) * 1e4, 1)
        im_r = {k: [] for k in COSTS}
        for c in COMMOD:
            today = ohlc(bars[c], t)
            if not today or not today["c12"]:
                continue
            first = today["c12"] / today["o"] - 1
            if first == 0:
                continue
            for k, cost in COSTS.items():
                im_r[k].append((1 if first > 0 else -1) * (today["c"] / today["c12"] - 1) - cost)
        for k in COSTS:
            row["stock_vb"][k] = round(sum(vb_r[k]) / len(vb_r[k]), 6) if vb_r[k] else None
            row["commodity_im"][k] = round(sum(im_r[k]) / len(im_r[k]), 6) if im_r[k] else None
        row["weekday"] = time.gmtime(t / 1000).tm_wday < 5
        row["n"] = {"stocks": len(vb_r["6bps"]), "commodities": len(im_r["6bps"])}
        L["days"][day_str(t)] = row
    # running totals
    summ = {}
    for name, key, wd in (("stock_vb", "stock_vb", False), ("stock_vb_weekdays", "stock_vb", True), ("commodity_im", "commodity_im", False)):
        for k in COSTS:
            rs = [v[key][k] for v in L["days"].values() if v[key][k] is not None and (v["weekday"] or not wd)]
            eq = 1.0
            for r in rs:
                eq *= 1 + r
            summ[f"{name}_{k}"] = {"days": len(rs), "return_pct": round((eq - 1) * 100, 2), "hit_days": sum(r > 0 for r in rs)}
    L["summary"] = summ; L["updated"] = day_str(now)
    json.dump(L, open(path, "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
