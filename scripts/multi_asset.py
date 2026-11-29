"""Every common investing rule on every asset class we can get decades of data for (FRED).

  python3 scripts/multi_asset.py var-fred var-ml

Assets (daily, returns built from public series; caveats in the notes):
  equity   Nasdaq Composite (1971-), Nasdaq 100 (1986-), Nikkei 225 (1949-), S&P 500 / Dow (2016-)
           price indices, dividends not included (~1.5-2%/yr missing)
  bond     US 10-year and 2-year Treasury total return approximated from the yield:
           carry y/252 minus duration x change in yield (+ convexity)
  fx       holding KRW, JPY, EUR, GBP, CNY, CHF, AUD, CAD against USD (spot only; the
           interest-rate part is in the separate carry strategy)
  commodity WTI, Brent, Henry Hub gas spot (futures roll costs not included)
  crypto   Bitcoin, Ether (Coinbase)
Rules (textbook, nothing searched):
  hold          buy and hold
  tsmom_12_1    monthly: long if the 12-month return excluding the last month > 0, else short;
                position sized to 15% annual vol (60-day), capped at 2x
  tsmom_3m      same with a 3-month lookback;  tsmom_1m: 1-month lookback
  ma200         long when close > 200-day average, else in cash (long-only)
  rsi2          buy when 2-day RSI < 10, sell when RSI > 70 or after 5 days (long-only)
  turn_of_month long from the last trading day of a month through the 3rd trading day
  halloween     long November-April, cash May-October
Portfolios: diversified trend (tsmom_12_1 on all assets, equal risk), 60/40 (Nasdaq 100 /
10y bond), risk parity (equity, bond, oil, gold-less), FX carry (monthly, long currencies
whose 3-month rate is above the US rate, short those below, return = spot + rate gap).
Costs per unit traded: equity/commodity 3 bps, bond/FX 1 bp, crypto 10 bps.
Windows: design 1990-2007, test 2008-2026 (assets that start later use what exists).
"""
import json, os, sys
import numpy as np, pandas as pd

SRC, OUT = sys.argv[1], sys.argv[2]
DESIGN, TEST = ("1990-01-01", "2008-01-01"), ("2008-01-01", "2027-01-01")


def fred(sid):
    p = os.path.join(SRC, sid + ".csv")
    s = pd.read_csv(p, index_col=0, parse_dates=True).iloc[:, 0]
    return pd.to_numeric(s, errors="coerce").dropna()


def bond_tr(yield_pct, dur, conv):
    y = yield_pct / 100
    dy = y.diff()
    return (y.shift(1) / 252 - dur * dy + 0.5 * conv * dy ** 2).dropna()


def build_assets():
    A, cls, cost = {}, {}, {}
    def add(name, r, c, k):
        A[name] = r.dropna(); cls[name] = c; cost[name] = k
    for sid, nm in (("NASDAQCOM", "Nasdaq"), ("NASDAQ100", "Nasdaq 100"), ("NIKKEI225", "Nikkei 225"), ("SP500", "S&P 500"), ("DJIA", "Dow")):
        add(nm, fred(sid).pct_change(), "주식지수", 0.0003)
    add("미국 10년물", bond_tr(fred("DGS10"), 8.5, 85), "채권", 0.0001)
    add("미국 2년물", bond_tr(fred("DGS2"), 1.9, 4.5), "채권", 0.0001)
    for sid, nm, inv in (("DEXKOUS", "원화", True), ("DEXJPUS", "엔화", True), ("DEXUSEU", "유로", False), ("DEXUSUK", "파운드", False),
                         ("DEXCHUS", "위안", True), ("DEXSZUS", "스위스프랑", True), ("DEXUSAL", "호주달러", False), ("DEXCAUS", "캐나다달러", True)):
        s = fred(sid); r = (1 / s).pct_change() if inv else s.pct_change()
        add(nm, r, "환율", 0.0001)
    for sid, nm in (("DCOILWTICO", "WTI 원유"), ("DCOILBRENTEU", "브렌트유"), ("DHHNGSP", "천연가스")):
        s = fred(sid); s = s[s > 0]
        add(nm, s.pct_change().clip(-0.5, 0.5), "원자재", 0.0003)
    for sid, nm in (("CBBTCUSD", "비트코인"), ("CBETHUSD", "이더리움")):
        add(nm, fred(sid).pct_change(), "코인", 0.0010)
    return A, cls, cost


def prices(r):
    return (1 + r).cumprod()


def tsmom(r, look_days, skip_days, cost, target=0.15):
    p = prices(r)
    mom = p.shift(skip_days) / p.shift(look_days) - 1
    vol = r.rolling(60).std() * np.sqrt(252)
    month_end = r.index.to_series().groupby(r.index.to_period("M")).transform("max") == r.index.to_series()
    raw = (np.sign(mom) * (target / vol)).clip(-2, 2)
    w = raw.where(month_end).ffill().fillna(0.0)
    return run(r, w, cost)


def run(r, w, cost):
    wp = w.shift(1).fillna(0.0)
    return wp * r - (w - w.shift(1).fillna(0.0)).abs() * cost


def ma200(r, cost):
    p = prices(r); w = (p > p.rolling(200).mean()).astype(float); return run(r, w, cost)


def rsi2(r, cost):
    p = prices(r); d = p.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / 2, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    pos, age, w = 0.0, 0, []
    for v in rsi.fillna(50).values:
        if pos == 0 and v < 10: pos, age = 1.0, 0
        elif pos == 1:
            age += 1
            if v > 70 or age >= 5: pos = 0.0
        w.append(pos)
    return run(r, pd.Series(w, index=r.index), cost)


def turn_of_month(r, cost):
    idx = r.index; per = idx.to_period("M")
    s = pd.Series(range(len(idx)), index=idx)
    rank_fwd = s.groupby(per).rank(method="first")
    rank_back = s.groupby(per).rank(method="first", ascending=False)
    # position held on day t (signal decided at t-1 close): last day of month and first 3 days
    w = ((rank_back == 1) | (rank_fwd <= 3)).astype(float).shift(-1).fillna(0.0)
    return run(r, w, cost)


def halloween(r, cost):
    m = r.index.month
    w = pd.Series(((m >= 11) | (m <= 4)).astype(float), index=r.index).shift(-1).fillna(0.0)
    return run(r, w, cost)


def stats(r):
    r = r.dropna()
    if len(r) < 250:
        return None
    eq = (1 + r).cumprod(); yrs = len(r) / 252
    return {"ann_pct": round((eq.iloc[-1] ** (1 / yrs) - 1) * 100, 1), "vol_pct": round(r.std() * np.sqrt(252) * 100, 1),
            "sharpe": round(r.mean() / r.std() * np.sqrt(252), 2) if r.std() > 0 else None,
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max()) * 100, 1), "years": round(yrs, 1)}


def win(r, w):
    return r[(r.index >= w[0]) & (r.index < w[1])]


def fx_carry(A):
    rates = {"원화": "IR3TIB01KRM156N", "엔화": "IR3TIB01JPM156N", "유로": "IR3TIB01EZM156N", "파운드": "IR3TIB01GBM156N",
             "호주달러": "IR3TIB01AUM156N", "스위스프랑": "IR3TIB01CHM156N", "캐나다달러": "IR3TIB01CAM156N"}
    us = fred("IR3TIB01USM156N")
    legs = []
    for ccy, sid in rates.items():
        rt = fred(sid)
        gap = (rt - us.reindex(rt.index)).dropna() / 100                       # annual rate gap
        r = A[ccy]
        g = gap.reindex(r.index, method="ffill").shift(21)                      # known with a month's lag
        side = np.sign(g)
        month_end = r.index.to_series().groupby(r.index.to_period("M")).transform("max") == r.index.to_series()
        w = side.where(month_end).ffill()
        leg = w.shift(1) * (r + g / 252) - w.diff().abs().fillna(0) * 0.0001
        legs.append(leg.rename(ccy))
    L = pd.concat(legs, axis=1)
    return L.mean(axis=1, skipna=True).dropna()


def main():
    A, cls, cost = build_assets()
    rules = {"hold": lambda r, c: r, "tsmom_12_1": lambda r, c: tsmom(r, 252, 21, c), "tsmom_3m": lambda r, c: tsmom(r, 63, 0, c),
             "tsmom_1m": lambda r, c: tsmom(r, 21, 0, c), "ma200": ma200, "rsi2": rsi2, "turn_of_month": turn_of_month, "halloween": halloween}
    res = {"assets": {}, "classes": cls}
    series = {}
    for name, r in A.items():
        res["assets"][name] = {"class": cls[name], "start": str(r.index[0].date())}
        for rule, fn in rules.items():
            if rule in ("turn_of_month", "halloween", "rsi2") and cls[name] not in ("주식지수", "코인"):
                continue
            s = fn(r, cost[name]); series[(name, rule)] = s
            res["assets"][name][rule] = {"design": stats(win(s, DESIGN)), "test": stats(win(s, TEST)), "all": stats(s)}
    # portfolios
    tr = pd.DataFrame({n: series[(n, "tsmom_12_1")] for n in A if cls[n] != "코인"})
    port = {}
    port["분산 추세추종 (코인 제외, 자산 동일 위험)"] = tr.mean(axis=1, skipna=True)
    eq_, bd = A["Nasdaq 100"], A["미국 10년물"]
    df = pd.concat([eq_, bd], axis=1).dropna()
    port["60/40 (나스닥100 / 미국 10년물)"] = 0.6 * df.iloc[:, 0] + 0.4 * df.iloc[:, 1]
    rp_assets = ["Nasdaq 100", "미국 10년물", "WTI 원유"]
    R = pd.concat([A[a] for a in rp_assets], axis=1, keys=rp_assets).dropna()
    iv = 1 / (R.rolling(60).std())
    w = iv.div(iv.sum(axis=1), axis=0).shift(1)
    port["리스크 패리티 (나스닥100·10년물·원유)"] = (w * R).sum(axis=1)[60:]
    port["FX 캐리 (금리 높은 통화 롱)"] = fx_carry(A)
    port["나스닥100 보유"] = A["Nasdaq 100"]
    res["portfolios"] = {k: {"design": stats(win(v, DESIGN)), "test": stats(win(v, TEST)), "all": stats(v),
                             "by_decade": {f"{d}s": stats(v[(v.index.year >= d) & (v.index.year < d + 10)]) for d in (1990, 2000, 2010, 2020)}}
                         for k, v in port.items()}
    res["equity_curves"] = {k: [[str(t.date()), round(float(x), 4)] for t, x in (1 + v.dropna()).cumprod().resample("ME").last().items()] for k, v in port.items()}
    # summary per rule: in how many assets is it positive (Sharpe > 0.3) in both windows
    summ = {}
    for rule in rules:
        rows = [(n, v[rule]) for n, v in res["assets"].items() if rule in v and v[rule]["design"] and v[rule]["test"]]
        good = [n for n, x in rows if (x["design"]["sharpe"] or 0) > 0.3 and (x["test"]["sharpe"] or 0) > 0.3]
        summ[rule] = {"assets_tested": len(rows), "pass_both": good,
                      "median_test_sharpe": round(float(np.median([x["test"]["sharpe"] or 0 for _, x in rows])), 2) if rows else None}
    res["rule_summary"] = summ
    for rule, s in summ.items():
        print(f"{rule:14s} tested {s['assets_tested']:2d} · pass both windows: {s['pass_both']} · median test Sharpe {s['median_test_sharpe']}")
    for k, v in res["portfolios"].items():
        print(f"{k:34s} design {v['design']} | test {v['test']}")
    json.dump(res, open(os.path.join(OUT, "multi_asset.json"), "w"), indent=1, ensure_ascii=False, default=str)


if __name__ == "__main__":
    main()
