"""One daily cycle of the jev-trader paper books on your own computer (Mac or Linux).
No orders are ever sent: every position lives in local JSON ledgers.

  python3 scripts/auto_daily.py ~/jev-trader-data

Steps, in order:
  1. book v2 (conservative)  scripts/paper_v2_step.py   -> DATA/paper
  2. book v3.1 (stable)      scripts/paper_v3_step.py   -> DATA/paper3
  3. forward day-trading test scripts/forward_daytrade_step.py -> DATA/fwd
  4. per-book report.html, one line per day in DATA/history.json, home page DATA/index.html
  5. DATA/last_run.json with a one-line summary (used for the desktop notification)
A step whose market-data request fails is retried once after a minute. Halts are never reset
here; a halted book stays halted until the operator resets it with the documented phrase.
Exit code 0 when every step worked, 1 otherwise.
"""
import json, os, subprocess, sys, time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
BOOKS = [  # name, label, directory, step script, backtest file in DATA, branch it comes from
    ("v2", "v2 보수형", "paper", "scripts/paper_v2_step.py", "backtest_v2.json", "paper-v2:paper/backtest.json"),
    ("v3", "v3.1 안정형", "paper3", "scripts/paper_v3_step.py", "backtest_v3.json", "paper-v3:paper3/backtest.json"),
]


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sh(args, log, retry=True, timeout=900):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    for attempt in (1, 2):
        p = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
        log.write(f"$ {' '.join(args)}  (attempt {attempt}, exit {p.returncode})\n{p.stdout[-4000:]}{p.stderr[-4000:]}\n")
        log.flush()
        if p.returncode == 0 or not retry:
            return p.returncode == 0
        time.sleep(60)
    return False


def ensure_backtest(data, fname, ref, log):
    path = os.path.join(data, fname)
    if os.path.exists(path):
        return path
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "paper-v2", "paper-v3"], cwd=ROOT, capture_output=True, timeout=120)
        out = subprocess.run(["git", "show", "origin/" + ref], cwd=ROOT, capture_output=True, timeout=60)
        if out.returncode == 0 and out.stdout:
            open(path, "wb").write(out.stdout)
            return path
    except Exception as e:  # git missing or offline: the report is built without the backtest line
        log.write(f"backtest {fname} not available: {e}\n")
    return None


def book_summary(d):
    p = os.path.join(d, "report.json")
    if not os.path.exists(p):
        return None
    r = json.load(open(p))
    coins = sorted({k.split(":")[1] for k in r.get("positions", {}) if k.split(":")[0] in ("hl", "dydx")})
    return {k: r.get(k) for k in ("as_of", "equity", "start", "pnl", "funding_total", "fees_total", "hlp_earned", "halted", "events")} | {"b_coins": coins}


def append_history(data, books):
    path = os.path.join(data, "history.json")
    h = json.load(open(path)) if os.path.exists(path) else []
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    row = {"date": day} | {k: (v or {}).get("equity") for k, v in books.items()}
    h = [x for x in h if x.get("date") != day] + [row]
    json.dump(h, open(path, "w"), indent=0)
    return h


def summary_line(books, fwd, errors):
    parts = []
    for name, label, *_ in BOOKS:
        b = books.get(name)
        if b and b.get("equity") is not None:
            s = f"{label} {b['equity']:,.0f}달러 ({b['pnl']:+,.2f})"
            if b.get("halted"):
                s += " 정지됨"
            parts.append(s)
    if fwd and fwd.get("stock_vb_10bps"):
        parts.append(f"주식 돌파 {fwd['stock_vb_10bps']['days']}일 {fwd['stock_vb_10bps']['return_pct']:+.2f}%")
    line = " · ".join(parts) or "결과 없음"
    return ("오류: " + "; ".join(errors) + " · " if errors else "") + line


def main():
    if os.environ.get("JEV_LIVE") == "1":
        sys.exit("This tool only paper trades. Unset JEV_LIVE.")
    data = os.path.abspath(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/jev-trader-data"))
    os.makedirs(os.path.join(data, "logs"), exist_ok=True)
    py = sys.executable
    started = now_iso()
    errors, books = [], {}
    with open(os.path.join(data, "logs", "daily.log"), "a") as log:
        log.write(f"\n===== {started} =====\n")
        for name, label, sub, script, bt_name, ref in BOOKS:
            d = os.path.join(data, sub)
            if not sh([py, script, d], log):
                errors.append(f"{label} 실행 실패")
            bt = ensure_backtest(data, bt_name, ref, log)
            if os.path.exists(os.path.join(d, "report.json")):
                sh([py, "scripts/build_paper_report.py", d, os.path.join(d, "report.html")] + ([bt] if bt else []), log, retry=False)
            books[name] = book_summary(d)
        fwd_dir = os.path.join(data, "fwd")
        if not sh([py, "scripts/forward_daytrade_step.py", fwd_dir], log):
            errors.append("실시간 검증 채점 실패")
        lp = os.path.join(fwd_dir, "ledger.json")
        fwd = json.load(open(lp)).get("summary") if os.path.exists(lp) else None
        history = append_history(data, books)
        result = {"started": started, "finished": now_iso(), "ok": not errors, "errors": errors, "books": books,
                  "forward": fwd, "summary": summary_line(books, fwd, errors)}
        json.dump(result, open(os.path.join(data, "last_run.json"), "w"), ensure_ascii=False, indent=1)
        from build_local_home import build
        build(data, result, history)
        log.write(result["summary"] + "\n")
    print(result["summary"])
    sys.exit(0 if not errors else 1)


if __name__ == "__main__":
    main()
