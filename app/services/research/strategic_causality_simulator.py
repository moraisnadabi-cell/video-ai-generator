"""Simulates causal chains in strategic scenarios to predict outcomes."""
from __future__ import annotations
import uuid
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class CausalSimScenario:
    scenario_id: str
    name: str
    initial_conditions: dict
    propagation_steps: list[dict]
    final_confidence: float
    predicted_effect: str
    risk_level: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class CausalSimReport:
    simulation_id: str
    total_scenarios: int
    high_risk_count: int
    scenarios: list[CausalSimScenario]
    created_at: str

    def to_dict(self) -> dict:
        return {
            "simulation_id": self.simulation_id,
            "total_scenarios": self.total_scenarios,
            "high_risk_count": self.high_risk_count,
            "scenarios": [s.to_dict() for s in self.scenarios],
            "created_at": self.created_at,
        }


_SCENARIOS = [
    ("Baseline Causal Chain", {"load": 1.0, "latency": 50}, "performance_gain"),
    ("Stress Cascade", {"load": 3.0, "latency": 200}, "degradation"),
    ("Recovery Path", {"load": 0.5, "latency": 30}, "stability"),
]


def run(hypothesis_id: str, cause: str, effect: str) -> CausalSimReport:
    scenarios: list[CausalSimScenario] = []
    for name, conditions, predicted in _SCENARIOS:
        steps = []
        conf = round(random.uniform(0.40, 0.90), 3)
        for step_n in range(3):
            conf = round(max(0.10, conf + random.uniform(-0.05, 0.05)), 3)
            steps.append({"step": step_n, "confidence": conf, "cause": cause, "effect": effect})

        risk = "high" if conf < 0.55 else ("medium" if conf < 0.75 else "low")
        scenarios.append(
            CausalSimScenario(
                scenario_id=str(uuid.uuid4()),
                name=name,
                initial_conditions=conditions,
                propagation_steps=steps,
                final_confidence=conf,
                predicted_effect=predicted,
                risk_level=risk,
            )
        )

    high_risk = sum(1 for s in scenarios if s.risk_level == "high")
    return CausalSimReport(
        simulation_id=str(uuid.uuid4()),
        total_scenarios=len(scenarios),
        high_risk_count=high_risk,
        scenarios=scenarios,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
