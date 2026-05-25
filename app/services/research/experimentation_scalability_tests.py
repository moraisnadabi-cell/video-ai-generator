"""Tests experimentation system scalability under increasing load."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from app.services.research.experimentation_orchestrator import plan_campaign


@dataclass
class ScalabilityTierResult:
    tier: str
    campaign_count: int
    total_slots: int
    planning_ok: bool
    avg_slots_per_campaign: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class ScalabilityReport:
    report_id: str
    tiers: list[ScalabilityTierResult]
    max_tier_passed: str
    created_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "max_tier_passed": self.max_tier_passed,
            "created_at": self.created_at,
            "tiers": [t.to_dict() for t in self.tiers],
        }


_TIERS = [("small", 3), ("medium", 10), ("large", 25), ("xlarge", 50)]


def run() -> ScalabilityReport:
    tiers: list[ScalabilityTierResult] = []
    max_passed = "none"

    for tier_name, count in _TIERS:
        total_slots = 0
        ok = True
        for _ in range(count):
            try:
                plan = plan_campaign(
                    hypothesis_id=str(uuid.uuid4()),
                    hypothesis_statement=f"Scalability test at {tier_name}",
                    strategy="parallel",
                    variables=[{"name": "v1"}, {"name": "v2"}],
                    priority=0.60,
                )
                total_slots += len(plan.experiment_slots)
            except Exception:
                ok = False
                break

        avg_slots = round(total_slots / max(1, count), 2)
        tiers.append(
            ScalabilityTierResult(
                tier=tier_name,
                campaign_count=count,
                total_slots=total_slots,
                planning_ok=ok,
                avg_slots_per_campaign=avg_slots,
            )
        )
        if ok:
            max_passed = tier_name

    return ScalabilityReport(
        report_id=str(uuid.uuid4()),
        tiers=tiers,
        max_tier_passed=max_passed,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
