"""Map Jev's raw direction probability to an empirical win probability.

Jev's "direction=long with p=0.85" is a judgment about the state, not the
probability that *this trade, with this stop/target, after costs* wins. Kelly
needs the latter, so we fit a binned map from logged outcomes every night.
Until a bin has enough samples we shrink hard toward the NO-EDGE prior: the
random-walk probability of hitting a target R times the stop before the stop,
1/(1+R). (0.5 would silently assume an edge for any R > 1.)
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class BinnedCalibrator:
    edges: tuple[float, ...] = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0001)
    min_samples: int = 50
    prior_p: float = 1 / (1 + 1.5)      # = 1/(1+reward_to_risk); keep in sync with GateConfig
    prior_strength: int = 20
    wins: list[int] = field(default_factory=list)
    counts: list[int] = field(default_factory=list)

    def __post_init__(self):
        n = len(self.edges) - 1
        self.wins = self.wins or [0] * n
        self.counts = self.counts or [0] * n

    def _bin(self, p: float) -> int:
        for i in range(len(self.edges) - 1):
            if self.edges[i] <= p < self.edges[i + 1]:
                return i
        return 0

    def update(self, raw_p: float, won: bool) -> None:
        i = self._bin(raw_p)
        self.counts[i] += 1
        self.wins[i] += int(won)

    def win_prob(self, raw_p: float) -> float:
        i = self._bin(raw_p)
        n, w = self.counts[i], self.wins[i]
        a = self.prior_p * self.prior_strength
        post = (w + a) / (n + self.prior_strength)
        if n < self.min_samples:
            weight = n / self.min_samples
            return self.prior_p + weight * (post - self.prior_p)
        return post

    def dump(self) -> str:
        return json.dumps({"edges": self.edges, "wins": self.wins, "counts": self.counts,
                           "prior_p": self.prior_p})

    @classmethod
    def load(cls, s: str) -> "BinnedCalibrator":
        d = json.loads(s)
        return cls(edges=tuple(d["edges"]), wins=d["wins"], counts=d["counts"],
                   prior_p=d.get("prior_p", 0.4))
