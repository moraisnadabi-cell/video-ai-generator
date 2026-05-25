"""Builds optimization pathway graphs from discovery records."""
from __future__ import annotations
from app.services.research.research_graph_engine import ResearchGraph, create_graph


def build_pathway_graph(discoveries: list[dict], domain: str) -> ResearchGraph:
    g = create_graph(domain)
    type_nodes: dict[str, str] = {}

    for d in discoveries:
        dtype = d.get("discovery_type", "unknown")
        impact = d.get("impact_score", 0.5)
        novelty = d.get("novelty_score", 0.5)
        desc = d.get("description", "")[:80]

        n = g.add_node(
            node_type="discovery",
            label=desc,
            score=impact,
            depth=0,
            payload={"discovery_type": dtype, "novelty": novelty},
        )

        if dtype not in type_nodes:
            anchor = g.add_node("finding", f"TYPE: {dtype}", score=0.5, depth=0)
            type_nodes[dtype] = anchor.node_id

        g.add_edge(
            source_id=type_nodes[dtype],
            target_id=n.node_id,
            edge_type="supports",
            weight=impact,
            confidence=novelty,
        )

    return g
