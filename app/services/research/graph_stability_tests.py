"""Tests research graph stability under expansion and modification."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from app.services.research.research_graph_engine import create_graph, build_from_hypotheses
from app.services.research.recursive_graph_expander import expand, expansion_stats
from app.services.research.graph_observability_engine import observe


@dataclass
class GraphStabilityResult:
    test_name: str
    nodes_before: int
    nodes_after: int
    edges_after: int
    density: float
    orphan_nodes: int
    stable: bool

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class GraphStabilityReport:
    report_id: str
    tests_run: int
    all_stable: bool
    results: list[GraphStabilityResult]
    created_at: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "tests_run": self.tests_run,
            "all_stable": self.all_stable,
            "created_at": self.created_at,
            "results": [r.to_dict() for r in self.results],
        }


def run() -> GraphStabilityReport:
    results: list[GraphStabilityResult] = []

    for test_name, hypothesis_count in [("small_graph", 5), ("medium_graph", 20), ("large_graph", 50)]:
        hypotheses = [
            {
                "hypothesis_id": str(uuid.uuid4()),
                "parent_id": None,
                "statement": f"Hypothesis {i}",
                "confidence": 0.60,
                "rank_score": 0.65,
                "generation": i % 4,
            }
            for i in range(hypothesis_count)
        ]
        for i in range(1, hypothesis_count):
            hypotheses[i]["parent_id"] = hypotheses[i - 1]["hypothesis_id"]

        g = build_from_hypotheses(hypotheses, "stability_test")
        before = len(g.nodes)
        g = expand(g)
        obs = observe(g)
        stable = obs.orphan_nodes <= int(obs.node_count * 0.20)

        results.append(
            GraphStabilityResult(
                test_name=test_name,
                nodes_before=before,
                nodes_after=obs.node_count,
                edges_after=obs.edge_count,
                density=obs.density,
                orphan_nodes=obs.orphan_nodes,
                stable=stable,
            )
        )

    all_stable = all(r.stable for r in results)
    return GraphStabilityReport(
        report_id=str(uuid.uuid4()),
        tests_run=len(results),
        all_stable=all_stable,
        results=results,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
