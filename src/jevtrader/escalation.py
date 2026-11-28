"""Escalation to the deep reasoner (the BRAIN).

Called only when Jev's confidence is low or the regime is crisis. While an
escalation is pending the live loop holds or reduces; it never adds risk on
the strength of an escalation alone. The deep reviewer's answer can only
*narrow* behaviour (pause symbol, reduce, keep holding), never loosen limits.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass

ALLOWED_RESPONSES = ("hold", "reduce", "pause_symbol", "resume")


@dataclass
class Escalation:
    ts_ms: int
    symbol: str
    reason: str
    snapshot: dict
    decision: dict


class EscalationQueue:
    def __init__(self, path: str = "var/escalations.jsonl"):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._last: dict[str, int] = {}

    def push(self, e: Escalation, cooldown_ms: int = 300_000) -> bool:
        if e.ts_ms - self._last.get(e.symbol, -10**18) < cooldown_ms:
            return False                       # de-duplicate bursts
        self._last[e.symbol] = e.ts_ms
        with open(self.path, "a") as f:
            f.write(json.dumps(asdict(e)) + "\n")
        return True


def deep_review_prompt(e: Escalation, thesis: str) -> str:
    """Prompt for the deep model (e.g. Claude via the Messages API).
    The response is parsed strictly; anything outside ALLOWED_RESPONSES is ignored."""
    return (
        "You are the risk reviewer for an automated crypto strategy.\n"
        f"Thesis: {thesis}\nEscalation reason: {e.reason}\n"
        f"State: {json.dumps(e.snapshot)}\nFast-model output: {json.dumps(e.decision)}\n"
        f"Reply with exactly one of {ALLOWED_RESPONSES} and one sentence of rationale."
    )


def parse_review(text: str) -> str:
    first = text.strip().split()[0].lower().strip(".,:") if text.strip() else ""
    return first if first in ALLOWED_RESPONSES else "hold"
