"""Ranks hypotheses by composite score for prioritized testing."""
from __future__ import annotations
from dataclasses import dataclass

_W_CONFIDENCE    = 0.25
_W_STRATEGIC     = 0.30
_W_NOVELTY       = 0.20
_W_TESTABILITY   = 0.25


@dataclass
class RankedHypothesis:
    hypothesis_id: str
    rank: int
    rank_score: float
    confidence: float
    strategic_value: float
    novelty: float
    testability: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def rank(hypotheses: list[dict]) -> list[RankedHypothesis]:
    """
    hypotheses: list of dicts with keys: hypothesis_id, confidence,
                strategic_value, novelty, testability
    """
    scored: list[tuple[float, dict]] = []
    for h in hypotheses:
        score = (
            _W_CONFIDENCE  * h.get("confidence",      0.5)
            + _W_STRATEGIC * h.get("strategic_value", 0.5)
            + _W_NOVELTY   * h.get("novelty",         0.5)
            + _W_TESTABILITY * h.get("testability",   0.5)
        )
        scored.append((round(score, 4), h))

    scored.sort(key=lambda x: x[0], reverse=True)
    result: list[RankedHypothesis] = []
    for rank_pos, (score, h) in enumerate(scored, start=1):
        result.append(
            RankedHypothesis(
                hypothesis_id=h.get("hypothesis_id", ""),
                rank=rank_pos,
                rank_score=score,
                confidence=h.get("confidence", 0.5),
                strategic_value=h.get("strategic_value", 0.5),
                novelty=h.get("novelty", 0.5),
                testability=h.get("testability", 0.5),
            )
        )
    return result
