"""Stress-tests the distributed research infrastructure."""
from __future__ import annotations
import uuid
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from app.services.research.distributed_experiment_runner import run_experiment


@dataclass
class StressTestResult:
    test_id: str
    scenario: str
    experiments_run: int
    success_count: int
    failure_count: int
    rollback_count: int
    avg_duration_ms: float
    throughput: float
    passed: bool

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class DistributedStressReport:
    report_id: str
    total_scenarios: int
    all_passed: bool
    results: list[StressTestResult]
    created_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "total_scenarios": self.total_scenarios,
            "all_passed": self.all_passed,
            "created_at": self.created_at,
            "results": [r.to_dict() for r in self.results],
        }


_SCENARIOS = [
    ("low_load",    5),
    ("medium_load", 15),
    ("high_load",   30),
]


def run() -> DistributedStressReport:
    results: list[StressTestResult] = []
    campaign_id = str(uuid.uuid4())
    hypothesis_id = str(uuid.uuid4())

    for scenario, count in _SCENARIOS:
        experiment_results = [
            run_experiment(
                experiment_id=str(uuid.uuid4()),
                campaign_id=campaign_id,
                hypothesis_id=hypothesis_id,
                variables={"scenario": scenario},
                conditions={"load_level": count},
            )
            for _ in range(count)
        ]
        outcomes = [e.outcome for e in experiment_results]
        durations = [e.duration_ms for e in experiment_results]
        success = outcomes.count("success")
        failure = outcomes.count("failure") + outcomes.count("inconclusive")
        rollbacks = outcomes.count("rollback")
        avg_dur = round(sum(durations) / len(durations), 2)
        throughput = round(count / (avg_dur / 1000), 2)
        passed = success / count >= 0.50

        results.append(
            StressTestResult(
                test_id=str(uuid.uuid4()),
                scenario=scenario,
                experiments_run=count,
                success_count=success,
                failure_count=failure,
                rollback_count=rollbacks,
                avg_duration_ms=avg_dur,
                throughput=throughput,
                passed=passed,
            )
        )

    all_passed = all(r.passed for r in results)
    return DistributedStressReport(
        report_id=str(uuid.uuid4()),
        total_scenarios=len(results),
        all_passed=all_passed,
        results=results,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
