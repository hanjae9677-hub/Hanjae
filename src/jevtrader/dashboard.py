"""Live dashboard for the paper runner (stdlib only).

  python -m jevtrader.dashboard --var var --port 8787
  open http://127.0.0.1:8787

Reads var/heartbeat.json and var/decisions.jsonl and renders them; it never
touches the trading loop directly. The one control is the kill switch: it
creates var/KILL, which the runner checks every tick (positions are then
flattened). There is deliberately no "reset" button: resetting a tripped kill
switch is an operator action in code.

Binds to 127.0.0.1 by default. If you bind elsewhere, set JEV_DASH_TOKEN; the
kill endpoint then requires it (header X-Dash-Token).
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).with_name("dashboard.html")


def tail_jsonl(path: str, n: int) -> list[dict]:
    if not os.path.exists(path):
        return []
    out: deque = deque(maxlen=n)
    with open(path) as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue                     # half-written last line
    return list(out)


def summarize(var: str, n: int = 2000) -> dict:
    recs = tail_jsonl(os.path.join(var, "decisions.jsonl"), n)
    try:
        hb = json.load(open(os.path.join(var, "heartbeat.json")))
    except (OSError, ValueError):
        hb = None
    series: dict[str, list] = {}
    for r in recs:
        series.setdefault(r["sym"], []).append([r["ts"], r["snap"]["mid"]])
    fills = [{"ts": r["fill"]["ts_ms"], "sym": r["sym"], "side": r["fill"]["side"],
              "qty": r["fill"]["qty"], "price": r["fill"]["price"], "fee": r["fill"]["fee"],
              "reason": r.get("reason", "")} for r in recs if "fill" in r]
    recent = [{"ts": r["ts"], "sym": r["sym"], "action": r["action"], "reason": r.get("reason", ""),
               "mid": r["snap"]["mid"], "spread_bps": r["snap"]["spread_bps"],
               "direction": (r.get("decision") or {}).get("direction"),
               "risk": (r.get("risk") or {}).get("reasons")} for r in recs[-40:]][::-1]
    return {
        "heartbeat": hb,
        "kill_file": os.path.exists(os.path.join(var, "KILL")),
        "demo": os.path.exists(os.path.join(var, "DEMO_NOTICE.json")),
        "actions": dict(Counter(r["action"] for r in recs)),
        "series": series,
        "fills": fills,
        "recent": recent,
    }


def make_handler(var: str, token: str | None):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):          # keep stdout quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._send(200, json.dumps(summarize(var)).encode(), "application/json")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if self.path != "/api/kill":
                return self._send(404, b"not found", "text/plain")
            if token and not hmac.compare_digest(self.headers.get("X-Dash-Token", ""), token):
                return self._send(403, b'{"ok":false,"error":"bad token"}', "application/json")
            with open(os.path.join(var, "KILL"), "w") as f:
                f.write("tripped from dashboard\n")
            self._send(200, b'{"ok":true}', "application/json")

    return H


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--var", default="var")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    a = ap.parse_args()
    token = os.environ.get("JEV_DASH_TOKEN")
    if a.host not in ("127.0.0.1", "localhost") and not token:
        raise SystemExit("Refusing to bind beyond localhost without JEV_DASH_TOKEN set.")
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(a.var, token))
    print(f"dashboard on http://{a.host}:{a.port} (var={a.var})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
