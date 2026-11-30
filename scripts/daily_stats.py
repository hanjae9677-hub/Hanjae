"""Day trading judged one day at a time: how often a day is up, the size of a typical win and
loss, losing streaks, and weekly / monthly hit rates. Costs per round trip as in the research.

  python3 scripts/daily_stats.py var-xyz var-daily var-ml
"""
import json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from daily_target import load, vb_book  # noqa: E402  (stock-perp breakout, 10 bps)
from cross_asset_robust import frame, daily, im  # noqa: E402
from day_trading import load_daily, vb_returns  # noqa: E402


def streak(x):
    best = cur = 0
    for v in x:
        cur = cur + 1 if v < 0 else 0
        best = max(best, cur)
    return best


def stats(r, name, period, cost):
    tr = r[r != 0]
    wk = (1 + r).resample("W").prod() - 1
    mo = (1 + r).resample("ME").prod() - 1
    eq = (1 + r).cumprod()
    return {"name": name, "period": period, "cost": cost, "days": int(len(r)), "trade_days": int(len(tr)),
            "avg_day_pct": round(float(r.mean() * 100), 3), "median_trade_pct": round(float(tr.median() * 100), 2),
            "win_pct": round(float((tr > 0).mean() * 100), 1), "avg_win_pct": round(float(tr[tr > 0].mean() * 100), 2),
            "avg_loss_pct": round(float(tr[tr < 0].mean() * 100), 2), "best_pct": round(float(tr.max() * 100), 1),
            "worst_pct": round(float(tr.min() * 100), 1), "loss_streak": int(streak(tr.values)),
            "weeks_up_pct": round(float((wk > 0).mean() * 100), 1), "months_up_pct": round(float((mo > 0).mean() * 100), 1),
            "total_pct": round(float((eq.iloc[-1] - 1) * 100), 1), "max_dd_pct": round(float((1 - eq / eq.cummax()).max() * 100), 1)}


def main():
    xyz, dly, out = sys.argv[1:4]
    res, series = [], {}
    s = vb_book(load(xyz, "stock")); series["stock_vb"] = s
    res.append(stats(s, "주식 무기한선물 · 변동성 돌파", f"{s.index[0].date()} ~ {s.index[-1].date()}", "10bps"))
    C = {}
    import glob
    for p in sorted(glob.glob(os.path.join(xyz, "commodity__*.json"))):
        j = json.load(open(p))
        if len(j["h2"]) < 1500: continue
        df = frame(j); C[os.path.basename(p)] = im(df, daily(df), 12, 0.0010)
    c = pd.DataFrame(C).mean(axis=1).dropna(); series["commodity_im"] = c
    res.append(stats(c, "원자재 무기한선물 · 장중 모멘텀", f"{c.index[0].date()} ~ {c.index[-1].date()}", "10bps"))
    D = {k: v for k, v in load_daily(dly).items() if not k.startswith("xyz:")}
    cv = pd.DataFrame({k: vb_returns(v) for k, v in D.items()}).mean(axis=1)
    cv = cv[cv.index >= "2024-01-01"].dropna(); series["crypto_vb"] = cv
    res.append(stats(cv, "코인 · 변동성 돌파 (검증구간)", f"{cv.index[0].date()} ~ {cv.index[-1].date()}", "15bps"))
    for x in res:
        print(x)
    daily_rows = [{"date": str(d.date()), "series": k, "ret_pct": round(float(v * 100), 3)} for k, ser in series.items() for d, v in ser.items()]
    json.dump({"stats": res, "daily": daily_rows}, open(os.path.join(out, "daily_stats.json"), "w"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
