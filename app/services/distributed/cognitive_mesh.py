"""
Cognitive Mesh Coordination — cross-node emergent behavior detector.

Identifies strategic patterns that emerge from multi-node interactions,
surfaces collaborative opportunities, detects cross-node conflicts, and
optimizes intelligence flow across the cognitive mesh.

Design:
  - Pure function: no DB access
  - Cross-node reasoning: aggregates signals from all contributing nodes
  - Synergy detection: identifies patterns amplified by node cooperation
  - Conflict awareness: detects when nodes are working against each other
  - Explainable: every mesh pattern includes derivation rationale
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_PATTERN_CONFIDENCE  = 0.40
_MAX_MESH_PATTERNS       = 8
_SYNERGY_COHERENCE_FLOOR = 0.65   # coherence above this = synergistic mesh
_CONFLICT_THRESHOLD      = 0.40   # divergence above this = mesh conflict


class MeshPatternType:
    SYNERGY       = "synergy"
    CONFLICT      = "conflict"
    AMPLIFICATION = "amplification"
    IMBALANCE     = "imbalance"
    OPPORTUNITY   = "opportunity"


@dataclass
class MeshPattern:
    pattern_id:      str
    pattern_type:    str
    involved_nodes:  List[str]
    title:           str
    description:     str
    confidence:      float
    impact:          float        # 0–1 estimated mesh-wide impact
    action:          str
    derivation:      str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern_id":     self.pattern_id,
            "pattern_type":   self.pattern_type,
            "involved_nodes": self.involved_nodes,
            "title":          self.title,
            "description":    self.description,
            "confidence":     round(self.confidence, 3),
            "impact":         round(self.impact, 3),
            "action":         self.action,
            "derivation":     self.derivation,
        }


@dataclass
class CognitiveMeshCoordination:
    mesh_id:         str
    cluster_id:      str
    patterns:        List[MeshPattern] = field(default_factory=list)
    synergies:       List[MeshPattern] = field(default_factory=list)
    conflicts:       List[MeshPattern] = field(default_factory=list)
    mesh_coherence:  float = 0.75
    opportunity_score: float = 0.0
    top_pattern_id:  Optional[str] = None
    active_nodes:    List[str] = field(default_factory=list)
    explanation:     str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mesh_id":          self.mesh_id,
            "cluster_id":       self.cluster_id,
            "patterns":         [p.to_dict() for p in self.patterns],
            "synergies":        [p.to_dict() for p in self.synergies],
            "conflicts":        [p.to_dict() for p in self.conflicts],
            "mesh_coherence":   round(self.mesh_coherence, 3),
            "opportunity_score": round(self.opportunity_score, 3),
            "top_pattern_id":   self.top_pattern_id,
            "active_nodes":     self.active_nodes,
            "explanation":      self.explanation,
        }


# ── Pattern detectors ─────────────────────────────────────────────────────────

_pat_counter = 0

def _mpid() -> str:
    global _pat_counter
    _pat_counter += 1
    return f"mp_{_pat_counter:04d}"


def _detect_mesh_patterns(
    ctx: Dict[str, Any],
    active_nodes: List[str],
    base_conf: float,
) -> List[MeshPattern]:
    patterns: List[MeshPattern] = []
    n_nodes      = len(active_nodes)
    health       = ctx.get("health_score", 1.0)
    urgency      = ctx.get("urgency", "low")
    avg_load     = ctx.get("cluster_utilization", 0.40)
    conflict_cnt = ctx.get("federated_conflicts", 0)
    divergence   = ctx.get("directive_divergence", 0.0)
    viral_p      = ctx.get("viral_probability", 0.0)
    velocity     = ctx.get("growth_velocity", "steady")

    # Synergy: multiple nodes in agreement + high health
    if n_nodes >= 3 and conflict_cnt == 0 and health > 0.80:
        patterns.append(MeshPattern(
            pattern_id=_mpid(),
            pattern_type=MeshPatternType.SYNERGY,
            involved_nodes=active_nodes[:3],
            title="Multi-Node Consensus Synergy",
            description=(
                f"All {n_nodes} active nodes agree on directive with zero conflicts. "
                "Federated intelligence is amplified by unified reasoning."
            ),
            confidence=min(base_conf + 0.12, 0.90),
            impact=0.80,
            action="Capitalize on unified direction. Execute without hesitation.",
            derivation=f"conflict_count=0 AND health={health:.0%} > 0.80 AND nodes={n_nodes}.",
        ))

    # Conflict: directive divergence across nodes
    if divergence > _CONFLICT_THRESHOLD or conflict_cnt >= 2:
        patterns.append(MeshPattern(
            pattern_id=_mpid(),
            pattern_type=MeshPatternType.CONFLICT,
            involved_nodes=active_nodes[:2],
            title="Cross-Node Directive Conflict",
            description=(
                f"Node directives are diverging (divergence={divergence:.0%}, "
                f"conflicts={conflict_cnt}). Federated reasoning is fragmented."
            ),
            confidence=min(base_conf + 0.08, 0.85),
            impact=0.70,
            action="Trigger federated consensus reconciliation before acting on any single directive.",
            derivation=f"directive_divergence={divergence:.0%} > {_CONFLICT_THRESHOLD:.0%} OR conflicts={conflict_cnt} >= 2.",
        ))

    # Amplification: viral signal + multi-node momentum
    if viral_p > 0.50 and velocity == "accelerating" and n_nodes >= 2:
        patterns.append(MeshPattern(
            pattern_id=_mpid(),
            pattern_type=MeshPatternType.AMPLIFICATION,
            involved_nodes=active_nodes[:2],
            title="Distributed Viral Momentum Amplification",
            description=(
                "High viral probability detected by realtime nodes while strategy nodes "
                "signal accelerating growth. Distributed mesh amplifies momentum window."
            ),
            confidence=min(base_conf + viral_p * 0.15, 0.88),
            impact=0.85,
            action="Coordinate all nodes to maximize content velocity within next 48h.",
            derivation=f"viral_probability={viral_p:.0%} > 0.50 AND velocity=accelerating AND nodes={n_nodes}.",
        ))

    # Imbalance: one node overloaded while others underloaded
    if avg_load > 0.70 and ctx.get("overloaded_nodes_count", 0) > 0:
        patterns.append(MeshPattern(
            pattern_id=_mpid(),
            pattern_type=MeshPatternType.IMBALANCE,
            involved_nodes=active_nodes,
            title="Cluster Load Imbalance Detected",
            description=(
                f"Cluster average load {avg_load:.0%} with {ctx.get('overloaded_nodes_count', 1)} "
                "overloaded node(s). Workload distribution is uneven across the mesh."
            ),
            confidence=min(base_conf + 0.05, 0.80),
            impact=0.65,
            action="Activate distributed load balancer to migrate tasks from overloaded nodes.",
            derivation=f"cluster_utilization={avg_load:.0%} > 0.70 AND overloaded_nodes > 0.",
        ))

    # Opportunity: low urgency + high health + mesh coherence
    if urgency == "low" and health > 0.85 and avg_load < 0.50 and conflict_cnt == 0:
        patterns.append(MeshPattern(
            pattern_id=_mpid(),
            pattern_type=MeshPatternType.OPPORTUNITY,
            involved_nodes=active_nodes,
            title="Distributed Optimization Window",
            description=(
                "Low urgency, healthy nodes, and low cluster load create an ideal window "
                "for distributed learning and strategic experimentation."
            ),
            confidence=min(base_conf + 0.05, 0.82),
            impact=0.60,
            action="Allocate idle node capacity to federated learning and pattern propagation.",
            derivation=f"urgency=low AND health={health:.0%} > 0.85 AND load={avg_load:.0%} < 0.50.",
        ))

    return patterns[:_MAX_MESH_PATTERNS]


# ── Public API ─────────────────────────────────────────────────────────────────

def coordinate(
    cluster_id: str,
    active_nodes: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> CognitiveMeshCoordination:
    """
    Detect emergent cross-node mesh patterns.
    Returns CognitiveMeshCoordination (pure, no DB writes).
    """
    mesh_id = str(uuid.uuid4())[:8]
    ctx     = context or {}
    nodes   = active_nodes or ["node_alpha", "node_beta", "node_gamma", "node_delta"]
    base_conf = ctx.get("base_confidence", 0.60)

    patterns  = _detect_mesh_patterns(ctx, nodes, base_conf)
    patterns  = [p for p in patterns if p.confidence >= _MIN_PATTERN_CONFIDENCE]
    patterns.sort(key=lambda p: p.impact * p.confidence, reverse=True)

    synergies = [p for p in patterns if p.pattern_type == MeshPatternType.SYNERGY]
    conflicts  = [p for p in patterns if p.pattern_type == MeshPatternType.CONFLICT]

    total = len(synergies) + len(conflicts)
    coherence = (len(synergies) / total) if total > 0 else 0.80

    non_conflict = [p for p in patterns if p.pattern_type != MeshPatternType.CONFLICT]
    opp_score = (
        sum(p.impact * p.confidence for p in non_conflict) / len(non_conflict)
        if non_conflict else 0.0
    )

    top = patterns[0] if patterns else None

    logger.debug(
        "[CognitiveMesh] id=%s cluster=%s patterns=%d synergies=%d conflicts=%d",
        mesh_id, cluster_id, len(patterns), len(synergies), len(conflicts),
    )

    return CognitiveMeshCoordination(
        mesh_id=mesh_id,
        cluster_id=cluster_id,
        patterns=patterns,
        synergies=synergies,
        conflicts=conflicts,
        mesh_coherence=round(coherence, 3),
        opportunity_score=round(opp_score, 3),
        top_pattern_id=top.pattern_id if top else None,
        active_nodes=nodes,
        explanation=(
            f"Cognitive mesh {mesh_id}: {len(patterns)} pattern(s) detected "
            f"({len(synergies)} synergies, {len(conflicts)} conflicts). "
            f"Mesh coherence: {coherence:.0%}. "
            + (f"Top: '{top.title}'." if top else "No significant mesh patterns.")
        ),
    )
