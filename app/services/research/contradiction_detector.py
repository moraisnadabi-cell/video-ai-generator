"""Detects logical contradictions between hypotheses and causal test results."""
from __future__ import annotations
import uuid
from dataclasses import dataclass


@dataclass
class Contradiction:
    contradiction_id: str
    hypothesis_id_a: str
    hypothesis_id_b: str
    contradiction_type: str  # direct_conflict/causal_inversion/domain_overlap
    description: str
    severity: float
    resolution_hint: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class ContradictionReport:
    total: int
    critical_count: int
    contradictions: list[Contradiction]

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "critical_count": self.critical_count,
            "contradictions": [c.to_dict() for c in self.contradictions],
        }


def detect(hypotheses: list[dict], causal_tests: list[dict]) -> ContradictionReport:
    contradictions: list[Contradiction] = []

    confirmed = [h for h in hypotheses if h.get("status") == "confirmed"]
    refuted   = [h for h in hypotheses if h.get("status") == "refuted"]

    for c in confirmed:
        for r in refuted:
            if c.get("domain") == r.get("domain"):
                contradictions.append(
                    Contradiction(
                        contradiction_id=str(uuid.uuid4()),
                        hypothesis_id_a=c.get("hypothesis_id", ""),
                        hypothesis_id_b=r.get("hypothesis_id", ""),
                        contradiction_type="direct_conflict",
                        description=(
                            f"Confirmed hypothesis conflicts with refuted one in domain '{c.get('domain')}'."
                        ),
                        severity=0.70,
                        resolution_hint="Re-evaluate shared domain conditions.",
                    )
                )

    falsified_tests = [t for t in causal_tests if t.get("falsified")]
    for t in falsified_tests:
        hid = t.get("hypothesis_id", "")
        matched = [h for h in confirmed if h.get("hypothesis_id") == hid]
        for h in matched:
            contradictions.append(
                Contradiction(
                    contradiction_id=str(uuid.uuid4()),
                    hypothesis_id_a=hid,
                    hypothesis_id_b="causal_test:" + t.get("test_id", ""),
                    contradiction_type="causal_inversion",
                    description=f"Causal test falsified confirmed hypothesis {hid[:8]}.",
                    severity=0.85,
                    resolution_hint="Re-run with wider variable space.",
                )
            )

    critical = sum(1 for c in contradictions if c.severity >= 0.75)
    return ContradictionReport(total=len(contradictions), critical_count=critical, contradictions=contradictions)
