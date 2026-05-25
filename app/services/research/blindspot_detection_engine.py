"""Detects cognitive and strategic blindspots in the hypothesis corpus."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from collections import Counter


@dataclass
class Blindspot:
    blindspot_id: str
    blindspot_type: str  # domain_gap/confidence_bias/novelty_gap/failure_cluster
    description: str
    severity: float
    affected_domains: list[str]
    recommendation: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class BlindspotReport:
    total: int
    critical_count: int
    blindspots: list[Blindspot]

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "critical_count": self.critical_count,
            "blindspots": [b.to_dict() for b in self.blindspots],
        }


def detect(
    hypotheses: list[dict],
    experiments: list[dict],
    target_domains: list[str] | None = None,
) -> BlindspotReport:
    blindspots: list[Blindspot] = []
    target_domains = target_domains or ["performance", "reliability", "cost", "intelligence"]

    present_domains = {h.get("domain", "unknown") for h in hypotheses}
    for d in target_domains:
        if d not in present_domains:
            blindspots.append(
                Blindspot(
                    blindspot_id=str(uuid.uuid4()),
                    blindspot_type="domain_gap",
                    description=f"No hypotheses found for domain '{d}'.",
                    severity=0.75,
                    affected_domains=[d],
                    recommendation=f"Generate hypotheses targeting '{d}' domain.",
                )
            )

    confidences = [h.get("confidence", 0.5) for h in hypotheses]
    if confidences:
        high_conf = sum(1 for c in confidences if c >= 0.80) / len(confidences)
        if high_conf >= 0.70:
            blindspots.append(
                Blindspot(
                    blindspot_id=str(uuid.uuid4()),
                    blindspot_type="confidence_bias",
                    description=f"{high_conf:.0%} of hypotheses have confidence ≥0.80 — potential overconfidence bias.",
                    severity=0.60,
                    affected_domains=list(present_domains),
                    recommendation="Introduce adversarial hypotheses and stress-test assumptions.",
                )
            )

    failure_domains = [e.get("hypothesis_id", "")[:8] for e in experiments if e.get("outcome") == "failure"]
    if len(failure_domains) >= 3:
        blindspots.append(
            Blindspot(
                blindspot_id=str(uuid.uuid4()),
                blindspot_type="failure_cluster",
                description=f"{len(failure_domains)} experiment failures detected — systematic failure pattern.",
                severity=0.80,
                affected_domains=list(present_domains),
                recommendation="Analyse failure root causes before proceeding with new campaigns.",
            )
        )

    critical = sum(1 for b in blindspots if b.severity >= 0.70)
    return BlindspotReport(total=len(blindspots), critical_count=critical, blindspots=blindspots)
