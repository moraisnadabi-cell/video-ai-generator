"""Derives strategic inferences from confirmed hypotheses."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class StrategicInference:
    inference_id: str
    source_hypothesis_id: str
    inference_type: str  # implication/opportunity/risk/constraint
    statement: str
    confidence: float
    actionability: float
    priority: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class InferenceReport:
    total: int
    inferences: list[StrategicInference]
    top_priority: StrategicInference | None

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "top_priority": self.top_priority.to_dict() if self.top_priority else None,
            "inferences": [i.to_dict() for i in self.inferences],
        }


import uuid

_INFERENCE_RULES = [
    ("implication", 0.85, 0.70),
    ("opportunity", 0.75, 0.90),
    ("risk", 0.65, 0.55),
    ("constraint", 0.60, 0.40),
]


def infer(hypothesis_id: str, statement: str, confidence: float) -> InferenceReport:
    inferences: list[StrategicInference] = []
    for itype, conf_mult, act in _INFERENCE_RULES:
        c = round(confidence * conf_mult, 3)
        if c < 0.30:
            continue
        priority = round((c + act) / 2, 3)
        inferences.append(
            StrategicInference(
                inference_id=str(uuid.uuid4()),
                source_hypothesis_id=hypothesis_id,
                inference_type=itype,
                statement=f"[{itype.upper()}] Based on: {statement[:80]}...",
                confidence=c,
                actionability=act,
                priority=priority,
            )
        )
    inferences.sort(key=lambda x: x.priority, reverse=True)
    return InferenceReport(
        total=len(inferences),
        inferences=inferences,
        top_priority=inferences[0] if inferences else None,
    )
