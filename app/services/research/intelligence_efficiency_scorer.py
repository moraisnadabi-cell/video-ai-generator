"""Scores the overall efficiency of the recursive intelligence system."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class EfficiencyScore:
    hypothesis_efficiency: float
    experiment_efficiency: float
    discovery_efficiency: float
    memory_utilization: float
    composite_score: float
    grade: str  # A/B/C/D/F

    def to_dict(self) -> dict:
        return self.__dict__.copy()


_W_HYP  = 0.25
_W_EXP  = 0.30
_W_DISC = 0.25
_W_MEM  = 0.20


def score(metrics: dict) -> EfficiencyScore:
    h = metrics.get("hypothesis_efficiency", 0.5)
    e = metrics.get("experiment_efficiency", 0.5)
    d = metrics.get("discovery_efficiency", 0.5)
    m = metrics.get("memory_utilization", 0.5)

    composite = round(_W_HYP * h + _W_EXP * e + _W_DISC * d + _W_MEM * m, 3)

    if composite >= 0.85:
        grade = "A"
    elif composite >= 0.70:
        grade = "B"
    elif composite >= 0.55:
        grade = "C"
    elif composite >= 0.40:
        grade = "D"
    else:
        grade = "F"

    return EfficiencyScore(
        hypothesis_efficiency=round(h, 3),
        experiment_efficiency=round(e, 3),
        discovery_efficiency=round(d, 3),
        memory_utilization=round(m, 3),
        composite_score=composite,
        grade=grade,
    )
