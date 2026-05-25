"""Detects recurring causal patterns across historical experiments."""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter


@dataclass
class CausalPattern:
    pattern_id: str
    cause: str
    effect: str
    frequency: int
    avg_confidence: float
    avg_effect_size: float
    test_types: list[str]

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class PatternReport:
    total_patterns: int
    dominant_cause: str | None
    patterns: list[CausalPattern]

    def to_dict(self) -> dict:
        return {
            "total_patterns": self.total_patterns,
            "dominant_cause": self.dominant_cause,
            "patterns": [p.to_dict() for p in self.patterns],
        }


import uuid


def detect(causal_records: list[dict]) -> PatternReport:
    """
    causal_records: list of dicts with keys: cause, effect, confidence, effect_size, test_type
    """
    grouped: dict[tuple, list[dict]] = {}
    for r in causal_records:
        key = (r.get("cause", "unknown"), r.get("effect", "unknown"))
        grouped.setdefault(key, []).append(r)

    patterns: list[CausalPattern] = []
    for (cause, effect), records in grouped.items():
        confs = [r.get("confidence", 0.5) for r in records]
        sizes = [r.get("effect_size", 0.0) for r in records]
        types = list({r.get("test_type", "unknown") for r in records})
        patterns.append(
            CausalPattern(
                pattern_id=str(uuid.uuid4()),
                cause=cause,
                effect=effect,
                frequency=len(records),
                avg_confidence=round(sum(confs) / len(confs), 3),
                avg_effect_size=round(sum(sizes) / len(sizes), 3),
                test_types=types,
            )
        )

    patterns.sort(key=lambda p: (p.frequency, p.avg_confidence), reverse=True)
    dominant = patterns[0].cause if patterns else None
    return PatternReport(total_patterns=len(patterns), dominant_cause=dominant, patterns=patterns)
