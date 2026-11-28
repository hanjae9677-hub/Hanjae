"""Jev decision client.

Jev (TypeSafe AI) returns typed answers with probabilities instead of text.
Public listings show it on Vercel AI Gateway as `typesafe-ai/jev`, on Runware
at `/v1/decisions`, and in Ollama at `/v1/systemone`. This session could not
reach the vendor docs, so the wire format in `_to_request` / `_from_response`
is an ADAPTER TO VERIFY against docs.typesafe.ai before going live. Everything
else in the system depends only on the `Decision` dataclass below.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import dataclass
from typing import Protocol

REGIMES = ("trending", "mean_reverting", "high_vol", "crisis")
DIRECTIONS = ("long", "short", "neutral")
RISK_STATES = ("safe", "near_limit", "reduce")

# The schema: one call, five questions evaluated in parallel.
DEFAULT_SCHEMA: dict = {
    "version": "2026-11-28.v1",
    "questions": [
        {"id": "regime", "type": "choice", "options": list(REGIMES),
         "prompt": "Which market regime best describes this state?"},
        {"id": "direction", "type": "choice", "options": list(DIRECTIONS),
         "prompt": "Over the next 4h, which side has the better expected outcome net of costs?"},
        {"id": "toxic_flow", "type": "bool",
         "prompt": "Is recent order flow likely informed/toxic against a new entry?"},
        {"id": "setup_quality", "type": "score", "min": 0, "max": 3,
         "prompt": "How well does this state match the setup thesis below?"},
        {"id": "risk_state", "type": "choice", "options": list(RISK_STATES),
         "prompt": "Given inventory, drawdown and volatility, what is the risk posture?"},
    ],
}


@dataclass(frozen=True)
class Decision:
    regime: str
    regime_p: dict[str, float]
    direction: str
    direction_p: dict[str, float]
    toxic_flow: bool
    toxic_flow_p: float
    setup_quality: int
    setup_quality_p: dict[int, float]
    risk_state: str
    risk_state_p: dict[str, float]
    schema_version: str
    latency_ms: float

    @property
    def direction_conf(self) -> float:
        return self.direction_p[self.direction]

    def validate(self) -> None:
        """Reject anything malformed. A bad response is never traded on."""
        assert self.regime in REGIMES and self.direction in DIRECTIONS
        assert self.risk_state in RISK_STATES and 0 <= self.setup_quality <= 3
        for dist in (self.regime_p, self.direction_p, self.risk_state_p, self.setup_quality_p):
            s = sum(dist.values())
            assert 0.98 <= s <= 1.02, f"probabilities sum to {s}"
            assert all(0.0 <= v <= 1.0 for v in dist.values())
        assert 0.0 <= self.toxic_flow_p <= 1.0


class DecisionModel(Protocol):
    def decide(self, state_text: str, thesis: str, schema: dict) -> Decision: ...


class JevHTTP:
    """HTTP adapter. Endpoint and key come from the environment only."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 timeout_s: float = 0.5):
        self.base_url = base_url or os.environ.get("JEV_BASE_URL", "")
        self.api_key = api_key or os.environ.get("JEV_API_KEY", "")
        self.model = os.environ.get("JEV_MODEL", "jev")
        self.timeout_s = timeout_s
        if not self.base_url or not self.api_key:
            raise RuntimeError("JEV_BASE_URL and JEV_API_KEY must be set")

    def _to_request(self, state_text: str, thesis: str, schema: dict) -> dict:
        # VERIFY against vendor docs: field names are assumptions.
        return {"model": self.model, "state": f"{thesis}\n\nSTATE:{state_text}",
                "questions": schema["questions"]}

    def _from_response(self, body: dict, schema: dict, latency_ms: float) -> Decision:
        # VERIFY: assumes {"answers": {id: {"value": ..., "probabilities": {...}}}}
        a = body["answers"]
        sq = {int(k): float(v) for k, v in a["setup_quality"]["probabilities"].items()}
        return Decision(
            regime=a["regime"]["value"], regime_p=a["regime"]["probabilities"],
            direction=a["direction"]["value"], direction_p=a["direction"]["probabilities"],
            toxic_flow=bool(a["toxic_flow"]["value"]),
            toxic_flow_p=float(a["toxic_flow"]["probabilities"].get("true", 0.0)),
            setup_quality=int(a["setup_quality"]["value"]), setup_quality_p=sq,
            risk_state=a["risk_state"]["value"], risk_state_p=a["risk_state"]["probabilities"],
            schema_version=schema["version"], latency_ms=latency_ms,
        )

    def decide(self, state_text: str, thesis: str, schema: dict) -> Decision:
        req = urllib.request.Request(
            self.base_url.rstrip("/") + "/v1/decisions",
            data=json.dumps(self._to_request(state_text, thesis, schema)).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            body = json.loads(r.read())
        d = self._from_response(body, schema, (time.perf_counter() - t0) * 1000)
        d.validate()
        return d


class RuleBasedStub:
    """Deterministic stand-in for tests, backtests and offline paper trading."""

    def decide(self, state_text: str, thesis: str, schema: dict) -> Decision:
        s = json.loads(state_text.split("STATE:")[-1])
        trend = s["ret_5m"]
        hi_vol = s["rv_5m_ann"] > 1.2
        regime = "crisis" if s["drawdown"] > 0.12 else "high_vol" if hi_vol else (
            "trending" if abs(trend) > 0.003 else "mean_reverting")
        score = trend * 100 + s["flow_imb_60s"] + s["imb_l5"]
        direction = "long" if score > 0.6 else "short" if score < -0.6 else "neutral"
        conf = min(0.95, 0.5 + abs(score) / 4)
        rest = (1 - conf) / 2
        dp = {d: (conf if d == direction else rest) for d in DIRECTIONS}
        q = 3 if abs(score) > 1.2 else 2 if abs(score) > 0.6 else 0
        risk = "reduce" if s["drawdown"] > 0.10 else "near_limit" if abs(s["inv_frac"]) > 0.07 else "safe"
        one_hot = lambda opts, v: {o: (0.9 if o == v else 0.1 / (len(opts) - 1)) for o in opts}
        return Decision(
            regime=regime, regime_p=one_hot(REGIMES, regime),
            direction=direction, direction_p=dp,
            toxic_flow=s["max_trade_x_avg"] > 8, toxic_flow_p=0.9 if s["max_trade_x_avg"] > 8 else 0.1,
            setup_quality=q, setup_quality_p=one_hot((0, 1, 2, 3), q),
            risk_state=risk, risk_state_p=one_hot(RISK_STATES, risk),
            schema_version=schema["version"], latency_ms=0.0,
        )
