"""Recursively expands research graphs by adding inferred nodes."""
from __future__ import annotations
from app.services.research.research_graph_engine import ResearchGraph, GraphNode

_EXPANSION_SCORE_FLOOR = 0.40
_MAX_EXPANSION_DEPTH   = 3


def expand(graph: ResearchGraph, max_depth: int = _MAX_EXPANSION_DEPTH) -> ResearchGraph:
    added = 0
    frontier = [n for n in graph.nodes if n.score >= _EXPANSION_SCORE_FLOOR and n.depth < max_depth]
    for node in frontier:
        new_score = round(node.score * 0.75, 3)
        if new_score < 0.20:
            continue
        child = graph.add_node(
            node_type="hypothesis",
            label=f"[INFERRED] {node.label[:60]}",
            score=new_score,
            depth=node.depth + 1,
            payload={"inferred_from": node.node_id},
        )
        graph.add_edge(
            source_id=node.node_id,
            target_id=child.node_id,
            edge_type="dependency",
            weight=new_score,
            confidence=new_score,
        )
        added += 1
    return graph


def expansion_stats(original_nodes: int, graph: ResearchGraph) -> dict:
    return {
        "original_nodes": original_nodes,
        "expanded_nodes": len(graph.nodes),
        "new_nodes_added": len(graph.nodes) - original_nodes,
        "total_edges": len(graph.edges),
    }
