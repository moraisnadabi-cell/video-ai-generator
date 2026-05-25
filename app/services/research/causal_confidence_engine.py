"""Aggregates and updates causal confidence from multiple test runs."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class CausalConfidenceScore:
    hypothesis_id: str
    combined_confidence: float
    test_count: int
    falsification_rate: float
    evidence_strength: str   # strong/moderate/weak/inconclusive

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def compute(hypothesis_id: str, test_results: list[dict]) -> CausalConfidenceScore:
    if not test_results:
        return CausalConfidenceScore(
            hypothesis_id=hypothesis_id,
            combined_confidence=0.0,
            test_count=0,
            falsification_rate=0.0,
            evidence_strength="inconclusive",
        )

    confs    = [t.get("confidence", 0.5) for t in test_results]
    falsified = [t for t in test_results if t.get("falsified", False)]
    n = len(test_results)
    combined = round(sum(confs) / n, 3)
    frate    = round(len(falsified) / n, 3)

    penalty = frate * 0.30
    adjusted = round(max(0.0, combined - penalty), 3)

    if adjusted >= 0.80 and frate <= 0.10:
        strength = "strong"
    elif adjusted >= 0.60 and frate <= 0.30:
        strength = "moderate"
    elif adjusted >= 0.40:
        strength = "weak"
    else:
        strength = "inconclusive"

    return CausalConfidenceScore(
        hypothesis_id=hypothesis_id,
        combined_confidence=adjusted,
        test_count=n,
        falsification_rate=frate,
        evidence_strength=strength,
    )
