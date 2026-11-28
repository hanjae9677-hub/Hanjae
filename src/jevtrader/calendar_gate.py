"""Event blackout gate (hard rule in code, not a prompt hint).

Around scheduled macro events and token unlocks, new entries are blocked.
Reducing positions is always allowed. Events live in research/events.json;
only add an event with a cited source.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Event:
    name: str
    ts_ms: int
    symbols: tuple[str, ...]     # ("*",) = all symbols
    before_ms: int
    after_ms: int
    source: str


def _parse_ts(s: str) -> int:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp() * 1000)


def load_events(path: str) -> list[Event]:
    with open(path) as f:
        raw = json.load(f)["events"]
    return [Event(e["name"], _parse_ts(e["time_utc"]), tuple(e.get("symbols", ["*"])),
                  int(e.get("before_min", 120)) * 60_000, int(e.get("after_min", 120)) * 60_000,
                  e["source"]) for e in raw]


class CalendarGate:
    def __init__(self, events: list[Event]):
        self.events = events

    def blackout(self, symbol: str, now_ms: int) -> Event | None:
        for e in self.events:
            if ("*" in e.symbols or symbol in e.symbols) and \
                    e.ts_ms - e.before_ms <= now_ms <= e.ts_ms + e.after_ms:
                return e
        return None
