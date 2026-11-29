"""Live paper-trading data for the dashboard, from the books pushed to the paper branches.

  python3 scripts/build_live_data.py OUT_DIR

Reads origin/paper-v2 (paper/), origin/paper-v3 (paper3/, fwd/) after a git fetch and writes
  live_books.json   one row per daily step and book: time, equity, P&L in %
  live_status.json  one row per book: latest equity, P&L, funding, fees, HLP, halt, coins held
  live_fwd.json     forward day-trading test: days scored and cumulative return per rule and cost
Each file is {"rows": [...], "meta": [...]}, meta carrying this script's own text.
"""
import json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = open(os.path.abspath(__file__)).read()
BOOKS = [("v2 보수형", "paper-v2", "paper"), ("v3.1 안정형", "paper-v3", "paper3")]
RULES = {"stock_vb": "주식 무기한선물 · 변동성 돌파", "stock_vb_weekdays": "같은 규칙, 평일만 (참고)", "commodity_im": "원자재 무기한선물 · 장중 모멘텀"}


def show(ref):
    p = subprocess.run(["git", "show", ref], cwd=ROOT, capture_output=True, text=True)
    return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None


def write(out, name, rows, inputs):
    meta = [{"label": "build_live_data.py", "value": CODE, "type": "code", "lang": "python"}, {"label": "Input", "value": inputs}]
    json.dump({"rows": rows, "meta": meta}, open(os.path.join(out, name + ".json"), "w"), ensure_ascii=False, indent=0)


def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    subprocess.run(["git", "fetch", "-q", "origin", "paper-v2", "paper-v3"], cwd=ROOT, check=False)
    hist, status = [], []
    for label, br, d in BOOKS:
        st, rep = show(f"origin/{br}:{d}/state.json"), show(f"origin/{br}:{d}/report.json")
        if not st:
            continue
        for h in st["history"]:
            t = time.strftime("%Y-%m-%d %H:%M", time.gmtime(h["ts"] / 1000))
            hist.append({"key": f"{label}|{t}", "time": t, "book": label, "equity": round(h["equity"], 2),
                         "pnl_pct": round((h["equity"] / 10000 - 1) * 100, 3)})
        if rep:
            coins = sorted({k.split(":")[1] for k in rep.get("positions", {}) if k.split(":")[0] in ("hl", "dydx")})
            status.append({"book": label, "as_of": rep.get("as_of", "")[:16].replace("T", " "), "equity": rep.get("equity"),
                           "pnl": rep.get("pnl"), "pnl_pct": round((rep["equity"] / 10000 - 1) * 100, 3),
                           "funding_total": rep.get("funding_total"), "fees_total": rep.get("fees_total"),
                           "hlp_earned": rep.get("hlp_earned"), "halted": rep.get("halted") or "", "b_coins": ", ".join(coins) or "없음",
                           "steps": len(st["history"])})
    led = show("origin/paper-v3:fwd/ledger.json")
    fwd = []
    for k, name in RULES.items():
        for cost in ("10bps", "6bps"):
            s = (led or {}).get("summary", {}).get(f"{k}_{cost}")
            if s:
                fwd.append({"key": f"{k}_{cost}", "rule": name, "cost": cost, "days": s["days"], "return_pct": s["return_pct"], "hit_days": s["hit_days"]})
    write(out, "live_books", hist, "origin/paper-v2:paper/state.json, origin/paper-v3:paper3/state.json (history)")
    write(out, "live_status", status, "origin/paper-v2:paper/report.json, origin/paper-v3:paper3/report.json")
    write(out, "live_fwd", fwd, "origin/paper-v3:fwd/ledger.json (summary)")
    print(len(hist), "history rows,", len(status), "books,", len(fwd), "forward rows")


if __name__ == "__main__":
    main()
