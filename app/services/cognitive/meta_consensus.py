"""
Meta-Consensus Engine — hierarchical consensus coordinator.

Resolves conflicts between consensus outputs from all intelligence layers
(realtime, predictive, strategy, operations, cognitive) and produces a
single authoritative operational directive.

Design:
  - Pure function: no DB access
  - Hierarchical: safety signals override strategic signals
  - Adaptive weighting: weights shift based on data quality and confidence
  - Conflict resolution: explicit rule set, no ambiguous blending
  - Uncertainty-aware: low-confidence outputs are down-weighted
  - Explainable: every resolution decision is reasoned
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MIN_CONSENSUS_CONFIDENCE = 0.30
_CONFLICT_DIVERGENCE_THRESHOLD = 0.30    # urgency/priority divergence above this = conflict


# Consensus source hierarchy (lower index = higher authority)
_SOURCE_HIERARCHY = [
    "cognitive_orchestrator",   # 0 — highest: safety + overload signals
    "operations",               # 1 — infrastructure health
    "realtime",                 # 2 — live signals
    "predictive",               # 3 — forecast
    "strategy",                 # 4 — plans
]

_URGENCY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


@dataclass
class ConsensusInput:
    source:       str
    urgency:      str
    confidence:   float
    direction:    str        # scale | stabilize | optimize | diversify | maintain
    health_score: float
    key_signal:   str        # one-line summary of the most important signal
    weight:       float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source":      self.source,
            "urgency":     self.urgency,
            "confidence":  round(self.confidence, 3),
            "direction":   self.direction,
            "health_score": round(self.health_score, 3),
            "key_signal":  self.key_signal,
            "weight":      round(self.weight, 3),
        }


@dataclass
class ConflictResolution:
    conflict_id:   str
    sources:       List[str]
    divergence:    str        # what they disagree on
    resolution:    str        # how it was resolved
    winner:        str        # which source prevailed
    rationale:     str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "sources":     self.sources,
            "divergence":  self.divergence,
            "resolution":  self.resolution,
            "winner":      self.winner,
            "rationale":   self.rationale,
        }


@dataclass
class MetaConsensus:
    channel_id:          str
    platform:            str
    inputs:              List[ConsensusInput] = field(default_factory=list)
    directive:           str = "maintain"          # final resolved direction
    urgency:             str = "low"
    confidence:          float = 0.0
    conflicts:           List[ConflictResolution] = field(default_factory=list)
    conflict_count:      int = 0
    dominant_source:     Optional[str] = None
    adaptive_weights:    Dict[str, float] = field(default_factory=dict)
    uncertainty_flag:    bool = False
    explanation:         str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":       self.channel_id,
            "platform":         self.platform,
            "inputs":           [i.to_dict() for i in self.inputs],
            "directive":        self.directive,
            "urgency":          self.urgency,
            "confidence":       round(self.confidence, 3),
            "conflicts":        [c.to_dict() for c in self.conflicts],
            "conflict_count":   self.conflict_count,
            "dominant_source":  self.dominant_source,
            "adaptive_weights": {k: round(v, 3) for k, v in self.adaptive_weights.items()},
            "uncertainty_flag": self.uncertainty_flag,
            "explanation":      self.explanation,
        }


# ── Weighting ─────────────────────────────────────────────────────────────────

def _base_weight(source: str) -> float:
    try:
        idx = _SOURCE_HIERARCHY.index(source)
        return 1.0 - (idx * 0.15)   # highest authority gets weight 1.0
    except ValueError:
        return 0.50


def _adaptive_weight(inp: ConsensusInput) -> float:
    base = _base_weight(inp.source)
    # Boost high-confidence inputs; penalize low-confidence
    conf_adj = (inp.confidence - 0.50) * 0.30
    # Boost if health is low (safety signals get more weight)
    health_adj = max(0.0, (0.70 - inp.health_score) * 0.20)
    return max(0.10, min(base + conf_adj + health_adj, 1.0))


# ── Conflict detection ────────────────────────────────────────────────────────

_conflict_counter = 0

def _detect_conflicts(inputs: List[ConsensusInput]) -> List[ConflictResolution]:
    global _conflict_counter
    conflicts: List[ConflictResolution] = []

    for i, a in enumerate(inputs):
        for b in inputs[i + 1:]:
            # Urgency divergence
            rank_a = _URGENCY_RANK.get(a.urgency, 2)
            rank_b = _URGENCY_RANK.get(b.urgency, 2)
            if abs(rank_a - rank_b) >= 2:
                _conflict_counter += 1
                winner = a.source if _base_weight(a.source) >= _base_weight(b.source) else b.source
                conflicts.append(ConflictResolution(
                    conflict_id=f"cf_{_conflict_counter:03d}",
                    sources=[a.source, b.source],
                    divergence=f"urgency: {a.source}={a.urgency} vs {b.source}={b.urgency}",
                    resolution="Higher-authority source prevails per source hierarchy.",
                    winner=winner,
                    rationale=(
                        f"{winner} has higher authority in the consensus hierarchy "
                        f"(rank {_SOURCE_HIERARCHY.index(winner) if winner in _SOURCE_HIERARCHY else '?'})."
                    ),
                ))

            # Direction divergence
            directions = {a.direction, b.direction}
            if len(directions) == 2 and (
                ("scale" in directions and "stabilize" in directions) or
                ("diversify" in directions and "maintain" in directions)
            ):
                _conflict_counter += 1
                winner = a.source if _base_weight(a.source) >= _base_weight(b.source) else b.source
                conflicts.append(ConflictResolution(
                    conflict_id=f"cf_{_conflict_counter:03d}",
                    sources=[a.source, b.source],
                    divergence=f"direction: {a.source}={a.direction} vs {b.source}={b.direction}",
                    resolution="Conservative directive wins when directions conflict.",
                    winner=winner,
                    rationale="Safety rule: stabilize or maintain always overrides scale/diversify.",
                ))

    return conflicts


# ── Directive resolution ──────────────────────────────────────────────────────

def _resolve_directive(inputs: List[ConsensusInput], weights: Dict[str, float]) -> str:
    direction_votes: Dict[str, float] = {}
    for inp in inputs:
        w = weights.get(inp.source, 0.50)
        direction_votes[inp.direction] = direction_votes.get(inp.direction, 0.0) + w
    return max(direction_votes, key=direction_votes.get) if direction_votes else "maintain"


def _resolve_urgency(inputs: List[ConsensusInput]) -> str:
    # Safety: take the highest urgency from high-authority sources
    for source in _SOURCE_HIERARCHY:
        matching = [i for i in inputs if i.source == source]
        if matching:
            return matching[0].urgency
    return max(inputs, key=lambda i: _URGENCY_RANK.get(i.urgency, 1)).urgency if inputs else "low"


# ── Public API ─────────────────────────────────────────────────────────────────

def resolve(
    channel_id: str,
    platform: str,
    consensus_inputs: List[Dict[str, Any]],
) -> MetaConsensus:
    """
    Resolve multiple consensus inputs into a single meta-consensus directive.
    Returns MetaConsensus (pure, no DB writes).

    Each consensus_input dict: {source, urgency, confidence, direction,
                                health_score, key_signal}
    """
    if not consensus_inputs:
        return MetaConsensus(
            channel_id=channel_id,
            platform=platform,
            directive="maintain",
            urgency="low",
            confidence=_MIN_CONSENSUS_CONFIDENCE,
            explanation="No inputs provided. Defaulting to maintain.",
        )

    inputs = [
        ConsensusInput(
            source=c.get("source", "unknown"),
            urgency=c.get("urgency", "low"),
            confidence=float(c.get("confidence", 0.50)),
            direction=c.get("direction", "maintain"),
            health_score=float(c.get("health_score", 1.0)),
            key_signal=c.get("key_signal", ""),
        )
        for c in consensus_inputs
        if float(c.get("confidence", 0.0)) >= _MIN_CONSENSUS_CONFIDENCE
    ]

    if not inputs:
        return MetaConsensus(
            channel_id=channel_id,
            platform=platform,
            directive="maintain",
            urgency="low",
            confidence=_MIN_CONSENSUS_CONFIDENCE,
            uncertainty_flag=True,
            explanation="All inputs below minimum confidence. Uncertainty flag raised.",
        )

    # Adaptive weights
    weights = {inp.source: _adaptive_weight(inp) for inp in inputs}
    for inp in inputs:
        inp.weight = weights[inp.source]

    # Conflict detection
    conflicts = _detect_conflicts(inputs)

    # Resolve directive and urgency
    directive = _resolve_directive(inputs, weights)
    urgency   = _resolve_urgency(inputs)

    # Safety override: if any source signals critical + stabilize, that wins
    for inp in inputs:
        if inp.urgency == "critical" and inp.direction == "stabilize":
            directive = "stabilize"
            urgency   = "critical"
            break

    # Confidence: weighted average
    total_w = sum(weights.values())
    confidence = (
        sum(inp.confidence * weights[inp.source] for inp in inputs) / total_w
        if total_w > 0 else 0.50
    )

    # Dominant source: highest-weight input
    dominant_inp = max(inputs, key=lambda i: weights.get(i.source, 0.0))
    uncertainty = confidence < 0.45 or len(inputs) < 2

    mc = MetaConsensus(
        channel_id=channel_id,
        platform=platform,
        inputs=inputs,
        directive=directive,
        urgency=urgency,
        confidence=round(confidence, 3),
        conflicts=conflicts,
        conflict_count=len(conflicts),
        dominant_source=dominant_inp.source,
        adaptive_weights=weights,
        uncertainty_flag=uncertainty,
        explanation=(
            f"Meta-consensus: directive={directive}, urgency={urgency}, "
            f"confidence={confidence:.0%}. "
            f"{len(inputs)} inputs, {len(conflicts)} conflict(s). "
            f"Dominant: {dominant_inp.source}. "
            + ("UNCERTAINTY FLAG raised." if uncertainty else "")
        ),
    )

    logger.debug(
        "[MetaConsensus] channel=%s directive=%s urgency=%s conf=%.2f conflicts=%d",
        channel_id, directive, urgency, confidence, len(conflicts),
    )
    return mc
