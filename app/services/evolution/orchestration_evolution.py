"""
Orchestration Evolution Engine — adaptive pathway optimizer.

Evaluates active orchestration topologies, identifies sequencing inefficiencies,
and proposes replay-safe pathway mutations that improve coordination efficiency.

Design:
  - Pure function: no DB access
  - Topology-aware: respects DAG dependencies between stages
  - Replay-safe: every mutation includes a rollback topology
  - Bounded: max mutations per cycle capped
  - Explainable: pathway changes include rationale and efficiency estimates
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_PATHWAY_MUTATIONS = 4      # cap mutations per evolution cycle
_MIN_EFFICIENCY_GAIN   = 0.05   # suppress mutations below 5% estimated gain
_MIN_CONFIDENCE_GATE   = 0.40
_ANTI_RUNAWAY_DEPTH    = 2      # max nested orchestration evolution depth

# Known topology: layers and their recommended sequencing priority
_LAYER_SEQUENCE_PRIORITY: Dict[str, int] = {
    "realtime_cognitive":  1,
    "operations_queue":    2,
    "predictive_forecast": 3,
    "adaptive_learning":   4,
    "strategy_planning":   5,
    "recommendation_gen":  6,
    "viral_intelligence":  7,
    "audience_prediction": 8,
}

# Dependency constraints: key must run before all values
_TOPOLOGY_DEPS: Dict[str, List[str]] = {
    "realtime_cognitive":  ["predictive_forecast", "strategy_planning", "recommendation_gen"],
    "predictive_forecast": ["strategy_planning"],
    "operations_queue":    ["recommendation_gen"],
    "adaptive_learning":   ["recommendation_gen"],
}


@dataclass
class PathwayMutation:
    mutation_id:       str
    mutation_type:     str        # resequence | parallelize | prune | insert
    target_layer:      str
    description:       str
    before_topology:   List[str]
    after_topology:    List[str]
    efficiency_gain:   float
    rationale:         str
    safe_to_apply:     bool
    rollback_topology: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mutation_id":       self.mutation_id,
            "mutation_type":     self.mutation_type,
            "target_layer":      self.target_layer,
            "description":       self.description,
            "before_topology":   self.before_topology,
            "after_topology":    self.after_topology,
            "efficiency_gain":   round(self.efficiency_gain, 3),
            "rationale":         self.rationale,
            "safe_to_apply":     self.safe_to_apply,
            "rollback_topology": self.rollback_topology,
        }


@dataclass
class OrchestrationEvolution:
    evolution_id:             str
    channel_id:               str
    platform:                 str
    current_topology:         List[str]
    proposed_topology:        List[str]
    mutations:                List[PathwayMutation] = field(default_factory=list)
    total_efficiency_gain:    float = 0.0
    applied_mutations:        int = 0
    suppressed_mutations:     int = 0
    topology_is_optimal:      bool = True
    rollback_available:       bool = True
    confidence:               float = 0.0
    explanation:              str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evolution_id":          self.evolution_id,
            "channel_id":            self.channel_id,
            "platform":              self.platform,
            "current_topology":      self.current_topology,
            "proposed_topology":     self.proposed_topology,
            "mutations":             [m.to_dict() for m in self.mutations],
            "total_efficiency_gain": round(self.total_efficiency_gain, 3),
            "applied_mutations":     self.applied_mutations,
            "suppressed_mutations":  self.suppressed_mutations,
            "topology_is_optimal":   self.topology_is_optimal,
            "rollback_available":    self.rollback_available,
            "confidence":            round(self.confidence, 3),
            "explanation":           self.explanation,
        }


# ── Mutation factories ────────────────────────────────────────────────────────

_mut_counter = 0

def _mid() -> str:
    global _mut_counter
    _mut_counter += 1
    return f"pm_{_mut_counter:04d}"


def _is_dep_safe(layer: str, before: str, topology: List[str]) -> bool:
    """Check that moving `layer` before `before` doesn't break dependencies."""
    deps = _TOPOLOGY_DEPS.get(before, [])
    return layer not in deps


def _generate_mutations(
    topology: List[str],
    ctx: Dict[str, Any],
    confidence: float,
) -> List[PathwayMutation]:
    mutations: List[PathwayMutation] = []
    health    = ctx.get("health_score", 1.0)
    urgency   = ctx.get("urgency", "low")
    velocity  = ctx.get("growth_velocity", "steady")

    # Rule 1: Under health pressure, move operations_queue earlier
    if (health < 0.75
            and "operations_queue" in topology
            and topology.index("operations_queue") > 1):
        before = topology[1]
        if _is_dep_safe("operations_queue", before, topology):
            new_topo = [l for l in topology if l != "operations_queue"]
            new_topo.insert(1, "operations_queue")
            mutations.append(PathwayMutation(
                mutation_id=_mid(),
                mutation_type="resequence",
                target_layer="operations_queue",
                description="Move operations_queue to position 2 for faster health stabilization.",
                before_topology=topology[:],
                after_topology=new_topo,
                efficiency_gain=0.18,
                rationale=(
                    f"Health {health:.0%} < 0.75. operations_queue must execute early "
                    "to stabilize execution capacity before strategic layers run."
                ),
                safe_to_apply=confidence >= _MIN_CONFIDENCE_GATE,
                rollback_topology=topology[:],
            ))

    # Rule 2: Under critical urgency, parallelize realtime + operations
    if (urgency == "critical"
            and "realtime_cognitive" in topology
            and "operations_queue" in topology):
        idx_r = topology.index("realtime_cognitive")
        idx_o = topology.index("operations_queue")
        if abs(idx_r - idx_o) == 1:
            mutations.append(PathwayMutation(
                mutation_id=_mid(),
                mutation_type="parallelize",
                target_layer="realtime_cognitive",
                description="Parallelize realtime_cognitive + operations_queue for critical response.",
                before_topology=topology[:],
                after_topology=topology[:],  # topology unchanged; execution becomes parallel
                efficiency_gain=0.22,
                rationale=(
                    "Critical urgency: these two layers have no data dependency and "
                    "sequential execution wastes ~50ms under time pressure."
                ),
                safe_to_apply=confidence >= _MIN_CONFIDENCE_GATE,
                rollback_topology=topology[:],
            ))

    # Rule 3: Under accelerating velocity, move viral_intelligence earlier
    if (velocity == "accelerating"
            and "viral_intelligence" in topology
            and "strategy_planning" in topology):
        idx_v = topology.index("viral_intelligence")
        idx_s = topology.index("strategy_planning")
        if idx_v > idx_s and _is_dep_safe("viral_intelligence", topology[idx_s], topology):
            new_topo = [l for l in topology if l != "viral_intelligence"]
            new_topo.insert(idx_s, "viral_intelligence")
            mutations.append(PathwayMutation(
                mutation_id=_mid(),
                mutation_type="resequence",
                target_layer="viral_intelligence",
                description="Move viral_intelligence before strategy_planning to feed live momentum.",
                before_topology=topology[:],
                after_topology=new_topo,
                efficiency_gain=0.12,
                rationale=(
                    "Growth is accelerating. Strategy must incorporate viral signals "
                    "before finalizing plans — current sequencing delays this by one stage."
                ),
                safe_to_apply=confidence >= _MIN_CONFIDENCE_GATE,
                rollback_topology=topology[:],
            ))

    # Rule 4: Prune audience_prediction when data quality is insufficient
    data_quality = ctx.get("data_quality_score", 0.5)
    if data_quality < 0.40 and "audience_prediction" in topology:
        new_topo = [l for l in topology if l != "audience_prediction"]
        mutations.append(PathwayMutation(
            mutation_id=_mid(),
            mutation_type="prune",
            target_layer="audience_prediction",
            description="Temporarily prune audience_prediction due to insufficient data quality.",
            before_topology=topology[:],
            after_topology=new_topo,
            efficiency_gain=0.08,
            rationale=(
                f"Data quality score {data_quality:.0%} < 0.40. audience_prediction "
                "outputs are unreliable at this quality level and waste execution budget."
            ),
            safe_to_apply=confidence >= _MIN_CONFIDENCE_GATE,
            rollback_topology=topology[:],
        ))

    return mutations[:_MAX_PATHWAY_MUTATIONS]


# ── Public API ─────────────────────────────────────────────────────────────────

def evolve(
    channel_id: str,
    platform: str,
    current_topology: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
    evolution_depth: int = 0,
) -> OrchestrationEvolution:
    """
    Propose topology mutations to improve orchestration efficiency.
    Returns OrchestrationEvolution (pure, no DB writes).

    Args:
        current_topology: ordered list of active intelligence layers
        evolution_depth:  anti-runaway recursion depth guard
    """
    evolution_id = str(uuid.uuid4())[:8]
    ctx  = context or {}
    conf = ctx.get("base_confidence", 0.60)

    # Anti-runaway guard
    if evolution_depth >= _ANTI_RUNAWAY_DEPTH:
        topology = current_topology or list(_LAYER_SEQUENCE_PRIORITY.keys())
        return OrchestrationEvolution(
            evolution_id=evolution_id,
            channel_id=channel_id,
            platform=platform,
            current_topology=topology,
            proposed_topology=topology,
            topology_is_optimal=True,
            confidence=round(conf, 3),
            explanation=(
                f"Evolution depth {evolution_depth} >= cap {_ANTI_RUNAWAY_DEPTH}. "
                "Orchestration evolution aborted to prevent runaway coordination loop."
            ),
        )

    topology = current_topology or sorted(
        _LAYER_SEQUENCE_PRIORITY.keys(),
        key=lambda l: _LAYER_SEQUENCE_PRIORITY[l],
    )

    mutations = _generate_mutations(topology, ctx, conf)
    safe_muts = [m for m in mutations if m.safe_to_apply]
    suppressed = len(mutations) - len(safe_muts)

    # Build proposed topology from safe resequence/prune mutations
    proposed = topology[:]
    for m in safe_muts:
        if m.mutation_type in ("resequence", "prune"):
            proposed = m.after_topology

    total_gain = sum(m.efficiency_gain for m in safe_muts)
    is_optimal = len(safe_muts) == 0

    logger.debug(
        "[OrchestrationEvolution] id=%s channel=%s mutations=%d suppressed=%d gain=%.2f",
        evolution_id, channel_id, len(safe_muts), suppressed, total_gain,
    )

    return OrchestrationEvolution(
        evolution_id=evolution_id,
        channel_id=channel_id,
        platform=platform,
        current_topology=topology,
        proposed_topology=proposed,
        mutations=mutations,
        total_efficiency_gain=round(total_gain, 3),
        applied_mutations=len(safe_muts),
        suppressed_mutations=suppressed,
        topology_is_optimal=is_optimal,
        rollback_available=True,
        confidence=round(conf, 3),
        explanation=(
            f"Orchestration evolution {evolution_id}: "
            f"{len(safe_muts)} mutation(s) proposed (est. {total_gain:.0%} efficiency gain), "
            f"{suppressed} suppressed. "
            + ("Topology is optimal — no changes needed." if is_optimal
               else f"Proposed: {' → '.join(proposed[:5])}{'...' if len(proposed) > 5 else ''}.")
        ),
    )
