"""
Multi-Tenant Isolation — enterprise tenant workload isolation and quota enforcement.

Manages per-tenant resource quotas, enforces isolation boundaries, and prevents
one tenant from impacting shared infrastructure. Supports tiered service levels
with explainable quota decisions.

Design:
  - Pure function: no DB access
  - Quota-aware: every dimension (tasks, API calls, storage) has hard limits
  - Tiered: free | starter | pro | enterprise quotas pre-defined
  - Replay-safe: allocation decisions are deterministic given the same request
  - Explainable: enforcement action includes full rationale
  - Anti-interference: isolation_active flag triggers workload quarantine
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Tier quota definitions ────────────────────────────────────────────────────
_TIER_QUOTAS: Dict[str, Dict[str, float]] = {
    "free":       {"max_tasks_per_min": 5,   "max_concurrent_tasks": 2,  "max_storage_gb": 1.0,  "max_api_calls_per_hour": 100},
    "starter":    {"max_tasks_per_min": 20,  "max_concurrent_tasks": 5,  "max_storage_gb": 10.0, "max_api_calls_per_hour": 500},
    "pro":        {"max_tasks_per_min": 60,  "max_concurrent_tasks": 15, "max_storage_gb": 50.0, "max_api_calls_per_hour": 2000},
    "enterprise": {"max_tasks_per_min": 200, "max_concurrent_tasks": 50, "max_storage_gb": 500.0,"max_api_calls_per_hour": 10000},
}

# Throttle when resource usage exceeds this fraction of quota
_THROTTLE_THRESHOLD = 0.85
# Reject when usage exceeds this fraction
_REJECT_THRESHOLD   = 0.98

_ISOLATION_VIOLATION_TYPES = {
    "quota_exceeded",
    "burst_abuse",
    "cross_tenant_access",
    "rate_limit_breach",
}


@dataclass
class TenantAllocationResult:
    allocation_id:       str
    tenant_id:           str
    cluster_id:          str
    tier:                str
    quota_limits:        Dict[str, float]
    allocated_resources: Dict[str, float]
    quota_saturation:    Dict[str, float]   # 0–1 per dimension
    enforcement_action:  str                # allow | throttle | reject | isolate
    violation_flags:     List[str]
    isolation_active:    bool
    rate_limit_headers:  Dict[str, str]     # X-RateLimit-* headers (Part 11)
    explanation:         str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "allocation_id":       self.allocation_id,
            "tenant_id":           self.tenant_id,
            "cluster_id":          self.cluster_id,
            "tier":                self.tier,
            "quota_limits":        self.quota_limits,
            "allocated_resources": self.allocated_resources,
            "quota_saturation":    {k: round(v, 3) for k, v in self.quota_saturation.items()},
            "enforcement_action":  self.enforcement_action,
            "violation_flags":     self.violation_flags,
            "isolation_active":    self.isolation_active,
            "rate_limit_headers":  self.rate_limit_headers,
            "explanation":         self.explanation,
        }


# ── Public API ─────────────────────────────────────────────────────────────────

def allocate(
    tenant_id: str,
    cluster_id: str,
    tier: str = "starter",
    requested: Optional[Dict[str, float]] = None,
    current_usage: Optional[Dict[str, float]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> TenantAllocationResult:
    """
    Evaluate a tenant's resource request against their quota.
    Returns TenantAllocationResult (pure, no DB writes).

    Args:
        requested:     {dimension: requested_amount}
        current_usage: {dimension: current_usage_fraction_of_quota}
    """
    allocation_id = str(uuid.uuid4())[:8]
    ctx = context or {}

    tier_key = tier if tier in _TIER_QUOTAS else "starter"
    limits   = _TIER_QUOTAS[tier_key].copy()

    req = requested or {
        "max_tasks_per_min":       ctx.get("requested_tasks", 5.0),
        "max_concurrent_tasks":    ctx.get("requested_concurrent", 2.0),
        "max_storage_gb":          ctx.get("requested_storage", 0.5),
        "max_api_calls_per_hour":  ctx.get("requested_api_calls", 50.0),
    }

    usage = current_usage or {k: ctx.get(f"usage_{k}", 0.30) for k in limits}

    saturation: Dict[str, float] = {}
    violations: List[str] = []
    allocated:  Dict[str, float] = {}

    max_sat = 0.0
    for dim, limit in limits.items():
        current_frac = usage.get(dim, 0.0)
        requested_units = req.get(dim, 0.0)
        new_frac = current_frac + (requested_units / max(limit, 1))
        sat = min(new_frac, 1.0)
        saturation[dim] = sat
        max_sat = max(max_sat, sat)

        if sat >= _REJECT_THRESHOLD:
            violations.append(f"quota_exceeded:{dim}")
        allocated[dim] = min(requested_units, limit * (1.0 - current_frac))

    # Determine enforcement action
    has_critical = any(v.startswith("quota_exceeded") for v in violations)
    if has_critical:
        action = "reject"
    elif max_sat >= _THROTTLE_THRESHOLD:
        action = "throttle"
    else:
        action = "allow"

    # Isolation: activate if multiple violations or burst abuse
    isolation = len(violations) >= 2 or "burst_abuse" in violations

    # Rate limit headers (RFC 6585 compatible)
    rl_headers = {
        "X-RateLimit-Tier":      tier_key,
        "X-RateLimit-Action":    action,
        "X-RateLimit-Remaining": str(max(0, int(limits["max_tasks_per_min"] * (1 - saturation.get("max_tasks_per_min", 0))))),
        "X-RateLimit-Reset":     "60",
    }

    logger.debug(
        "[TenantIsolation] alloc=%s tenant=%s tier=%s action=%s sat=%.2f violations=%d",
        allocation_id, tenant_id, tier_key, action, max_sat, len(violations),
    )

    return TenantAllocationResult(
        allocation_id=allocation_id,
        tenant_id=tenant_id,
        cluster_id=cluster_id,
        tier=tier_key,
        quota_limits=limits,
        allocated_resources=allocated,
        quota_saturation=saturation,
        enforcement_action=action,
        violation_flags=violations,
        isolation_active=isolation,
        rate_limit_headers=rl_headers,
        explanation=(
            f"Tenant '{tenant_id}' ({tier_key}): action={action}. "
            f"Max saturation: {max_sat:.0%}. "
            f"{len(violations)} violation(s): {', '.join(violations) or 'none'}. "
            + ("ISOLATION ACTIVE." if isolation else "Isolation inactive.")
        ),
    )
