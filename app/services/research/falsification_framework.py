"""Attempts to falsify hypotheses through adversarial test design."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from app.services.research.causal_testing_engine import run_test, CausalTestResult


@dataclass
class FalsificationAttempt:
    attempt_id: str
    hypothesis_id: str
    strategy: str       # null_hypothesis/adversarial_variable/boundary_condition
    test_result: dict
    falsified: bool
    severity: float
    verdict: str        # refuted/weakened/survived

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def attempt_falsification(
    hypothesis_id: str,
    statement: str,
    cause: str,
    effect: str,
) -> list[FalsificationAttempt]:
    strategies = [
        ("null_hypothesis",       "correlation"),
        ("adversarial_variable",  "ablation"),
        ("boundary_condition",    "counterfactual"),
    ]
    attempts: list[FalsificationAttempt] = []
    for strategy, test_type in strategies:
        result = run_test(hypothesis_id, cause, effect, test_type=test_type)
        if result.falsified:
            verdict = "refuted"
            severity = 0.85
        elif result.p_value >= 0.08:
            verdict = "weakened"
            severity = 0.45
        else:
            verdict = "survived"
            severity = 0.10

        attempts.append(
            FalsificationAttempt(
                attempt_id=str(uuid.uuid4()),
                hypothesis_id=hypothesis_id,
                strategy=strategy,
                test_result=result.to_dict(),
                falsified=result.falsified,
                severity=severity,
                verdict=verdict,
            )
        )
    return attempts
