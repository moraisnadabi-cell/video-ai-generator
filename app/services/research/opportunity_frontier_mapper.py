"""Maps opportunities onto the research frontier for prioritized exploration."""
from __future__ import annotations
import uuid
from dataclasses import dataclass


@dataclass
class MappedOpportunity:
    mapping_id: str
    opportunity_id: str
    frontier_point: str
    alignment_score: float
    expected_yield: float
    recommended_generation: int

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class FrontierMappingReport:
    total_mapped: int
    avg_alignment: float
    mappings: list[MappedOpportunity]

    def to_dict(self) -> dict:
        return {
            "total_mapped": self.total_mapped,
            "avg_alignment": self.avg_alignment,
            "mappings": [m.to_dict() for m in self.mappings],
        }


_FRONTIER_LABELS = [
    "meta-learning optimization",
    "cross-domain causal transfer",
    "adversarial stress-testing",
    "emergent behavior detection",
    "zero-shot extrapolation",
]


def map_opportunities(opportunities: list[dict]) -> FrontierMappingReport:
    mappings: list[MappedOpportunity] = []
    for i, opp in enumerate(opportunities):
        fp = _FRONTIER_LABELS[i % len(_FRONTIER_LABELS)]
        impact = opp.get("estimated_impact", 0.5)
        priority = opp.get("priority_score", 0.5)
        alignment = round((impact + priority) / 2, 3)
        yield_ = round(alignment * 0.90, 3)
        gen = max(1, int((1 - alignment) * 4))
        mappings.append(
            MappedOpportunity(
                mapping_id=str(uuid.uuid4()),
                opportunity_id=opp.get("opportunity_id", str(uuid.uuid4())),
                frontier_point=fp,
                alignment_score=alignment,
                expected_yield=yield_,
                recommended_generation=gen,
            )
        )

    avg = round(sum(m.alignment_score for m in mappings) / max(1, len(mappings)), 3)
    return FrontierMappingReport(total_mapped=len(mappings), avg_alignment=avg, mappings=mappings)
