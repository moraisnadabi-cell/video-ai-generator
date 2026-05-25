"""Core research graph engine — builds and queries node/edge graphs."""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class GraphNode:
    node_id: str
    graph_id: str
    node_type: str
    label: str
    domain: str
    score: float
    depth: int
    payload: dict

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class GraphEdge:
    edge_id: str
    graph_id: str
    source_id: str
    target_id: str
    edge_type: str
    weight: float
    confidence: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class ResearchGraph:
    graph_id: str
    domain: str
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def add_node(self, node_type: str, label: str, score: float = 0.5, depth: int = 0, payload: dict | None = None) -> GraphNode:
        n = GraphNode(
            node_id=str(uuid.uuid4()),
            graph_id=self.graph_id,
            node_type=node_type,
            label=label,
            domain=self.domain,
            score=score,
            depth=depth,
            payload=payload or {},
        )
        self.nodes.append(n)
        return n

    def add_edge(self, source_id: str, target_id: str, edge_type: str, weight: float = 1.0, confidence: float = 0.5) -> GraphEdge:
        e = GraphEdge(
            edge_id=str(uuid.uuid4()),
            graph_id=self.graph_id,
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            weight=weight,
            confidence=confidence,
        )
        self.edges.append(e)
        return e

    def to_dict(self) -> dict:
        return {
            "graph_id": self.graph_id,
            "domain": self.domain,
            "created_at": self.created_at,
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }


def create_graph(domain: str) -> ResearchGraph:
    return ResearchGraph(graph_id=str(uuid.uuid4()), domain=domain)


def build_from_hypotheses(hypotheses: list[dict], domain: str) -> ResearchGraph:
    g = create_graph(domain)
    node_map: dict[str, GraphNode] = {}
    for h in hypotheses:
        n = g.add_node(
            node_type="hypothesis",
            label=h.get("statement", "")[:80],
            score=h.get("rank_score", 0.5),
            depth=h.get("generation", 0),
            payload={"hypothesis_id": h.get("hypothesis_id")},
        )
        node_map[h.get("hypothesis_id", "")] = n

    for h in hypotheses:
        pid = h.get("parent_id")
        if pid and pid in node_map and h.get("hypothesis_id") in node_map:
            g.add_edge(
                source_id=node_map[pid].node_id,
                target_id=node_map[h["hypothesis_id"]].node_id,
                edge_type="dependency",
                weight=h.get("confidence", 0.5),
                confidence=h.get("confidence", 0.5),
            )
    return g
