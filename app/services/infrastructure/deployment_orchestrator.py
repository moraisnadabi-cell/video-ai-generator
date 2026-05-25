"""
Deployment Orchestration Layer — service lifecycle and rolling deployment manager.

Coordinates service deployment topology, manages lifecycle state transitions,
supports rolling-update logic with staged rollout, and tracks deployment health
with full rollback capability.

Design:
  - Pure function: no DB access
  - Rollback-safe: every deployment plan includes rollback_version and rollback_steps
  - Topology-aware: deployment order respects service dependencies
  - Controlled rollout: canary → staged → full rollout stages
  - Explainable: every service state transition is reasoned
  - Safety: will not deploy if cluster health below minimum threshold (Part 11)

Part 12 readiness: Kubernetes-ready DeploymentSpec contract exposed as to_dict().
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants (Part 11) ────────────────────────────────────────────────
_MIN_CLUSTER_HEALTH_FOR_DEPLOY = 0.60   # won't deploy below this
_MAX_SIMULTANEOUS_DEPLOYMENTS  = 3      # controlled rollout cap
_CANARY_TRAFFIC_PCT            = 0.05   # 5% canary traffic
_STAGED_TRAFFIC_PCT            = 0.30   # 30% staged traffic

# ── Default service registry ──────────────────────────────────────────────────
_DEFAULT_SERVICES: List[Dict[str, Any]] = [
    {"name": "api_gateway",         "version": "1.4.0", "replicas": 2, "tier": "critical"},
    {"name": "task_worker",         "version": "1.4.0", "replicas": 4, "tier": "high"},
    {"name": "analytics_processor", "version": "1.3.2", "replicas": 2, "tier": "normal"},
    {"name": "cache_service",       "version": "1.2.1", "replicas": 2, "tier": "high"},
    {"name": "event_broker",        "version": "1.1.0", "replicas": 1, "tier": "normal"},
    {"name": "observability",       "version": "1.0.5", "replicas": 1, "tier": "normal"},
]

_DEPLOY_ORDER = {"critical": 0, "high": 1, "normal": 2}


@dataclass
class ServiceDeployment:
    service_name:     str
    current_version:  str
    target_version:   str
    replicas:         int
    status:           str        # healthy | deploying | degraded | failed | rollback
    rollout_stage:    str        # canary | staged | full | stable
    traffic_pct:      float      # 0–1 live traffic fraction
    health_check:     bool
    rollback_version: str
    rollback_steps:   List[str]
    deploy_reason:    str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service_name":    self.service_name,
            "current_version": self.current_version,
            "target_version":  self.target_version,
            "replicas":        self.replicas,
            "status":          self.status,
            "rollout_stage":   self.rollout_stage,
            "traffic_pct":     round(self.traffic_pct, 2),
            "health_check":    self.health_check,
            "rollback_version": self.rollback_version,
            "rollback_steps":  self.rollback_steps,
            "deploy_reason":   self.deploy_reason,
        }


@dataclass
class DeploymentPlan:
    plan_id:            str
    cluster_id:         str
    rollout_strategy:   str    # rolling | blue_green | canary
    service_deployments: List[ServiceDeployment] = field(default_factory=list)
    healthy_services:   List[str] = field(default_factory=list)
    deploying_services: List[str] = field(default_factory=list)
    degraded_services:  List[str] = field(default_factory=list)
    failed_services:    List[str] = field(default_factory=list)
    overall_health:     str = "healthy"   # healthy | degraded | critical
    readiness_score:    float = 1.0
    rollback_available: bool = True
    blocked_reason:     Optional[str] = None
    explanation:        str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id":             self.plan_id,
            "cluster_id":          self.cluster_id,
            "rollout_strategy":    self.rollout_strategy,
            "service_deployments": [s.to_dict() for s in self.service_deployments],
            "healthy_services":    self.healthy_services,
            "deploying_services":  self.deploying_services,
            "degraded_services":   self.degraded_services,
            "failed_services":     self.failed_services,
            "overall_health":      self.overall_health,
            "readiness_score":     round(self.readiness_score, 3),
            "rollback_available":  self.rollback_available,
            "blocked_reason":      self.blocked_reason,
            "explanation":         self.explanation,
        }


# ── Service state resolver ─────────────────────────────────────────────────────

def _resolve_service(
    cfg: Dict[str, Any],
    ctx: Dict[str, Any],
    deploy_count: int,
) -> ServiceDeployment:
    name    = cfg["name"]
    ver     = cfg["version"]
    reps    = cfg.get("replicas", 1)
    health  = ctx.get(f"health_{name}", ctx.get("service_health", 1.0))
    pending = ctx.get(f"deploy_pending_{name}", False)

    if health < 0.40:
        status = "failed"
        stage  = "stable"
        tpct   = 0.0
    elif health < 0.70:
        status = "degraded"
        stage  = "stable"
        tpct   = 1.0
    elif pending and deploy_count < _MAX_SIMULTANEOUS_DEPLOYMENTS:
        status = "deploying"
        stage  = ctx.get(f"rollout_stage_{name}", "canary")
        tpct   = _CANARY_TRAFFIC_PCT if stage == "canary" else (
            _STAGED_TRAFFIC_PCT if stage == "staged" else 1.0
        )
    else:
        status = "healthy"
        stage  = "stable"
        tpct   = 1.0

    target_ver = ctx.get(f"target_version_{name}", ver)

    return ServiceDeployment(
        service_name=name,
        current_version=ver,
        target_version=target_ver,
        replicas=reps,
        status=status,
        rollout_stage=stage,
        traffic_pct=tpct,
        health_check=health > 0.70,
        rollback_version=ver,
        rollback_steps=[
            f"kubectl rollout undo deployment/{name}",
            f"kubectl set image deployment/{name} app={name}:{ver}",
            f"kubectl rollout status deployment/{name}",
        ],
        deploy_reason=(
            "Pending upgrade to " + target_ver if status == "deploying" else
            "Service failed — rollback recommended" if status == "failed" else
            "Service degraded — investigate before deploying" if status == "degraded" else
            "Service healthy and stable"
        ),
    )


# ── Public API ─────────────────────────────────────────────────────────────────

def plan(
    cluster_id: str,
    services: Optional[List[Dict[str, Any]]] = None,
    strategy: str = "rolling",
    context: Optional[Dict[str, Any]] = None,
) -> DeploymentPlan:
    """
    Produce a deployment orchestration plan for the cluster.
    Returns DeploymentPlan (pure, no DB writes).
    """
    plan_id    = str(uuid.uuid4())[:8]
    ctx        = context or {}
    svc_list   = services or _DEFAULT_SERVICES
    cluster_health = ctx.get("cluster_health", 1.0)

    # Safety gate: don't deploy to an unhealthy cluster
    if cluster_health < _MIN_CLUSTER_HEALTH_FOR_DEPLOY:
        return DeploymentPlan(
            plan_id=plan_id,
            cluster_id=cluster_id,
            rollout_strategy=strategy,
            overall_health="critical",
            readiness_score=cluster_health,
            rollback_available=True,
            blocked_reason=(
                f"Cluster health {cluster_health:.0%} below minimum "
                f"{_MIN_CLUSTER_HEALTH_FOR_DEPLOY:.0%} for safe deployment."
            ),
            explanation=(
                f"Deployment blocked: cluster health {cluster_health:.0%} too low. "
                "Resolve infrastructure issues before deploying."
            ),
        )

    # Sort by tier priority
    sorted_svc = sorted(svc_list, key=lambda s: _DEPLOY_ORDER.get(s.get("tier", "normal"), 2))

    deploy_count = 0
    deployments: List[ServiceDeployment] = []
    for svc in sorted_svc:
        sd = _resolve_service(svc, ctx, deploy_count)
        if sd.status == "deploying":
            deploy_count += 1
        deployments.append(sd)

    healthy    = [s.service_name for s in deployments if s.status == "healthy"]
    deploying  = [s.service_name for s in deployments if s.status == "deploying"]
    degraded   = [s.service_name for s in deployments if s.status == "degraded"]
    failed     = [s.service_name for s in deployments if s.status == "failed"]

    total = len(deployments)
    ready = len(healthy) + len(deploying)
    score = ready / max(total, 1)

    overall = "critical" if failed else ("degraded" if degraded else "healthy")

    logger.debug(
        "[DeploymentOrchestrator] plan=%s cluster=%s healthy=%d deploying=%d failed=%d",
        plan_id, cluster_id, len(healthy), len(deploying), len(failed),
    )

    return DeploymentPlan(
        plan_id=plan_id,
        cluster_id=cluster_id,
        rollout_strategy=strategy,
        service_deployments=deployments,
        healthy_services=healthy,
        deploying_services=deploying,
        degraded_services=degraded,
        failed_services=failed,
        overall_health=overall,
        readiness_score=round(score, 3),
        rollback_available=True,
        explanation=(
            f"Deployment plan {plan_id} ({strategy}): "
            f"{len(healthy)} healthy, {len(deploying)} deploying, "
            f"{len(degraded)} degraded, {len(failed)} failed. "
            f"Readiness: {score:.0%}. "
            + (f"FAILED: {', '.join(failed)}. Rollback recommended." if failed else
               f"Cluster deployment {'in progress' if deploying else 'stable'}.")
        ),
    )
