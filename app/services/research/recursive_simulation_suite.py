"""Full recursive research simulation suite."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from app.services.research.recursive_optimization_engine import run as run_optimization
from app.services.research.strategic_causality_simulator import run as run_causal_sim
from app.services.research.recursive_exploration_manager import run_exploration


@dataclass
class RecursiveSimReport:
    simulation_id: str
    optimization_result: dict
    causal_simulation: dict
    exploration_session: dict
    summary: dict
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def run(domain: str = "intelligence", initial_score: float = 0.50) -> RecursiveSimReport:
    opt = run_optimization(initial_score=initial_score, hypothesis_count=12)
    causal = run_causal_sim(
        hypothesis_id=str(uuid.uuid4()),
        cause="recursive_depth_increase",
        effect="strategy_score_improvement",
    )
    exploration = run_exploration(domain=domain, hypotheses=[], experiments=[], max_cycles=3)

    summary = {
        "optimization_converged": opt.target_reached,
        "optimization_generations": opt.generations_run,
        "causal_high_risk_scenarios": causal.high_risk_count,
        "exploration_cycles": len(exploration.cycles),
        "exploration_converged": exploration.cycles[-1].converged if exploration.cycles else False,
    }

    return RecursiveSimReport(
        simulation_id=str(uuid.uuid4()),
        optimization_result=opt.to_dict(),
        causal_simulation=causal.to_dict(),
        exploration_session=exploration.to_dict(),
        summary=summary,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
