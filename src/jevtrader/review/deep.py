"""Deep-review worker: the slow BRAIN for escalations.

Reads var/escalations.jsonl, asks Claude for a verdict on each new entry, and
writes var/overrides.json, which the live loop reads. A verdict can only
narrow behaviour: hold, reduce, pause_symbol, or resume (resume only clears a
pause this worker set; it never loosens a hard limit).

Run:  python -m jevtrader.review.deep --once
Needs ANTHROPIC_API_KEY (or another credential the SDK resolves).
Without credentials, every escalation resolves to "hold" (fail safe).
"""
from __future__ import annotations

import argparse
import json
import os
import time

from ..escalation import ALLOWED_RESPONSES

MODEL = "claude-opus-5-5"

SYSTEM = (
    "You review escalations from an automated crypto trading system. A fast model "
    "flagged low confidence or a crisis regime. You can only make the system more "
    "cautious or let it resume normal operation; you cannot change risk limits. "
    "Prefer hold or reduce when evidence is mixed."
)

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": list(ALLOWED_RESPONSES)},
        "rationale": {"type": "string"},
    },
    "required": ["verdict", "rationale"],
    "additionalProperties": False,
}


def ask_claude(escalation: dict, thesis: str, client=None) -> dict:
    """Returns {"verdict", "rationale"}. Any failure -> hold."""
    try:
        import anthropic
    except ImportError:
        return {"verdict": "hold", "rationale": "anthropic SDK not installed"}
    try:
        client = client or anthropic.Anthropic()
        resp = client.messages.create(
            model=MODEL,
            max_tokens=4000,
            system=SYSTEM,
            output_config={"effort": "high",
                           "format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
            messages=[{"role": "user", "content": json.dumps({
                "thesis": thesis,
                "reason": escalation["reason"],
                "state": escalation["snapshot"],
                "fast_model_output": escalation["decision"],
            })}],
        )
        if resp.stop_reason == "refusal":
            return {"verdict": "hold", "rationale": "model declined"}
        text = next((b.text for b in resp.content if b.type == "text"), "")
        out = json.loads(text)
        if out.get("verdict") not in ALLOWED_RESPONSES:
            return {"verdict": "hold", "rationale": "invalid verdict"}
        return out
    except anthropic.AuthenticationError:
        return {"verdict": "hold", "rationale": "no Anthropic credentials"}
    except anthropic.RateLimitError:
        return {"verdict": "hold", "rationale": "rate limited"}
    except anthropic.APIStatusError as e:
        return {"verdict": "hold", "rationale": f"API error {e.status_code}"}
    except anthropic.APIConnectionError:
        return {"verdict": "hold", "rationale": "connection error"}
    except (json.JSONDecodeError, StopIteration):
        return {"verdict": "hold", "rationale": "unparseable reply"}


def apply_verdict(overrides: dict, symbol: str, verdict: str, now_ms: int,
                  pause_ms: int = 4 * 3600_000) -> dict:
    o = dict(overrides)
    if verdict in ("pause_symbol", "reduce"):
        o[symbol] = {"mode": verdict, "until_ms": now_ms + pause_ms}
    elif verdict == "resume":
        o.pop(symbol, None)
    # "hold" leaves overrides unchanged; the loop already held on escalation.
    return o


def process(esc_path: str, overrides_path: str, theses: dict[str, str], cursor_path: str,
            client=None) -> int:
    done = int(open(cursor_path).read()) if os.path.exists(cursor_path) else 0
    if not os.path.exists(esc_path):
        return 0
    lines = open(esc_path).read().splitlines()
    overrides = json.load(open(overrides_path)) if os.path.exists(overrides_path) else {}
    n = 0
    for line in lines[done:]:
        e = json.loads(line)
        try:
            v = ask_claude(e, theses.get(e["symbol"], ""), client)
        except Exception as ex:      # e.g. no credentials (SDK raises TypeError): fail safe
            v = {"verdict": "hold", "rationale": f"review failed: {type(ex).__name__}"}
        overrides = apply_verdict(overrides, e["symbol"], v["verdict"], int(time.time() * 1000))
        with open(esc_path + ".verdicts", "a") as f:
            f.write(json.dumps({"ts": e["ts_ms"], "symbol": e["symbol"], **v}) + "\n")
        n += 1
    tmp = overrides_path + ".tmp"
    json.dump(overrides, open(tmp, "w"))
    os.replace(tmp, overrides_path)
    open(cursor_path, "w").write(str(len(lines)))
    return n


def main() -> None:
    from ..runner import load_theses
    ap = argparse.ArgumentParser()
    ap.add_argument("--var", default="var")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    theses = load_theses()
    while True:
        process(f"{a.var}/escalations.jsonl", f"{a.var}/overrides.json", theses,
                f"{a.var}/escalations.cursor")
        if a.once:
            break
        time.sleep(30)


if __name__ == "__main__":
    main()
