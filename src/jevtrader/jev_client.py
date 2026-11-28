"""Jev decision client (TypeSafe System One API).

Wire format verified against docs.typesafe.ai on 2026-11-28:
  POST https://api.typesafe.ai/v1/systemone
  Authorization: Bearer $TYPESAFE_API_KEY
  body:  {"model", "state", "questions": {id: {"type", "instructions", "criteria"?}}}
  reply: {"model", "answers": {id: {...}}, "usage": {...}}
    choice -> {"choice", "probabilities": {option: p}, "confidence"}
    score  -> {"score" (float, may fall between levels), "probabilities": {"0": p, ...},
               "legend", "confidence"}
    noul   -> {"noul": P(yes)}   (no confidence field)
Errors: 400/401/413/415/422; 429 and 529 are retryable with backoff.

Note from the docs: `confidence` (how peaked the distribution is) is not the
same as the probability of the chosen option. The gate in policy.py uses the
calibrated probability of the chosen direction; escalation uses `confidence`.
"""
from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

REGIMES = ("trending", "mean_reverting", "high_vol", "crisis")
DIRECTIONS = ("long", "short", "neutral")
RISK_STATES = ("safe", "near_limit", "reduce")

# Pin a versioned model: aliases move and would silently shift calibration.
DEFAULT_MODEL = "jev-1.14.0"

DEFAULT_SCHEMA: dict = {
    "version": "2026-11-28.v2",
    "questions": {
        "regime": {
            "type": "choice",
            "instructions": {
                "question": "Which market regime best describes `market`?",
                "inspect": ["`market.ret_5m`", "`market.rv_5m_ann`", "`market.spread_bps`",
                            "`market.flow_imb_60s`"],
            },
            "criteria": {
                "trending": "Price is moving persistently one way with orderly spreads.",
                "mean_reverting": "Price oscillates around a level; moves fade.",
                "high_vol": "Large, fast two-way moves; volatility well above normal.",
                "crisis": "Disorderly: gapping prices, very wide spreads, one-sided liquidation.",
            },
        },
        "direction": {
            "type": "choice",
            "instructions": {
                "question": "Over the next 4 hours, which side of `market.sym` has the better "
                            "expected outcome after trading costs, given `thesis`?",
                "focus": "Choose neutral unless the evidence in `market` clearly favours a side.",
            },
            "criteria": {
                "long": "Evidence favours price rising enough to clear costs.",
                "short": "Evidence favours price falling enough to clear costs.",
                "neutral": "No side has a clear edge after costs.",
            },
        },
        "toxic_flow": {
            "type": "noul",
            "instructions": "Does `market` show informed or one-sided order flow (large trades "
                            "dominating, book imbalance against the flow) that would likely run "
                            "over a new entry?",
        },
        "setup_quality": {
            "type": "score",
            "instructions": "How closely does `market` match the conditions in `thesis`?",
            "criteria": [
                "No match: thesis conditions are absent or contradicted.",
                "Weak: one condition present, others missing.",
                "Good: most conditions present, nothing contradicting.",
                "Strong: all conditions present and clearly visible.",
            ],
        },
        "risk_state": {
            "type": "choice",
            "instructions": "Given `account.inv_frac`, `account.drawdown`, `account.day_pnl` and "
                            "`market.rv_5m_ann`, what risk posture fits?",
            "criteria": {
                "safe": "Exposure and losses are small relative to volatility.",
                "near_limit": "Exposure or losses are building; avoid adding.",
                "reduce": "Exposure or losses are too large for current volatility; cut risk.",
            },
        },
    },
}


@dataclass(frozen=True)
class Decision:
    regime: str
    regime_p: dict[str, float]
    direction: str
    direction_p: dict[str, float]
    toxic_flow: bool
    toxic_flow_p: float
    setup_quality: float                 # 0..3, may be fractional (expected level)
    setup_quality_p: dict[int, float]
    risk_state: str
    risk_state_p: dict[str, float]
    schema_version: str
    latency_ms: float
    direction_confidence: float = 1.0    # Jev's `confidence` field for direction
    model: str = ""

    @property
    def direction_conf(self) -> float:
        """Probability Jev assigns to the chosen direction."""
        return self.direction_p[self.direction]

    def validate(self) -> None:
        """Reject anything malformed. A bad response is never traded on."""
        if self.regime not in REGIMES or self.direction not in DIRECTIONS:
            raise ValueError("unknown regime/direction")
        if self.risk_state not in RISK_STATES or not 0 <= self.setup_quality <= 3:
            raise ValueError("bad risk_state/setup_quality")
        for dist in (self.regime_p, self.direction_p, self.risk_state_p, self.setup_quality_p):
            s = sum(dist.values())
            if not 0.98 <= s <= 1.02 or any(not 0.0 <= v <= 1.0 for v in dist.values()):
                raise ValueError(f"probabilities invalid (sum={s})")
        if not 0.0 <= self.toxic_flow_p <= 1.0 or not 0.0 <= self.direction_confidence <= 1.0:
            raise ValueError("bad toxic_flow_p/confidence")


class DecisionModel(Protocol):
    def decide(self, state: dict, thesis: str, schema: dict) -> Decision: ...


def build_state(snapshot: dict, thesis: str) -> dict:
    """Split the flat snapshot into the nested state the questions reference."""
    acct_keys = ("inv_frac", "drawdown", "day_pnl")
    return {
        "thesis": thesis,
        "market": {k: v for k, v in snapshot.items() if k not in acct_keys},
        "account": {k: snapshot[k] for k in acct_keys},
    }


def parse_response(body: dict, schema: dict, latency_ms: float) -> Decision:
    a = body["answers"]
    sq_p = {int(k): float(v) for k, v in a["setup_quality"]["probabilities"].items()}
    tox = float(a["toxic_flow"]["noul"])
    d = Decision(
        regime=a["regime"]["choice"], regime_p=a["regime"]["probabilities"],
        direction=a["direction"]["choice"], direction_p=a["direction"]["probabilities"],
        toxic_flow=tox >= 0.5, toxic_flow_p=tox,
        setup_quality=float(a["setup_quality"]["score"]), setup_quality_p=sq_p,
        risk_state=a["risk_state"]["choice"], risk_state_p=a["risk_state"]["probabilities"],
        schema_version=schema["version"], latency_ms=latency_ms,
        direction_confidence=float(a["direction"].get("confidence", 1.0)),
        model=body.get("model", ""),
    )
    d.validate()
    return d


class JevHTTP:
    """Minimal stdlib client. Key comes from the environment only."""

    RETRYABLE = (429, 529)

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 base_url: str | None = None, timeout_s: float = 1.0, max_retries: int = 2):
        self.api_key = api_key or os.environ.get("TYPESAFE_API_KEY", "")
        self.model = model or os.environ.get("JEV_MODEL", DEFAULT_MODEL)
        self.base_url = (base_url or os.environ.get("TYPESAFE_BASE_URL",
                                                    "https://api.typesafe.ai")).rstrip("/")
        self.timeout_s, self.max_retries = timeout_s, max_retries
        if not self.api_key:
            raise RuntimeError("TYPESAFE_API_KEY is not set")

    def request_body(self, state: dict, schema: dict) -> dict:
        return {"model": self.model, "state": state, "questions": schema["questions"]}

    def decide(self, state: dict, thesis: str, schema: dict) -> Decision:
        payload = json.dumps(self.request_body(state, schema)).encode()
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                self.base_url + "/v1/systemone", data=payload, method="POST",
                headers={"Authorization": f"Bearer {self.api_key}",
                         "Content-Type": "application/json"})
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                    body = json.loads(r.read())
                return parse_response(body, schema, (time.perf_counter() - t0) * 1000)
            except urllib.error.HTTPError as e:
                if e.code in self.RETRYABLE and attempt < self.max_retries:
                    wait = float(e.headers.get("retry-after", 0) or 0) or 0.2 * 2 ** attempt
                    time.sleep(min(wait, 2.0) + random.random() * 0.05)
                    continue
                raise
        raise RuntimeError("unreachable")


class RuleBasedStub:
    """Deterministic stand-in for tests, backtests and paper runs without a key.
    It is NOT a strategy; it exists so the plumbing can be exercised end to end."""

    def decide(self, state: dict, thesis: str, schema: dict) -> Decision:
        s = {**state["market"], **state["account"]}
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

        def one_hot(opts, v):
            return {o: (0.9 if o == v else 0.1 / (len(opts) - 1)) for o in opts}

        tox = s["max_trade_x_avg"] > 8
        return Decision(
            regime=regime, regime_p=one_hot(REGIMES, regime),
            direction=direction, direction_p=dp,
            toxic_flow=tox, toxic_flow_p=0.9 if tox else 0.1,
            setup_quality=float(q), setup_quality_p=one_hot((0, 1, 2, 3), q),
            risk_state=risk, risk_state_p=one_hot(RISK_STATES, risk),
            schema_version=schema["version"], latency_ms=0.0,
            direction_confidence=conf, model="stub",
        )
