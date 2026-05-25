"""Recursively refines causal relationships through iterative test cycles."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from app.services.research.causal_testing_engine import run_test
from app.services.research.causal_confidence_engine import compute as compute_confidence

_MAX_REFINEMENT_CYCLES = 4
_CONVERGENCE_THRESHOLD = 0.85


@dataclass
class RefinementCycle:
    cycle: int
    test_id: str
    confidence: float
    falsified: bool
    delta: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RefinementResult:
    hypothesis_id: str
    cause: str
    effect: str
    final_confidence: float
    cycles_run: int
    converged: bool
    history: list[RefinementCycle]

    def to_dict(self) -> dict:
        return {
            "hypothesis_id": self.hypothesis_id,
            "cause": self.cause,
            "effect": self.effect,
            "final_confidence": self.final_confidence,
            "cycles_run": self.cycles_run,
            "converged": self.converged,
            "history": [h.to_dict() for h in self.history],
        }


def refine(
    hypothesis_id: str,
    cause: str,
    effect: str,
    max_cycles: int = _MAX_REFINEMENT_CYCLES,
) -> RefinementResult:
    history: list[RefinementCycle] = []
    test_types = ["correlation", "ablation", "counterfactual", "rct"]
    prev_conf = 0.5

    for cycle_num in range(max_cycles):
        ttype = test_types[cycle_num % len(test_types)]
        result = run_test(hypothesis_id, cause, effect, test_type=ttype)
        delta = round(result.confidence - prev_conf, 3)
        history.append(
            RefinementCycle(
                cycle=cycle_num,
                test_id=result.test_id,
                confidence=result.confidence,
                falsified=result.falsified,
                delta=delta,
            )
        )
        prev_conf = result.confidence
        if result.confidence >= _CONVERGENCE_THRESHOLD:
            break

    final_conf = history[-1].confidence if history else 0.0
    converged  = final_conf >= _CONVERGENCE_THRESHOLD

    score = compute_confidence(hypothesis_id, [h.__dict__ for h in history])
    return RefinementResult(
        hypothesis_id=hypothesis_id,
        cause=cause,
        effect=effect,
        final_confidence=score.combined_confidence,
        cycles_run=len(history),
        converged=converged,
        history=history,
    )
