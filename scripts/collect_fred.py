"""Download daily/monthly series from FRED (St. Louis Fed public CSV, no key).
  python3 scripts/collect_fred.py var-fred"""
import os, sys, time, urllib.request
SERIES = {
    # equities
    "NASDAQCOM": "Nasdaq Composite", "NASDAQ100": "Nasdaq 100", "SP500": "S&P 500", "DJIA": "Dow Jones", "NIKKEI225": "Nikkei 225",
    # FX (units per USD unless noted)
    "DEXKOUS": "KRW per USD", "DEXJPUS": "JPY per USD", "DEXUSEU": "USD per EUR", "DEXUSUK": "USD per GBP", "DEXCHUS": "CNY per USD",
    "DEXSZUS": "CHF per USD", "DEXUSAL": "USD per AUD", "DEXCAUS": "CAD per USD", "DTWEXBGS": "Broad USD index",
    # rates
    "DGS10": "US 10y yield", "DGS2": "US 2y yield", "DGS3MO": "US 3m yield", "DFF": "Fed funds", "BAMLH0A0HYM2": "US high-yield spread",
    # commodities
    "DCOILWTICO": "WTI crude", "DCOILBRENTEU": "Brent crude", "DHHNGSP": "Henry Hub gas", "GOLDAMGBD228NLBM": "Gold (London AM)",
    # other
    "VIXCLS": "VIX", "CBBTCUSD": "Bitcoin (Coinbase)", "CBETHUSD": "Ether (Coinbase)",
    # short rates for FX carry (monthly, OECD)
    "IR3TIB01KRM156N": "Korea 3m", "IR3TIB01JPM156N": "Japan 3m", "IR3TIB01EZM156N": "Euro 3m", "IR3TIB01GBM156N": "UK 3m",
    "IR3TIB01AUM156N": "Australia 3m", "IR3TIB01CHM156N": "Switzerland 3m", "IR3TIB01CAM156N": "Canada 3m", "IR3TIB01USM156N": "US 3m",
}
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
for sid, name in SERIES.items():
    p = os.path.join(out, sid + ".csv")
    if os.path.exists(p):
        continue
    try:
        txt = urllib.request.urlopen(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=60).read().decode()
        open(p, "w").write(txt)
        lines = txt.strip().splitlines()
        print(f"{sid:18s} {name:22s} {len(lines)-1:6d} rows {lines[1].split(',')[0]} → {lines[-1].split(',')[0]}", flush=True)
    except Exception as e:
        print(sid, "failed", e, flush=True)
    time.sleep(1.0)
