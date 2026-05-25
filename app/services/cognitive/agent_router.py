"""
Dynamic Agent Router — confidence-aware agent selection and sequencing.

Determines which agents should execute given the current context,
eliminates redundant reasoning, and produces an ordered execution route.

Design:
  - Pure routing: no DB access
  - Confidence-aware: agents below threshold are deactivated
  - Redundancy detection: overlapping agents are deduplicated
  - Adaptive prioritization: urgency shifts route ordering
  - Explainable: every routing decision includes rationale
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_ROUTE_LENGTH    = 8       # cap on agents in a single route
_REDUNDANCY_OVERLAP  = 0.70    # agents with > 70% output overlap are deduplicated
_MIN_AGENT_CONFIDENCE = 0.35


# Known agent types and their capability signatures
_AGENT_CAPABILITIES: Dict[str, Set[str]] = {
    "analytics_agent":      {"metrics", "trends", "time_series"},
    "intelligence_agent":   {"patterns", "correlations", "viral_signals"},
    "recommendation_agent": {"actions", "tactics", "content_advice"},
    "adaptive_agent":       {"learning", "profile_update", "feedback"},
    "predictive_agent":     {"forecasts", "scenarios", "risk"},
    "strategy_agent":       {"plans", "goals", "campaigns", "priorities"},
    "realtime_agent":       {"alerts", "drift", "live_signals"},
    "operations_agent":     {"queues", "pipelines", "resources"},
}

# Agents whose outputs heavily overlap (deduplicate if both requested)
_OVERLAP_PAIRS: List[tuple] = [
    ("analytics_agent", "realtime_agent"),        # both pull live metrics
    ("intelligence_agent", "predictive_agent"),   # overlapping signal analysis
    ("recommendation_agent", "strategy_agent"),   # both produce action items
]


@dataclass
class AgentRoute:
    agent_id:    str
    agent_type:  str
    sequence:    int
    active:      bool
    confidence:  float
    capabilities: List[str]
    rationale:   str
    deduped:     bool = False    # True = skipped due to redundancy

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id":     self.agent_id,
            "agent_type":   self.agent_type,
            "sequence":     self.sequence,
            "active":       self.active,
            "confidence":   round(self.confidence, 3),
            "capabilities": self.capabilities,
            "rationale":    self.rationale,
            "deduped":      self.deduped,
        }


@dataclass
class RoutingPlan:
    route_id:          str
    channel_id:        str
    platform:          str
    routes:            List[AgentRoute] = field(default_factory=list)
    active_agents:     List[str] = field(default_factory=list)
    deduped_agents:    List[str] = field(default_factory=list)
    skipped_agents:    List[str] = field(default_factory=list)
    parallel_groups:   List[List[str]] = field(default_factory=list)
    overall_confidence: float = 0.0
    urgency_mode:      str = "normal"   # normal | accelerated | minimal
    explanation:       str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "route_id":           self.route_id,
            "channel_id":         self.channel_id,
            "platform":           self.platform,
            "routes":             [r.to_dict() for r in self.routes],
            "active_agents":      self.active_agents,
            "deduped_agents":     self.deduped_agents,
            "skipped_agents":     self.skipped_agents,
            "parallel_groups":    self.parallel_groups,
            "overall_confidence": round(self.overall_confidence, 3),
            "urgency_mode":       self.urgency_mode,
            "explanation":        self.explanation,
        }


# ── Routing logic ─────────────────────────────────────────────────────────────

def _agent_confidence(agent_type: str, ctx: Dict[str, Any]) -> float:
    base = ctx.get("base_confidence", 0.60)
    boosts = {
        "realtime_agent":       0.15,
        "intelligence_agent":   0.10,
        "predictive_agent":     0.05,
        "analytics_agent":      0.05,
        "operations_agent":     0.08,
        "strategy_agent":       max(0.0, (ctx.get("data_quality_score", 0.5) - 0.3) * 0.20),
        "recommendation_agent": max(0.0, (ctx.get("data_quality_score", 0.5) - 0.3) * 0.15),
        "adaptive_agent":       0.05,
    }
    return min(base + boosts.get(agent_type, 0.0), 0.95)


def _detect_redundancy(
    agent_type: str,
    already_active: Set[str],
) -> Optional[str]:
    """Return the conflicting agent type if this agent would be redundant."""
    for a, b in _OVERLAP_PAIRS:
        if agent_type == b and a in already_active:
            return a
        if agent_type == a and b in already_active:
            return b
    return None


def _urgency_mode(ctx: Dict[str, Any]) -> str:
    urgency = ctx.get("urgency", "low")
    health  = ctx.get("health_score", 1.0)
    if urgency == "critical" or health < 0.40:
        return "minimal"
    if urgency in ("high",) or health < 0.65:
        return "accelerated"
    return "normal"


def _agents_for_mode(mode: str, all_agents: List[str]) -> List[str]:
    if mode == "minimal":
        # Only mission-critical agents
        critical = {"realtime_agent", "operations_agent", "analytics_agent"}
        return [a for a in all_agents if a in critical]
    if mode == "accelerated":
        # Skip slow, low-urgency agents
        skip = {"adaptive_agent", "audience_prediction_agent"}
        return [a for a in all_agents if a not in skip]
    return all_agents


# ── Public API ─────────────────────────────────────────────────────────────────

def route(
    channel_id: str,
    platform: str,
    requested_agents: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> RoutingPlan:
    """
    Build an agent routing plan for the channel.
    Returns RoutingPlan (pure, no DB writes).
    """
    route_id = str(uuid.uuid4())[:8]
    ctx = context or {}
    mode = _urgency_mode(ctx)

    all_agents = list(_AGENT_CAPABILITIES.keys())
    if requested_agents:
        all_agents = [a for a in all_agents if a in requested_agents]

    # Filter by urgency mode
    eligible = _agents_for_mode(mode, all_agents)

    # Build routes
    routes: List[AgentRoute] = []
    active_set: Set[str] = set()
    deduped: List[str] = []
    skipped: List[str] = []
    seq = 1

    for agent_type in eligible:
        conf = _agent_confidence(agent_type, ctx)
        caps = list(_AGENT_CAPABILITIES.get(agent_type, set()))

        if conf < _MIN_AGENT_CONFIDENCE:
            skipped.append(f"{agent_type} (conf={conf:.2f}<{_MIN_AGENT_CONFIDENCE})")
            routes.append(AgentRoute(
                agent_id=f"{agent_type}_{route_id}",
                agent_type=agent_type,
                sequence=seq,
                active=False,
                confidence=conf,
                capabilities=caps,
                rationale=f"Skipped: confidence {conf:.2f} below threshold.",
            ))
            seq += 1
            continue

        redundant_with = _detect_redundancy(agent_type, active_set)
        if redundant_with:
            deduped.append(f"{agent_type} (overlaps {redundant_with})")
            routes.append(AgentRoute(
                agent_id=f"{agent_type}_{route_id}",
                agent_type=agent_type,
                sequence=seq,
                active=False,
                confidence=conf,
                capabilities=caps,
                rationale=f"Deduplicated: high overlap with active agent {redundant_with}.",
                deduped=True,
            ))
            seq += 1
            continue

        if len(active_set) >= _MAX_ROUTE_LENGTH:
            skipped.append(f"{agent_type} (max route length {_MAX_ROUTE_LENGTH} reached)")
            routes.append(AgentRoute(
                agent_id=f"{agent_type}_{route_id}",
                agent_type=agent_type,
                sequence=seq,
                active=False,
                confidence=conf,
                capabilities=caps,
                rationale="Skipped: max route length reached.",
            ))
            seq += 1
            continue

        active_set.add(agent_type)
        routes.append(AgentRoute(
            agent_id=f"{agent_type}_{route_id}",
            agent_type=agent_type,
            sequence=seq,
            active=True,
            confidence=conf,
            capabilities=caps,
            rationale=f"Active: confidence {conf:.2f}. Capabilities: {', '.join(caps[:3])}.",
        ))
        seq += 1

    # Group parallel-safe agents (no data dependency)
    foundation = [a for a in active_set if a in {"analytics_agent", "realtime_agent"}]
    analysis   = [a for a in active_set if a in {"intelligence_agent", "predictive_agent"}]
    synthesis  = [a for a in active_set
                  if a in {"recommendation_agent", "strategy_agent", "adaptive_agent",
                            "operations_agent"}]
    parallel_groups = [g for g in [foundation, analysis, synthesis] if g]

    active_list = [r.agent_type for r in routes if r.active]
    avg_conf    = (
        sum(r.confidence for r in routes if r.active) / len(active_list)
        if active_list else 0.0
    )

    return RoutingPlan(
        route_id=route_id,
        channel_id=channel_id,
        platform=platform,
        routes=routes,
        active_agents=active_list,
        deduped_agents=deduped,
        skipped_agents=skipped,
        parallel_groups=parallel_groups,
        overall_confidence=round(avg_conf, 3),
        urgency_mode=mode,
        explanation=(
            f"Route {route_id}: {len(active_list)} agents active, "
            f"{len(deduped)} deduped, {len(skipped)} skipped. "
            f"Mode: {mode}. "
            f"{len(parallel_groups)} parallel group(s)."
        ),
    )
