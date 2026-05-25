"""Adds temporal dimension to research graphs — tracks node evolution over time."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from app.services.research.research_graph_engine import ResearchGraph


@dataclass
class TemporalSnapshot:
    snapshot_id: str
    graph_id: str
    timestamp: str
    node_count: int
    edge_count: int
    avg_score: float
    delta_nodes: int
    delta_edges: int

    def to_dict(self) -> dict:
        return self.__dict__.copy()


import uuid


class TemporalGraphTracker:
    def __init__(self) -> None:
        self._snapshots: dict[str, list[TemporalSnapshot]] = {}

    def snapshot(self, graph: ResearchGraph) -> TemporalSnapshot:
        prev = self._snapshots.get(graph.graph_id, [])
        prev_nodes = prev[-1].node_count if prev else 0
        prev_edges = prev[-1].edge_count if prev else 0
        avg_score = (
            round(sum(n.score for n in graph.nodes) / len(graph.nodes), 3)
            if graph.nodes else 0.0
        )
        snap = TemporalSnapshot(
            snapshot_id=str(uuid.uuid4()),
            graph_id=graph.graph_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            node_count=len(graph.nodes),
            edge_count=len(graph.edges),
            avg_score=avg_score,
            delta_nodes=len(graph.nodes) - prev_nodes,
            delta_edges=len(graph.edges) - prev_edges,
        )
        self._snapshots.setdefault(graph.graph_id, []).append(snap)
        return snap

    def history(self, graph_id: str) -> list[dict]:
        return [s.to_dict() for s in self._snapshots.get(graph_id, [])]


_tracker = TemporalGraphTracker()


def get_tracker() -> TemporalGraphTracker:
    return _tracker
