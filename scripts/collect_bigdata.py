"""Collect a larger dataset for indicator research: Hyperliquid 2h candles (1 year,
the most the 5000-candle limit allows at 2h) and hourly funding history for the
top-N main-dex perps by 24h volume plus listed xyz stock/commodity markets.

  python3 scripts/collect_bigdata.py var-big --top 40
Writes var-big/<coin>.json = {"candles": [...], "funding": [[ts, rate], ...]}.
Public endpoints only; no keys.
"""
import argparse, json, os, sys, time, urllib.request

URL = "https://api.hyperliquid.xyz/info"
XYZ = ["xyz:GOLD", "xyz:SILVER", "xyz:CL", "xyz:XYZ100", "xyz:NVDA", "xyz:TSLA",
       "xyz:AAPL", "xyz:MSFT", "xyz:SP500", "xyz:SMSN"]


def post(body, tries=6):
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    for i in range(tries):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=30).read())
        except Exception as e:
            time.sleep(min(30, 2 * 2 ** i)); last = e
    raise RuntimeError(f"failed {body}: {last}")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--days", type=int, default=365)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    meta, ctx = post({"type": "metaAndAssetCtxs"})
    rows = [(u["name"], float(c.get("dayNtlVlm") or 0)) for u, c in zip(meta["universe"], ctx)
            if not u.get("isDelisted")]
    coins = [n for n, _ in sorted(rows, key=lambda x: -x[1])[: a.top]] + XYZ
    end = int(time.time() // 7200 * 7200 * 1000); start = end - a.days * 86_400_000
    for c in coins:
        path = os.path.join(a.out, c.replace(":", "_") + ".json")
        if os.path.exists(path):
            continue
        cand = {}
        t = start
        while t < end:
            for k in post({"type": "candleSnapshot", "req": {"coin": c, "interval": "2h",
                           "startTime": t, "endTime": min(end, t + 4000 * 7_200_000)}}):
                cand[k["t"]] = k
            t += 4000 * 7_200_000; time.sleep(0.3)
        fund, t = {}, start
        while t < end:
            page = post({"type": "fundingHistory", "coin": c, "startTime": t, "endTime": end})
            if not page:
                break
            for f in page:
                fund[int(f["time"])] = float(f["fundingRate"])
            nxt = max(int(f["time"]) for f in page) + 1
            if nxt <= t:
                break
            t = nxt; time.sleep(0.35)
        json.dump({"coin": c, "candles": [cand[k] for k in sorted(cand)],
                   "funding": sorted(fund.items())}, open(path, "w"))
        print(c, len(cand), "candles", len(fund), "funding", flush=True)


if __name__ == "__main__":
    main()
