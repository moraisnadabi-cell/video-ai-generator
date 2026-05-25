"""Maps strategic knowledge across domains into a unified graph."""
from __future__ import annotations
from dataclasses import dataclass
from app.services.research.research_graph_engine import ResearchGraph, create_graph


@dataclass
class KnowledgeMapSummary:
    graph_id: str
    domain_count: int
    total_nodes: int
    total_edges: int
    cross_domain_edges: int

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def map_knowledge(domain_graphs: dict[str, ResearchGraph]) -> tuple[ResearchGraph, KnowledgeMapSummary]:
    unified = create_graph("multi_domain")
    domain_anchor_ids: dict[str, str] = {}
    cross_edges = 0

    for domain, g in domain_graphs.items():
        anchor = unified.add_node("finding", f"DOMAIN: {domain}", score=1.0, depth=0)
        domain_anchor_ids[domain] = anchor.node_id

        for n in g.nodes:
            nn = unified.add_node(n.node_type, n.label, score=n.score, depth=n.depth + 1, payload=n.payload)
            unified.add_edge(anchor.node_id, nn.node_id, "dependency", weight=n.score, confidence=0.8)

        for e in g.edges:
            unified.add_edge(e.source_id, e.target_id, e.edge_type, e.weight, e.confidence)

    domains = list(domain_anchor_ids.keys())
    for i in range(len(domains)):
        for j in range(i + 1, len(domains)):
            unified.add_edge(
                domain_anchor_ids[domains[i]],
                domain_anchor_ids[domains[j]],
                "supports",
                weight=0.5,
                confidence=0.4,
            )
            cross_edges += 1

    summary = KnowledgeMapSummary(
        graph_id=unified.graph_id,
        domain_count=len(domain_graphs),
        total_nodes=len(unified.nodes),
        total_edges=len(unified.edges),
        cross_domain_edges=cross_edges,
    )
    return unified, summary
