"""Controls the overall strategic evolution of the research system."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from app.services.research.recursive_optimization_engine import run as run_optimization
from app.services.research.methodology_evolution_engine import get_evolution_engine
from app.services.research.intelligence_efficiency_scorer import score as efficiency_score


@dataclass
class EvolutionReport:
    report_id: str
    optimization_result: dict
    methodology_version: dict
    efficiency_score: dict
    next_actions: list[str]
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def run_evolution_cycle(
    initial_score: float = 0.50,
    hypothesis_count: int = 10,
    performance_feedback: float = 0.60,
    metrics: dict | None = None,
) -> EvolutionReport:
    metrics = metrics or {
        "hypothesis_efficiency": performance_feedback,
        "experiment_efficiency": performance_feedback * 0.95,
        "discovery_efficiency": performance_feedback * 0.90,
        "memory_utilization": performance_feedback * 0.85,
    }

    opt_result = run_optimization(initial_score=initial_score, hypothesis_count=hypothesis_count)
    evolution_engine = get_evolution_engine()
    new_methodology = evolution_engine.evolve(performance_feedback)
    eff = efficiency_score(metrics)

    next_actions: list[str] = []
    if eff.grade in ("D", "F"):
        next_actions.append("Urgent: improve hypothesis quality")
    if opt_result.target_reached:
        next_actions.append("Target efficiency reached — maintain current strategy")
    else:
        next_actions.append(f"Continue optimization — {opt_result.generations_run} more generations suggested")
    if new_methodology.generation >= 3:
        next_actions.append("Consider introducing cross-domain experiments")

    return EvolutionReport(
        report_id=str(uuid.uuid4()),
        optimization_result=opt_result.to_dict(),
        methodology_version=new_methodology.to_dict(),
        efficiency_score=eff.to_dict(),
        next_actions=next_actions,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
