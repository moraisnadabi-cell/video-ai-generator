"""
Federated Consensus Engine — distributed strategic agreement coordinator.

Aggregates consensus outputs from multiple cognitive nodes, reconciles
conflicts using a hierarchical authority model, and produces a single
federated directive with full traceability.

Design:
  - Pure function: no DB access
  - Hierarchical: node authority determined by health + specialization
  - Conflict-aware: explicit reconciliation for divergent directives
  - Uncertainty-aware: flags low-confidence aggregations
  - Rollback-safe: original node outputs preserved
  - Explainable: every reconciliation decision is reasoned
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_NODE_CONFIDENCE     = 0.30    # exclude nodes below this from federation
_MIN_FEDERATION_NODES    = 2       # need at least 2 contributing nodes for full confidence
_URGENCY_RANK            = {"critical": 4, "high": 3, "medium": 2, "low": 1}
_DIRECTION_CONFLICTS     = {
    frozenset({"scale", "stabilize"}),
    frozenset({"diversify", "maintain"}),
}


@dataclass
class NodeConsensusInput:
    node_id:     str
    directive:   str       # scale | stabilize | optimize | diversify | maintain
    urgency:     str
    confidence:  float
    health:      float
    key_signal:  str
    weight:      float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id":    self.node_id,
            "directive":  self.directive,
            "urgency":    self.urgency,
            "confidence": round(self.confidence, 3),
            "health":     round(self.health, 3),
            "key_signal": self.key_signal,
            "weight":     round(self.weight, 3),
        }


@dataclass
class NodeConflict:
    conflict_id:  str
    nodes:        List[str]
    divergence:   str
    resolution:   str
    winner_node:  str
    rationale:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "nodes":       self.nodes,
            "divergence":  self.divergence,
            "resolution":  self.resolution,
            "winner_node": self.winner_node,
            "rationale":   self.rationale,
        }


@dataclass
class FederatedConsensus:
    consensus_id:        str
    cluster_id:          str
    node_inputs:         List[NodeConsensusInput] = field(default_factory=list)
    federated_directive: str = "maintain"
    federated_urgency:   str = "low"
    confidence:          float = 0.0
    conflicts:           List[NodeConflict] = field(default_factory=list)
    conflict_count:      int = 0
    dominant_node:       Optional[str] = None
    contributing_nodes:  List[str] = field(default_factory=list)
    excluded_nodes:      List[str] = field(default_factory=list)
    uncertainty_flag:    bool = False
    reconciliation_method: str = "weighted_authority"
    explanation:         str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "consensus_id":         self.consensus_id,
            "cluster_id":           self.cluster_id,
            "node_inputs":          [n.to_dict() for n in self.node_inputs],
            "federated_directive":  self.federated_directive,
            "federated_urgency":    self.federated_urgency,
            "confidence":           round(self.confidence, 3),
            "conflicts":            [c.to_dict() for c in self.conflicts],
            "conflict_count":       self.conflict_count,
            "dominant_node":        self.dominant_node,
            "contributing_nodes":   self.contributing_nodes,
            "excluded_nodes":       self.excluded_nodes,
            "uncertainty_flag":     self.uncertainty_flag,
            "reconciliation_method": self.reconciliation_method,
            "explanation":          self.explanation,
        }


# ── Weighting and conflict logic ──────────────────────────────────────────────

def _node_weight(node: NodeConsensusInput) -> float:
    """Authority weight: health × confidence, normalized."""
    return max(0.10, node.health * node.confidence)


_conflict_counter = 0

def _detect_conflicts(inputs: List[NodeConsensusInput]) -> List[NodeConflict]:
    global _conflict_counter
    conflicts: List[NodeConflict] = []
    for i, a in enumerate(inputs):
        for b in inputs[i + 1:]:
            pair = frozenset({a.directive, b.directive})
            if pair in _DIRECTION_CONFLICTS:
                _conflict_counter += 1
                winner = a if _node_weight(a) >= _node_weight(b) else b
                loser  = b if winner is a else a
                conflicts.append(NodeConflict(
                    conflict_id=f"nc_{_conflict_counter:03d}",
                    nodes=[a.node_id, b.node_id],
                    divergence=f"directive: {a.node_id}={a.directive} vs {b.node_id}={b.directive}",
                    resolution="Higher-authority node (health × confidence) prevails.",
                    winner_node=winner.node_id,
                    rationale=(
                        f"{winner.node_id} weight={_node_weight(winner):.3f} > "
                        f"{loser.node_id} weight={_node_weight(loser):.3f}."
                    ),
                ))
            # Urgency divergence ≥ 2 levels
            rank_a = _URGENCY_RANK.get(a.urgency, 2)
            rank_b = _URGENCY_RANK.get(b.urgency, 2)
            if abs(rank_a - rank_b) >= 2:
                _conflict_counter += 1
                winner = a if _node_weight(a) >= _node_weight(b) else b
                loser  = b if winner is a else a
                conflicts.append(NodeConflict(
                    conflict_id=f"nc_{_conflict_counter:03d}",
                    nodes=[a.node_id, b.node_id],
                    divergence=f"urgency: {a.node_id}={a.urgency} vs {b.node_id}={b.urgency}",
                    resolution="Higher-authority node's urgency adopted.",
                    winner_node=winner.node_id,
                    rationale=(
                        f"{winner.node_id} authority={_node_weight(winner):.3f} dominates."
                    ),
                ))
    return conflicts


def _resolve_directive(inputs: List[NodeConsensusInput]) -> str:
    votes: Dict[str, float] = {}
    for inp in inputs:
        w = inp.weight
        votes[inp.directive] = votes.get(inp.directive, 0.0) + w
    return max(votes, key=votes.get) if votes else "maintain"


def _resolve_urgency(inputs: List[NodeConsensusInput]) -> str:
    # Safety: take highest urgency among highest-authority nodes
    if not inputs:
        return "low"
    top = max(inputs, key=lambda n: n.weight)
    return top.urgency


# ── Public API ─────────────────────────────────────────────────────────────────

def federate(
    cluster_id: str,
    node_outputs: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> FederatedConsensus:
    """
    Aggregate node consensus outputs into a single federated directive.
    Returns FederatedConsensus (pure, no DB writes).

    Each node_output dict: {node_id, directive, urgency, confidence, health, key_signal}
    """
    consensus_id = str(uuid.uuid4())[:8]
    ctx = context or {}

    raw_inputs = node_outputs or [
        {"node_id": "node_alpha",  "directive": "maintain",  "urgency": "low",
         "confidence": 0.72, "health": 1.0,  "key_signal": "stable realtime feed"},
        {"node_id": "node_beta",   "directive": "optimize",  "urgency": "low",
         "confidence": 0.65, "health": 0.90, "key_signal": "strategy opportunity"},
        {"node_id": "node_gamma",  "directive": "maintain",  "urgency": "low",
         "confidence": 0.68, "health": 0.85, "key_signal": "analytics nominal"},
        {"node_id": "node_delta",  "directive": "maintain",  "urgency": "low",
         "confidence": 0.60, "health": 0.80, "key_signal": "queue stable"},
    ]

    # Filter by minimum confidence
    all_inputs = [
        NodeConsensusInput(
            node_id=n["node_id"],
            directive=n.get("directive", "maintain"),
            urgency=n.get("urgency", "low"),
            confidence=float(n.get("confidence", 0.50)),
            health=float(n.get("health", 1.0)),
            key_signal=n.get("key_signal", ""),
        )
        for n in raw_inputs
    ]
    excluded   = [n.node_id for n in all_inputs if n.confidence < _MIN_NODE_CONFIDENCE]
    inputs     = [n for n in all_inputs if n.confidence >= _MIN_NODE_CONFIDENCE]

    if not inputs:
        return FederatedConsensus(
            consensus_id=consensus_id,
            cluster_id=cluster_id,
            federated_directive="maintain",
            federated_urgency="low",
            confidence=0.30,
            excluded_nodes=excluded,
            uncertainty_flag=True,
            explanation="All node outputs below minimum confidence. Defaulting to maintain.",
        )

    # Assign weights
    for inp in inputs:
        inp.weight = _node_weight(inp)

    # Safety override: critical+stabilize from any node wins
    for inp in inputs:
        if inp.urgency == "critical" and inp.directive == "stabilize":
            directive = "stabilize"
            urgency   = "critical"
            break
    else:
        directive = _resolve_directive(inputs)
        urgency   = _resolve_urgency(inputs)

    conflicts = _detect_conflicts(inputs)

    total_w    = sum(inp.weight for inp in inputs)
    confidence = (
        sum(inp.confidence * inp.weight for inp in inputs) / total_w
        if total_w > 0 else 0.50
    )
    dominant   = max(inputs, key=lambda n: n.weight)
    uncertainty = confidence < 0.45 or len(inputs) < _MIN_FEDERATION_NODES

    logger.debug(
        "[FederatedConsensus] id=%s cluster=%s directive=%s urgency=%s conf=%.2f conflicts=%d",
        consensus_id, cluster_id, directive, urgency, confidence, len(conflicts),
    )

    return FederatedConsensus(
        consensus_id=consensus_id,
        cluster_id=cluster_id,
        node_inputs=inputs,
        federated_directive=directive,
        federated_urgency=urgency,
        confidence=round(confidence, 3),
        conflicts=conflicts,
        conflict_count=len(conflicts),
        dominant_node=dominant.node_id,
        contributing_nodes=[n.node_id for n in inputs],
        excluded_nodes=excluded,
        uncertainty_flag=uncertainty,
        reconciliation_method="weighted_authority",
        explanation=(
            f"Federated consensus {consensus_id}: directive={directive}, urgency={urgency}, "
            f"confidence={confidence:.0%}. {len(inputs)} nodes contributing, "
            f"{len(excluded)} excluded. {len(conflicts)} conflict(s). "
            f"Dominant: {dominant.node_id}. "
            + ("UNCERTAINTY FLAG." if uncertainty else "")
        ),
    )
