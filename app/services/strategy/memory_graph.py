"""
Strategic Memory Graph — pure relationship tracking engine.

Maintains a lightweight graph of connections between strategic patterns,
campaigns, trends, and outcomes. Enables learning from past initiatives
and avoiding repetitive strategic mistakes.

Design:
  - Pure function: no DB access
  - Node types: pattern, campaign, trend, outcome
  - Edge types: led_to, correlated_with, conflicts_with, amplifies
  - Confidence-weighted edges
  - Explainable relationship reasoning
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Valid node and edge types
NODE_TYPES = ["pattern", "campaign", "trend", "outcome", "initiative"]
EDGE_TYPES = ["led_to", "correlated_with", "conflicts_with", "amplifies", "precedes"]


@dataclass
class GraphNode:
    node_id: str
    node_type: str         # pattern | campaign | trend | outcome | initiative
    label: str
    attributes: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5
    frequency: int = 1     # how often this node was observed

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id":    self.node_id,
            "node_type":  self.node_type,
            "label":      self.label,
            "attributes": self.attributes,
            "confidence": round(self.confidence, 3),
            "frequency":  self.frequency,
        }


@dataclass
class GraphEdge:
    source_id: str
    target_id: str
    edge_type: str         # led_to | correlated_with | conflicts_with | amplifies | precedes
    weight: float          # 0.0–1.0: strength of relationship
    confidence: float      # 0.0–1.0
    evidence: str          # explanation of why this edge exists

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id":  self.source_id,
            "target_id":  self.target_id,
            "edge_type":  self.edge_type,
            "weight":     round(self.weight, 3),
            "confidence": round(self.confidence, 3),
            "evidence":   self.evidence,
        }


@dataclass
class MemoryGraph:
    channel_id: str
    platform: str
    nodes: List[GraphNode] = field(default_factory=list)
    edges: List[GraphEdge] = field(default_factory=list)
    dominant_pattern: Optional[str] = None
    conflict_count: int = 0
    amplification_count: int = 0
    graph_density: float = 0.0   # edges / max_possible_edges
    confidence: float = 0.0
    data_quality: str = "insufficient"
    explanation: str = ""

    def get_neighbors(self, node_id: str, edge_type: Optional[str] = None) -> List[str]:
        neighbors = []
        for e in self.edges:
            if e.source_id == node_id:
                if edge_type is None or e.edge_type == edge_type:
                    neighbors.append(e.target_id)
        return neighbors

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":          self.channel_id,
            "platform":            self.platform,
            "nodes":               [n.to_dict() for n in self.nodes],
            "edges":               [e.to_dict() for e in self.edges],
            "dominant_pattern":    self.dominant_pattern,
            "conflict_count":      self.conflict_count,
            "amplification_count": self.amplification_count,
            "graph_density":       round(self.graph_density, 3),
            "confidence":          round(self.confidence, 3),
            "data_quality":        self.data_quality,
            "explanation":         self.explanation,
        }


# ── Graph builder ─────────────────────────────────────────────────────────────

def _metric_trend(vals: List[float]) -> str:
    if len(vals) < 2:
        return "stable"
    delta = vals[-1] - vals[0]
    rel   = delta / (vals[0] + 1e-9)
    if rel > 0.05:
        return "improving"
    if rel < -0.05:
        return "declining"
    return "stable"


def _build_nodes(
    ctx: Dict[str, Any],
    platform: str,
    base_conf: float,
) -> List[GraphNode]:
    nodes: List[GraphNode] = []

    risk_level  = ctx.get("risk_level", "low")
    saturation  = ctx.get("saturation_level", "none")
    velocity    = ctx.get("growth_velocity", "steady")
    viral_p     = ctx.get("viral_probability", 0.0)
    trend       = ctx.get("dominant_trend", "stable")
    fatigue     = ctx.get("fatigue_level", "low")

    # Pattern nodes — derived from context signals
    nodes.append(GraphNode(
        "pat_retention",
        "pattern",
        "Retention-Driven Engagement",
        {"metric": "completion_rate", "risk": risk_level},
        confidence=base_conf,
        frequency=2 if risk_level in ("high", "critical") else 1,
    ))

    nodes.append(GraphNode(
        "pat_hook_diversity",
        "pattern",
        "Hook Style Diversity",
        {"metric": "hook_variety", "saturation": saturation},
        confidence=min(base_conf + 0.05, 0.90),
        frequency=2 if saturation in ("high", "critical") else 1,
    ))

    if viral_p > 0.40:
        nodes.append(GraphNode(
            "pat_viral_momentum",
            "pattern",
            "Viral Momentum Pattern",
            {"viral_probability": viral_p, "velocity": velocity},
            confidence=min(base_conf + viral_p * 0.10, 0.85),
            frequency=2,
        ))

    # Trend nodes
    nodes.append(GraphNode(
        f"trend_{trend}",
        "trend",
        f"{trend.title()} Trend Signal",
        {"trend": trend, "platform": platform},
        confidence=max(base_conf - 0.05, 0.30),
    ))

    # Campaign nodes (representative)
    nodes.append(GraphNode(
        "camp_hook_rotation",
        "campaign",
        "Hook Rotation Campaign",
        {"objective": "freshness", "saturation": saturation},
        confidence=base_conf,
    ))

    nodes.append(GraphNode(
        "camp_retention_sprint",
        "campaign",
        "Retention Recovery Sprint",
        {"objective": "stability", "risk": risk_level},
        confidence=base_conf if risk_level in ("high", "critical") else max(base_conf - 0.10, 0.30),
    ))

    # Outcome nodes
    nodes.append(GraphNode(
        "out_reach_growth",
        "outcome",
        "Organic Reach Growth",
        {"driver": "algorithm_boost"},
        confidence=max(base_conf - 0.08, 0.30),
    ))

    nodes.append(GraphNode(
        "out_audience_lock",
        "outcome",
        "Audience Fatigue Lock",
        {"cause": "content_repetition", "fatigue": fatigue},
        confidence=base_conf if fatigue in ("high", "critical") else max(base_conf - 0.12, 0.25),
    ))

    # Initiative node
    nodes.append(GraphNode(
        "init_cta_test",
        "initiative",
        "CTA Placement Experiment",
        {"type": "engagement", "effort": "low"},
        confidence=base_conf,
    ))

    return nodes


def _build_edges(
    nodes: List[GraphNode],
    ctx: Dict[str, Any],
    base_conf: float,
) -> List[GraphEdge]:
    edges: List[GraphEdge] = []
    node_ids = {n.node_id for n in nodes}

    def safe_edge(src: str, tgt: str, etype: str, weight: float, evidence: str) -> None:
        if src in node_ids and tgt in node_ids:
            edges.append(GraphEdge(src, tgt, etype, weight, base_conf, evidence))

    risk_level  = ctx.get("risk_level", "low")
    saturation  = ctx.get("saturation_level", "none")
    velocity    = ctx.get("growth_velocity", "steady")
    viral_p     = ctx.get("viral_probability", 0.0)
    trend       = ctx.get("dominant_trend", "stable")
    fatigue     = ctx.get("fatigue_level", "low")

    # Hook rotation → reach growth (amplifies)
    safe_edge(
        "camp_hook_rotation", "out_reach_growth",
        "amplifies", 0.70,
        "Fresh hooks reduce audience desensitization, boosting algorithmic distribution.",
    )

    # Hook rotation conflicts with audience lock
    safe_edge(
        "camp_hook_rotation", "out_audience_lock",
        "conflicts_with", 0.80,
        "Hook variety directly counters content-repetition fatigue.",
    )

    # Retention sprint → reach growth
    if risk_level in ("high", "critical"):
        safe_edge(
            "camp_retention_sprint", "out_reach_growth",
            "led_to", 0.75,
            "Completion rate recovery restores algorithmic amplification signals.",
        )

    # Viral momentum → reach growth
    if viral_p > 0.40 and "pat_viral_momentum" in node_ids:
        safe_edge(
            "pat_viral_momentum", "out_reach_growth",
            "amplifies", min(0.50 + viral_p * 0.40, 0.90),
            f"Viral probability of {viral_p:.0%} creates compounding distribution.",
        )

    # Trend signal → hook rotation (precedes)
    safe_edge(
        f"trend_{trend}", "camp_hook_rotation",
        "precedes", 0.55,
        "Active trend signals create windows where fresh hooks outperform.",
    )

    # Retention pattern correlated with retention sprint
    safe_edge(
        "pat_retention", "camp_retention_sprint",
        "correlated_with", 0.85,
        "High retention risk directly motivates a recovery sprint campaign.",
    )

    # Hook diversity pattern → hook rotation campaign
    safe_edge(
        "pat_hook_diversity", "camp_hook_rotation",
        "led_to", 0.70,
        "Hook saturation pattern is the primary trigger for rotation campaigns.",
    )

    # Fatigue → audience lock
    if fatigue in ("moderate", "high", "critical"):
        safe_edge(
            "out_audience_lock", "pat_retention",
            "correlated_with", 0.65,
            "Audience fatigue degrades completion rate, increasing retention risk.",
        )

    # CTA experiment → reach growth
    safe_edge(
        "init_cta_test", "out_reach_growth",
        "amplifies", 0.40,
        "CTA experiments often yield 5–15% engagement gains that boost distribution.",
    )

    # Velocity context: accelerating → viral momentum amplifies reach more
    if velocity == "accelerating" and "pat_viral_momentum" in node_ids:
        safe_edge(
            "pat_viral_momentum", "camp_hook_rotation",
            "amplifies", 0.60,
            "Accelerating growth amplifies the effect of hook experimentation.",
        )

    return edges


# ── Public API ────────────────────────────────────────────────────────────────

def build(
    video_performances: List[Dict[str, Any]],
    channel_id: str,
    platform: str,
    context: Optional[Dict[str, Any]] = None,
) -> MemoryGraph:
    """
    Build a strategic memory graph for the channel.
    Returns MemoryGraph (pure, no DB writes).
    """
    n = len(video_performances)
    quality   = "insufficient" if n < 5 else ("low" if n < 10 else ("medium" if n < 20 else "high"))
    base_conf = {"insufficient": 0.30, "low": 0.45, "medium": 0.62, "high": 0.75}.get(quality, 0.40)
    ctx = context or {}

    nodes = _build_nodes(ctx, platform, base_conf)
    edges = _build_edges(nodes, ctx, base_conf)

    # Graph density: edges / max_possible_edges (directed)
    n_nodes   = len(nodes)
    max_edges = n_nodes * (n_nodes - 1) if n_nodes > 1 else 1
    density   = len(edges) / max_edges

    conflict_count      = sum(1 for e in edges if e.edge_type == "conflicts_with")
    amplification_count = sum(1 for e in edges if e.edge_type == "amplifies")

    # Dominant pattern: node with highest frequency × confidence among pattern nodes
    pattern_nodes = [nd for nd in nodes if nd.node_type == "pattern"]
    dominant = (
        max(pattern_nodes, key=lambda nd: nd.frequency * nd.confidence).node_id
        if pattern_nodes else None
    )

    mg = MemoryGraph(
        channel_id=channel_id,
        platform=platform,
        nodes=nodes,
        edges=edges,
        dominant_pattern=dominant,
        conflict_count=conflict_count,
        amplification_count=amplification_count,
        graph_density=round(density, 3),
        confidence=round(base_conf, 3),
        data_quality=quality,
        explanation=(
            f"Strategic memory graph: {n_nodes} nodes, {len(edges)} edges "
            f"({amplification_count} amplifying, {conflict_count} conflicting). "
            f"Dominant pattern: {dominant or 'N/A'}. "
            f"Graph density: {density:.0%}."
        ),
    )

    logger.debug(
        "[MemoryGraph] channel=%s nodes=%d edges=%d density=%.2f",
        channel_id, n_nodes, len(edges), density,
    )
    return mg
