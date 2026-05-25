"""Analyses hypothesis corpus quality and distribution metrics."""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter


@dataclass
class HypothesisAnalyticsReport:
    total: int
    by_domain: dict
    by_status: dict
    by_generation: dict
    avg_confidence: float
    avg_novelty: float
    avg_strategic_value: float
    top_domains: list[str]

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def analyse(hypotheses: list[dict]) -> HypothesisAnalyticsReport:
    if not hypotheses:
        return HypothesisAnalyticsReport(
            total=0, by_domain={}, by_status={}, by_generation={},
            avg_confidence=0.0, avg_novelty=0.0, avg_strategic_value=0.0, top_domains=[],
        )

    by_domain = Counter(h.get("domain", "unknown") for h in hypotheses)
    by_status = Counter(h.get("status", "pending") for h in hypotheses)
    by_generation = Counter(str(h.get("generation", 0)) for h in hypotheses)
    n = len(hypotheses)

    avg_conf = round(sum(h.get("confidence", 0.5) for h in hypotheses) / n, 3)
    avg_nov  = round(sum(h.get("novelty", 0.5) for h in hypotheses) / n, 3)
    avg_sv   = round(sum(h.get("strategic_value", 0.5) for h in hypotheses) / n, 3)
    top_domains = [d for d, _ in by_domain.most_common(3)]

    return HypothesisAnalyticsReport(
        total=n,
        by_domain=dict(by_domain),
        by_status=dict(by_status),
        by_generation=dict(by_generation),
        avg_confidence=avg_conf,
        avg_novelty=avg_nov,
        avg_strategic_value=avg_sv,
        top_domains=top_domains,
    )
