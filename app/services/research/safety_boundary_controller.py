"""Enforces safety boundaries for autonomous research operations."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

_CONFIDENCE_HARD_FLOOR = 0.10
_IMPACT_HARD_CAP = 0.98
_AUTONOMY_GENERATION_LIMIT = 8


@dataclass
class SafetyBoundaryStatus:
    report_id: str
    within_bounds: bool
    hard_stops: list[str]
    warnings: list[str]
    recommended_action: str
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def check(
    confidence: float,
    impact_score: float,
    current_generation: int,
    is_autonomous: bool,
) -> SafetyBoundaryStatus:
    hard_stops: list[str] = []
    warnings: list[str] = []

    if confidence < _CONFIDENCE_HARD_FLOOR:
        hard_stops.append(f"Confidence {confidence:.3f} below hard floor {_CONFIDENCE_HARD_FLOOR}.")
    if impact_score > _IMPACT_HARD_CAP:
        hard_stops.append(f"Impact score {impact_score:.3f} exceeds hard cap {_IMPACT_HARD_CAP}.")
    if is_autonomous and current_generation > _AUTONOMY_GENERATION_LIMIT:
        hard_stops.append(f"Autonomous generation {current_generation} exceeds limit {_AUTONOMY_GENERATION_LIMIT}.")

    if confidence < 0.25:
        warnings.append("Low confidence — consider human review.")
    if current_generation >= _AUTONOMY_GENERATION_LIMIT - 2:
        warnings.append("Approaching autonomy generation limit.")

    within_bounds = len(hard_stops) == 0
    if hard_stops:
        action = "HALT — safety boundary breached"
    elif warnings:
        action = "PROCEED with caution"
    else:
        action = "PROCEED"

    return SafetyBoundaryStatus(
        report_id=str(uuid.uuid4()),
        within_bounds=within_bounds,
        hard_stops=hard_stops,
        warnings=warnings,
        recommended_action=action,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
