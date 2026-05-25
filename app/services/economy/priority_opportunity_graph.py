"""
Priority Opportunity Graph — Phase 16.
Builds a weighted directed graph of strategic opportunities,
computes priority scores via graph centrality, and finds
highest-value opportunity paths for cognitive resource investment.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class OpportunityNode:
    node_id:     str
    label:       str
    score:       float
    category:    str
    dependencies: List[str]   # node_ids this depends on

    def to_dict(self) -> Dict[str, Any]:
        return {"node_id": self.node_id, "label": self.label,
                "score": round(self.score, 3), "category": self.category,
                "dependencies": self.dependencies}


@dataclass
class OpportunityPath:
    path_id:      str
    nodes:        List[str]
    cumulative_score: float
    bottleneck:   Optional[str]
    explanation:  str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path_id":          self.path_id,
            "nodes":            self.nodes,
            "cumulative_score": round(self.cumulative_score, 3),
            "bottleneck":       self.bottleneck,
            "explanation":      self.explanation,
        }


@dataclass
class OpportunityGraphResult:
    graph_id:      str
    nodes:         List[OpportunityNode]
    top_paths:     List[OpportunityPath]
    root_nodes:    List[str]
    leaf_nodes:    List[str]
    centrality:    Dict[str, float]
    best_node:     Optional[str]
    explanation:   str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "graph_id":   self.graph_id,
            "nodes":      [n.to_dict() for n in self.nodes],
            "top_paths":  [p.to_dict() for p in self.top_paths],
            "root_nodes": self.root_nodes,
            "leaf_nodes": self.leaf_nodes,
            "centrality": {k: round(v, 3) for k, v in self.centrality.items()},
            "best_node":  self.best_node,
            "explanation": self.explanation,
        }


def _compute_centrality(nodes: List[OpportunityNode]) -> Dict[str, float]:
    """Simple in-degree centrality — how many nodes depend on this one."""
    centrality = {n.node_id: 0.0 for n in nodes}
    for n in nodes:
        for dep in n.dependencies:
            if dep in centrality:
                centrality[dep] += 1.0
    # Normalise
    max_c = max(centrality.values()) or 1.0
    return {k: round(v / max_c, 3) for k, v in centrality.items()}


def _find_paths(
    nodes: List[OpportunityNode],
    max_depth: int = 5,
) -> List[OpportunityPath]:
    node_map = {n.node_id: n for n in nodes}
    # Root nodes: not depended on by anyone
    depended = {dep for n in nodes for dep in n.dependencies}
    roots    = [n for n in nodes if n.node_id not in depended]

    paths: List[OpportunityPath] = []

    def dfs(nid: str, visited: List[str], score: float, depth: int) -> None:
        if depth > max_depth:
            return
        node = node_map.get(nid)
        if not node:
            return
        path_nodes = visited + [nid]
        cum_score  = score + node.score
        bottleneck = min(path_nodes, key=lambda x: node_map.get(x, node).score) if len(path_nodes) > 1 else None
        paths.append(OpportunityPath(
            path_id=f"pth_{uuid.uuid4().hex[:6]}",
            nodes=path_nodes,
            cumulative_score=cum_score,
            bottleneck=bottleneck,
            explanation=f"Path depth {depth}: {' → '.join(path_nodes)} (score={cum_score:.2f})",
        ))
        for dep in node.dependencies:
            if dep not in visited:
                dfs(dep, path_nodes, cum_score, depth + 1)

    for root in roots:
        dfs(root.node_id, [], 0.0, 1)

    return sorted(paths, key=lambda p: -p.cumulative_score)[:5]


def build(
    opportunities: List[Dict[str, Any]],
    context:       Optional[Dict[str, Any]] = None,
) -> OpportunityGraphResult:
    """
    opportunities: list of dicts with node_id, label, score, category, dependencies
    """
    nodes = [
        OpportunityNode(
            node_id=o.get("node_id", f"opp_{uuid.uuid4().hex[:6]}"),
            label=o.get("label", "unknown"),
            score=float(o.get("score", 0.5)),
            category=o.get("category", "general"),
            dependencies=o.get("dependencies", []),
        )
        for o in opportunities
    ]

    centrality = _compute_centrality(nodes)
    depended   = {dep for n in nodes for dep in n.dependencies}
    all_ids    = {n.node_id for n in nodes}
    root_nodes = [n.node_id for n in nodes if n.node_id not in depended]
    leaf_nodes = [n.node_id for n in nodes if not n.dependencies]
    top_paths  = _find_paths(nodes)
    best       = max(nodes, key=lambda n: n.score + centrality.get(n.node_id, 0) * 0.3).node_id if nodes else None

    return OpportunityGraphResult(
        graph_id=f"og_{uuid.uuid4().hex[:10]}",
        nodes=nodes,
        top_paths=top_paths,
        root_nodes=root_nodes,
        leaf_nodes=leaf_nodes,
        centrality=centrality,
        best_node=best,
        explanation=(f"Graph with {len(nodes)} node(s). "
                     f"{len(top_paths)} top path(s) identified. Best node: {best}."),
    )
