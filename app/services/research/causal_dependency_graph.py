"""Builds a causal dependency sub-graph from causal test records."""
from __future__ import annotations
from app.services.research.research_graph_engine import ResearchGraph, create_graph


def build_causal_graph(causal_records: list[dict], domain: str) -> ResearchGraph:
    g = create_graph(domain)
    cause_nodes: dict[str, str] = {}
    effect_nodes: dict[str, str] = {}

    for r in causal_records:
        cause = r.get("cause", "unknown")
        effect = r.get("effect", "unknown")
        conf = r.get("confidence", 0.5)
        size = r.get("effect_size", 0.0)

        if cause not in cause_nodes:
            n = g.add_node("finding", f"CAUSE: {cause[:60]}", score=conf, depth=0)
            cause_nodes[cause] = n.node_id

        if effect not in effect_nodes:
            n = g.add_node("finding", f"EFFECT: {effect[:60]}", score=size, depth=1)
            effect_nodes[effect] = n.node_id

        g.add_edge(
            source_id=cause_nodes[cause],
            target_id=effect_nodes[effect],
            edge_type="causal",
            weight=size if size > 0 else 0.5,
            confidence=conf,
        )

    return g
