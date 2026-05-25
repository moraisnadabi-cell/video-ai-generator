"""Provides observability metrics for research graphs."""
from __future__ import annotations
from dataclasses import dataclass
from app.services.research.research_graph_engine import ResearchGraph


@dataclass
class GraphObservabilityReport:
    graph_id: str
    node_count: int
    edge_count: int
    density: float
    avg_node_score: float
    orphan_nodes: int
    max_depth: int
    edge_type_distribution: dict

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def observe(graph: ResearchGraph) -> GraphObservabilityReport:
    n = len(graph.nodes)
    e = len(graph.edges)

    max_possible_edges = n * (n - 1)
    density = round(e / max_possible_edges, 4) if max_possible_edges > 0 else 0.0
    avg_score = round(sum(nd.score for nd in graph.nodes) / max(1, n), 3)

    connected_targets = {edge.target_id for edge in graph.edges}
    connected_sources = {edge.source_id for edge in graph.edges}
    connected_ids = connected_sources | connected_targets
    orphans = sum(1 for nd in graph.nodes if nd.node_id not in connected_ids)

    max_depth = max((nd.depth for nd in graph.nodes), default=0)

    edge_type_dist: dict[str, int] = {}
    for edge in graph.edges:
        edge_type_dist[edge.edge_type] = edge_type_dist.get(edge.edge_type, 0) + 1

    return GraphObservabilityReport(
        graph_id=graph.graph_id,
        node_count=n,
        edge_count=e,
        density=density,
        avg_node_score=avg_score,
        orphan_nodes=orphans,
        max_depth=max_depth,
        edge_type_distribution=edge_type_dist,
    )
