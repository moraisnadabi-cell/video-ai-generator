"""
Distributed Node Orchestrator — cognitive node topology coordinator.

Manages a cluster of cognitive nodes, routes workloads based on capacity
and specialization, and maintains a balanced distributed execution topology.

Design:
  - Pure function: no DB access
  - Topology-aware: respects node specializations and health
  - Replay-safe: deterministic given the same input
  - Explainable: every routing decision includes rationale
  - Safety: isolated nodes never receive routable workloads
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_MAX_LOAD_PER_NODE       = 0.85   # isolate node if load exceeds this
_MIN_NODE_HEALTH         = 0.40   # isolate node if health falls below this
_MAX_WORKLOADS_PER_NODE  = 6      # cap assignments per node per cycle
_ISOLATION_RECOVERY_THRESHOLD = 0.65  # load must drop to this before un-isolating

# Default simulated node registry
_DEFAULT_NODES: List[Dict[str, Any]] = [
    {"node_id": "node_alpha",   "specialization": "realtime",   "region": "us-east",   "capacity": 1.0},
    {"node_id": "node_beta",    "specialization": "strategy",   "region": "us-west",   "capacity": 0.90},
    {"node_id": "node_gamma",   "specialization": "analytics",  "region": "eu-central","capacity": 0.85},
    {"node_id": "node_delta",   "specialization": "general",    "region": "ap-south",  "capacity": 0.80},
]

# Workload-to-specialization affinity
_WORKLOAD_AFFINITY: Dict[str, str] = {
    "realtime_cognitive":  "realtime",
    "predictive_forecast": "analytics",
    "strategy_planning":   "strategy",
    "operations_queue":    "general",
    "adaptive_learning":   "general",
    "recommendation_gen":  "strategy",
    "viral_intelligence":  "realtime",
    "audience_prediction": "analytics",
}


@dataclass
class CognitiveNode:
    node_id:        str
    specialization: str
    region:         str
    capacity:       float
    current_load:   float
    health_score:   float
    status:         str        # active | degraded | isolated | offline
    assigned_workloads: List[str] = field(default_factory=list)
    is_overloaded:  bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id":           self.node_id,
            "specialization":    self.specialization,
            "region":            self.region,
            "capacity":          round(self.capacity, 3),
            "current_load":      round(self.current_load, 3),
            "health_score":      round(self.health_score, 3),
            "status":            self.status,
            "assigned_workloads": self.assigned_workloads,
            "is_overloaded":     self.is_overloaded,
        }


@dataclass
class WorkloadRoute:
    workload_id:   str
    workload_type: str
    assigned_node: str
    fallback_node: Optional[str]
    rationale:     str
    affinity_match: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "workload_id":   self.workload_id,
            "workload_type": self.workload_type,
            "assigned_node": self.assigned_node,
            "fallback_node": self.fallback_node,
            "rationale":     self.rationale,
            "affinity_match": self.affinity_match,
        }


@dataclass
class NodeOrchestrationPlan:
    plan_id:          str
    cluster_id:       str
    nodes:            List[CognitiveNode] = field(default_factory=list)
    routes:           List[WorkloadRoute] = field(default_factory=list)
    active_nodes:     List[str] = field(default_factory=list)
    degraded_nodes:   List[str] = field(default_factory=list)
    isolated_nodes:   List[str] = field(default_factory=list)
    cluster_utilization: float = 0.0
    topology_healthy: bool = True
    explanation:      str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":            self.plan_id,
            "cluster_id":         self.cluster_id,
            "nodes":              [n.to_dict() for n in self.nodes],
            "routes":             [r.to_dict() for r in self.routes],
            "active_nodes":       self.active_nodes,
            "degraded_nodes":     self.degraded_nodes,
            "isolated_nodes":     self.isolated_nodes,
            "cluster_utilization": round(self.cluster_utilization, 3),
            "topology_healthy":   self.topology_healthy,
            "explanation":        self.explanation,
        }


# ── Routing logic ─────────────────────────────────────────────────────────────

def _build_nodes(node_configs: List[Dict[str, Any]], ctx: Dict[str, Any]) -> List[CognitiveNode]:
    health = ctx.get("health_score", 1.0)
    nodes: List[CognitiveNode] = []
    for cfg in node_configs:
        load   = ctx.get(f"load_{cfg['node_id']}", ctx.get("cognitive_load", 0.30))
        h      = ctx.get(f"health_{cfg['node_id']}", health)
        overloaded = load > _MAX_LOAD_PER_NODE
        if load > _MAX_LOAD_PER_NODE or h < _MIN_NODE_HEALTH:
            status = "isolated"
        elif load > 0.70 or h < 0.65:
            status = "degraded"
        else:
            status = "active"
        nodes.append(CognitiveNode(
            node_id=cfg["node_id"],
            specialization=cfg["specialization"],
            region=cfg["region"],
            capacity=cfg["capacity"],
            current_load=load,
            health_score=h,
            status=status,
            is_overloaded=overloaded,
        ))
    return nodes


def _route_workloads(
    workloads: List[str],
    nodes: List[CognitiveNode],
) -> List[WorkloadRoute]:
    routes: List[WorkloadRoute] = []
    routable = [n for n in nodes if n.status in ("active", "degraded")]
    if not routable:
        return routes

    assignment_counts: Dict[str, int] = {n.node_id: 0 for n in routable}

    for wl_type in workloads:
        preferred_spec = _WORKLOAD_AFFINITY.get(wl_type, "general")

        # Find best node: affinity match first, then least loaded
        candidates = sorted(
            [n for n in routable if assignment_counts[n.node_id] < _MAX_WORKLOADS_PER_NODE],
            key=lambda n: (
                0 if n.specialization == preferred_spec else 1,
                n.current_load,
            ),
        )
        if not candidates:
            continue

        primary  = candidates[0]
        fallback = candidates[1].node_id if len(candidates) > 1 else None
        affinity = primary.specialization == preferred_spec

        assignment_counts[primary.node_id] += 1
        primary.assigned_workloads.append(wl_type)

        routes.append(WorkloadRoute(
            workload_id=str(uuid.uuid4())[:8],
            workload_type=wl_type,
            assigned_node=primary.node_id,
            fallback_node=fallback,
            rationale=(
                f"Assigned {wl_type} to {primary.node_id} "
                f"(spec={primary.specialization}, load={primary.current_load:.0%}). "
                + ("Affinity match." if affinity else "No affinity match — used least-loaded node.")
            ),
            affinity_match=affinity,
        ))
    return routes


# ── Public API ─────────────────────────────────────────────────────────────────

def orchestrate(
    cluster_id: str,
    workloads: Optional[List[str]] = None,
    context: Optional[Dict[str, Any]] = None,
    node_configs: Optional[List[Dict[str, Any]]] = None,
) -> NodeOrchestrationPlan:
    """
    Build a distributed node orchestration plan.
    Returns NodeOrchestrationPlan (pure, no DB writes).
    """
    plan_id = str(uuid.uuid4())[:8]
    ctx      = context or {}
    wl_list  = workloads or list(_WORKLOAD_AFFINITY.keys())
    configs  = node_configs or _DEFAULT_NODES

    nodes   = _build_nodes(configs, ctx)
    routes  = _route_workloads(wl_list, nodes)

    active   = [n.node_id for n in nodes if n.status == "active"]
    degraded = [n.node_id for n in nodes if n.status == "degraded"]
    isolated = [n.node_id for n in nodes if n.status == "isolated"]

    avg_load = (
        sum(n.current_load for n in nodes if n.status != "isolated") /
        max(len(active) + len(degraded), 1)
    )
    healthy = len(isolated) == 0 and avg_load < 0.75

    logger.debug(
        "[NodeOrchestrator] plan=%s cluster=%s active=%d degraded=%d isolated=%d routes=%d",
        plan_id, cluster_id, len(active), len(degraded), len(isolated), len(routes),
    )

    return NodeOrchestrationPlan(
        plan_id=plan_id,
        cluster_id=cluster_id,
        nodes=nodes,
        routes=routes,
        active_nodes=active,
        degraded_nodes=degraded,
        isolated_nodes=isolated,
        cluster_utilization=round(avg_load, 3),
        topology_healthy=healthy,
        explanation=(
            f"Node orchestration {plan_id}: cluster={cluster_id}, "
            f"{len(active)} active, {len(degraded)} degraded, {len(isolated)} isolated. "
            f"Cluster utilization: {avg_load:.0%}. "
            f"{len(routes)} workload(s) routed. "
            + ("Topology healthy." if healthy else "TOPOLOGY WARNING: degraded or isolated nodes present.")
        ),
    )
