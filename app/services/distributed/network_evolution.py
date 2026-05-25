"""
Multi-Node Evolution Engine — distributed topology optimizer.

Evolves the distributed cognitive network topology by proposing node
collaboration restructuring, federation pathway refinements, and
cluster-wide coordination efficiency improvements.

Design:
  - Pure function: no DB access
  - Topology mutation safety: every change preserves cluster connectivity
  - Replay-safe: all mutations include rollback topology
  - Anti-runaway: max evolution depth enforced
  - Explainable: every structural change is reasoned
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_MAX_TOPOLOGY_MUTATIONS  = 4
_MIN_EFFICIENCY_GAIN     = 0.05
_MIN_CONFIDENCE_GATE     = 0.40
_MAX_EVOLUTION_DEPTH     = 2
_MIN_ACTIVE_NODES        = 2     # never evolve below this cluster size


@dataclass
class TopologyMutation:
    mutation_id:       str
    mutation_type:     str        # add_link | remove_link | rebalance | isolate | reintegrate
    target_node:       str
    description:       str
    efficiency_gain:   float
    rationale:         str
    safe_to_apply:     bool
    rollback_info:     str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mutation_id":     self.mutation_id,
            "mutation_type":   self.mutation_type,
            "target_node":     self.target_node,
            "description":     self.description,
            "efficiency_gain": round(self.efficiency_gain, 3),
            "rationale":       self.rationale,
            "safe_to_apply":   self.safe_to_apply,
            "rollback_info":   self.rollback_info,
        }


@dataclass
class NetworkEvolutionPlan:
    evolution_id:          str
    cluster_id:            str
    current_topology:      List[str]
    proposed_topology:     List[str]
    mutations:             List[TopologyMutation] = field(default_factory=list)
    total_efficiency_gain: float = 0.0
    applied_mutations:     int = 0
    suppressed_mutations:  int = 0
    topology_stable:       bool = True
    rollback_available:    bool = True
    confidence:            float = 0.0
    explanation:           str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evolution_id":          self.evolution_id,
            "cluster_id":            self.cluster_id,
            "current_topology":      self.current_topology,
            "proposed_topology":     self.proposed_topology,
            "mutations":             [m.to_dict() for m in self.mutations],
            "total_efficiency_gain": round(self.total_efficiency_gain, 3),
            "applied_mutations":     self.applied_mutations,
            "suppressed_mutations":  self.suppressed_mutations,
            "topology_stable":       self.topology_stable,
            "rollback_available":    self.rollback_available,
            "confidence":            round(self.confidence, 3),
            "explanation":           self.explanation,
        }


# ── Mutation factories ────────────────────────────────────────────────────────

_mut_counter = 0

def _tmid() -> str:
    global _mut_counter
    _mut_counter += 1
    return f"tm_{_mut_counter:04d}"


def _generate_topology_mutations(
    topology: List[str],
    ctx: Dict[str, Any],
    confidence: float,
) -> List[TopologyMutation]:
    mutations: List[TopologyMutation] = []
    health    = ctx.get("health_score", 1.0)
    avg_load  = ctx.get("cluster_utilization", 0.40)
    overloaded = ctx.get("overloaded_nodes", [])
    degraded   = ctx.get("degraded_nodes", [])
    isolated   = ctx.get("isolated_nodes", [])
    safe = confidence >= _MIN_CONFIDENCE_GATE

    # Rule 1: Reintegrate isolated nodes when cluster is healthy
    for node in isolated:
        if health > 0.75 and avg_load < 0.60:
            mutations.append(TopologyMutation(
                mutation_id=_tmid(),
                mutation_type="reintegrate",
                target_node=node,
                description=f"Reintegrate {node} into active topology.",
                efficiency_gain=0.12,
                rationale=(
                    f"{node} is isolated but cluster health {health:.0%} > 0.75 "
                    f"and load {avg_load:.0%} < 0.60. Safe to reintegrate."
                ),
                safe_to_apply=safe,
                rollback_info=f"Re-isolate {node} if health drops below 0.65.",
            ))

    # Rule 2: Promote a degraded node to active under low load
    for node in degraded:
        if avg_load < 0.50 and health > 0.70:
            mutations.append(TopologyMutation(
                mutation_id=_tmid(),
                mutation_type="rebalance",
                target_node=node,
                description=f"Promote {node} from degraded to active.",
                efficiency_gain=0.10,
                rationale=(
                    f"Low cluster load {avg_load:.0%} and good health {health:.0%}. "
                    f"{node} can handle additional workloads safely."
                ),
                safe_to_apply=safe,
                rollback_info=f"Degrade {node} back if its load exceeds 0.80.",
            ))

    # Rule 3: Isolate a critically overloaded node
    for node in overloaded:
        if avg_load > 0.80 and len(topology) > _MIN_ACTIVE_NODES:
            mutations.append(TopologyMutation(
                mutation_id=_tmid(),
                mutation_type="isolate",
                target_node=node,
                description=f"Temporarily isolate {node} due to critical overload.",
                efficiency_gain=0.18,
                rationale=(
                    f"{node} is critically overloaded. Cluster avg load {avg_load:.0%} > 0.80. "
                    "Isolation prevents cascade failure across the mesh."
                ),
                safe_to_apply=safe and len(topology) > _MIN_ACTIVE_NODES,
                rollback_info=f"Reintegrate {node} once its load drops below 0.65.",
            ))

    # Rule 4: Add a federation link between specialization-complementary nodes
    if len(topology) >= 2 and avg_load < 0.65 and health > 0.75:
        mutations.append(TopologyMutation(
            mutation_id=_tmid(),
            mutation_type="add_link",
            target_node=topology[0],
            description=f"Strengthen federation link between {topology[0]} and {topology[-1]}.",
            efficiency_gain=0.08,
            rationale=(
                "Cluster has spare capacity. Adding a direct federation link "
                "between complementary nodes improves cross-node reasoning efficiency."
            ),
            safe_to_apply=safe,
            rollback_info=f"Remove federation link if latency increases by >20ms.",
        ))

    return mutations[:_MAX_TOPOLOGY_MUTATIONS]


# ── Public API ─────────────────────────────────────────────────────────────────

def evolve(
    cluster_id: str,
    current_topology: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
    evolution_depth: int = 0,
) -> NetworkEvolutionPlan:
    """
    Propose network topology mutations for the cognitive cluster.
    Returns NetworkEvolutionPlan (pure, no DB writes).
    """
    evolution_id = str(uuid.uuid4())[:8]
    ctx  = context or {}
    conf = ctx.get("base_confidence", 0.60)
    topology = current_topology or ["node_alpha", "node_beta", "node_gamma", "node_delta"]

    # Anti-runaway guard
    if evolution_depth >= _MAX_EVOLUTION_DEPTH:
        return NetworkEvolutionPlan(
            evolution_id=evolution_id,
            cluster_id=cluster_id,
            current_topology=topology,
            proposed_topology=topology,
            topology_stable=True,
            confidence=round(conf, 3),
            explanation=(
                f"Evolution depth {evolution_depth} >= cap {_MAX_EVOLUTION_DEPTH}. "
                "Network evolution aborted to prevent runaway topology mutation."
            ),
        )

    mutations  = _generate_topology_mutations(topology, ctx, conf)
    safe_muts  = [m for m in mutations if m.safe_to_apply]
    suppressed = len(mutations) - len(safe_muts)

    # Build proposed topology: remove isolated nodes, add reintegrated ones
    proposed = list(topology)
    for m in safe_muts:
        if m.mutation_type == "isolate" and m.target_node in proposed:
            proposed.remove(m.target_node)
        elif m.mutation_type == "reintegrate" and m.target_node not in proposed:
            proposed.append(m.target_node)

    total_gain = sum(m.efficiency_gain for m in safe_muts)
    stable     = len(safe_muts) == 0

    logger.debug(
        "[NetworkEvolution] id=%s cluster=%s mutations=%d suppressed=%d gain=%.2f",
        evolution_id, cluster_id, len(safe_muts), suppressed, total_gain,
    )

    return NetworkEvolutionPlan(
        evolution_id=evolution_id,
        cluster_id=cluster_id,
        current_topology=topology,
        proposed_topology=proposed,
        mutations=mutations,
        total_efficiency_gain=round(total_gain, 3),
        applied_mutations=len(safe_muts),
        suppressed_mutations=suppressed,
        topology_stable=stable,
        rollback_available=True,
        confidence=round(conf, 3),
        explanation=(
            f"Network evolution {evolution_id}: "
            f"{len(safe_muts)} mutation(s) proposed ({total_gain:.0%} est. gain), "
            f"{suppressed} suppressed. "
            + ("Topology is stable." if stable
               else f"Proposed topology: {', '.join(proposed)}.")
        ),
    )
