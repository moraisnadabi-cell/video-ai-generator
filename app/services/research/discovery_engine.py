"""Core discovery engine — surfaces novel findings from experimental data."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

_IMPACT_FLOOR   = 0.50
_NOVELTY_FLOOR  = 0.45


@dataclass
class Discovery:
    discovery_id: str
    discovery_type: str
    domain: str
    description: str
    impact_score: float
    novelty_score: float
    actionability: float
    evidence: list[dict]
    recommendations: list[str]
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def discover_from_experiments(
    experiments: list[dict],
    domain: str,
) -> list[Discovery]:
    discoveries: list[Discovery] = []
    success_exps = [e for e in experiments if e.get("outcome") == "success"]
    failure_exps = [e for e in experiments if e.get("outcome") == "failure"]

    if success_exps:
        avg_conf = sum(e.get("confidence", 0) for e in success_exps) / len(success_exps)
        if avg_conf >= _IMPACT_FLOOR:
            discoveries.append(
                Discovery(
                    discovery_id=str(uuid.uuid4()),
                    discovery_type="optimization",
                    domain=domain,
                    description=f"Successful pattern found in {len(success_exps)} experiments with avg confidence {avg_conf:.2f}.",
                    impact_score=round(avg_conf, 3),
                    novelty_score=round(min(1.0, avg_conf * 1.1), 3),
                    actionability=0.85,
                    evidence=[{"experiment_id": e.get("experiment_id"), "confidence": e.get("confidence")} for e in success_exps[:5]],
                    recommendations=["Scale successful conditions", "Replicate in adjacent domains"],
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            )

    if failure_exps:
        discoveries.append(
            Discovery(
                discovery_id=str(uuid.uuid4()),
                discovery_type="blindspot",
                domain=domain,
                description=f"Recurring failure in {len(failure_exps)} experiments — potential blindspot detected.",
                impact_score=round(len(failure_exps) / max(1, len(experiments)), 3),
                novelty_score=0.70,
                actionability=0.60,
                evidence=[{"experiment_id": e.get("experiment_id"), "outcome": e.get("outcome")} for e in failure_exps[:5]],
                recommendations=["Investigate root cause", "Add safety guardrail"],
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        )

    return discoveries
