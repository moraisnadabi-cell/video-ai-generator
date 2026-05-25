"""Orchestrates the lifecycle of experiment campaigns."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class CampaignPlan:
    campaign_id: str
    hypothesis_id: str
    name: str
    strategy: str
    experiment_slots: list[dict]
    priority: float
    estimated_duration_ms: float
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def plan_campaign(
    hypothesis_id: str,
    hypothesis_statement: str,
    strategy: str = "sequential",
    variables: list[dict] | None = None,
    priority: float = 0.50,
) -> CampaignPlan:
    variables = variables or [
        {"name": "control", "value": "baseline"},
        {"name": "variant_a", "value": "treatment_1"},
    ]
    slots: list[dict] = []
    for i, var in enumerate(variables):
        slots.append(
            {
                "slot_index": i,
                "experiment_id": str(uuid.uuid4()),
                "variable": var,
                "conditions": {"hypothesis_id": hypothesis_id, "slot": i},
                "status": "pending",
            }
        )
    est_ms = len(slots) * 500.0 if strategy == "sequential" else 500.0
    return CampaignPlan(
        campaign_id=str(uuid.uuid4()),
        hypothesis_id=hypothesis_id,
        name=f"Campaign: {hypothesis_statement[:60]}",
        strategy=strategy,
        experiment_slots=slots,
        priority=priority,
        estimated_duration_ms=est_ms,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
