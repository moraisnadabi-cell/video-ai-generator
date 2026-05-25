"""
Resource Coordinator — operational capacity allocation engine.

Allocates API quotas, concurrency slots, and rate-limited resources
across competing execution workflows. Prevents overload and ensures
fair distribution among channels.

Design:
  - Pure capacity model: no DB access
  - Provider-aware rate limits
  - Adaptive allocation based on current load
  - Overload prevention with hard limits
  - Explainable allocation decisions
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Provider rate limits (requests per minute) ────────────────────────────────
_PROVIDER_LIMITS: Dict[str, int] = {
    "openai":    60,
    "anthropic": 50,
    "tiktok":    300,
    "youtube":   100,
    "instagram": 200,
    "internal":  1000,
}

# Hard caps per channel per minute
_MAX_REQUESTS_PER_CHANNEL = 20
_OVERLOAD_THRESHOLD       = 0.85   # fraction of provider limit
_RESERVE_FRACTION         = 0.10   # always reserve 10% for critical tasks


@dataclass
class ProviderBucket:
    provider:         str
    limit_per_minute: int
    allocated:        int          # currently committed requests/min
    reserved:         int          # reserved for critical tasks
    available:        int          # available for new allocation
    utilization:      float        # 0.0–1.0
    is_overloaded:    bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider":         self.provider,
            "limit_per_minute": self.limit_per_minute,
            "allocated":        self.allocated,
            "reserved":         self.reserved,
            "available":        self.available,
            "utilization":      round(self.utilization, 3),
            "is_overloaded":    self.is_overloaded,
        }


@dataclass
class ChannelAllocation:
    channel_id:          str
    platform:            str
    requests_granted:    int
    requests_limit:      int
    provider_buckets:    List[str]       # providers this channel can use
    priority_level:      str             # critical | high | medium | low
    throttle_active:     bool
    rationale:           str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":       self.channel_id,
            "platform":         self.platform,
            "requests_granted": self.requests_granted,
            "requests_limit":   self.requests_limit,
            "provider_buckets": self.provider_buckets,
            "priority_level":   self.priority_level,
            "throttle_active":  self.throttle_active,
            "rationale":        self.rationale,
        }


@dataclass
class ResourceSnapshot:
    provider_buckets:     List[ProviderBucket]
    channel_allocations:  List[ChannelAllocation]
    total_channels:       int
    overloaded_providers: List[str]
    global_utilization:   float
    is_globally_overloaded: bool
    explanation:          str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_buckets":       [b.to_dict() for b in self.provider_buckets],
            "channel_allocations":    [c.to_dict() for c in self.channel_allocations],
            "total_channels":         self.total_channels,
            "overloaded_providers":   self.overloaded_providers,
            "global_utilization":     round(self.global_utilization, 3),
            "is_globally_overloaded": self.is_globally_overloaded,
            "explanation":            self.explanation,
        }


# ── Allocation logic ──────────────────────────────────────────────────────────

def _platform_providers(platform: str) -> List[str]:
    mapping = {
        "tiktok":    ["tiktok", "anthropic", "internal"],
        "youtube":   ["youtube", "anthropic", "internal"],
        "instagram": ["instagram", "anthropic", "internal"],
    }
    return mapping.get(platform.lower(), ["anthropic", "internal"])


def _priority_weight(priority: str) -> float:
    return {"critical": 1.0, "high": 0.75, "medium": 0.50, "low": 0.25}.get(priority, 0.50)


# ── Public API ────────────────────────────────────────────────────────────────

def allocate(
    channel_requests: List[Dict[str, Any]],
    current_load: Optional[Dict[str, int]] = None,
) -> ResourceSnapshot:
    """
    Allocate operational capacity across channels and providers.
    Returns ResourceSnapshot (pure, no DB writes).

    Args:
        channel_requests: [{"channel_id": str, "platform": str, "priority": str,
                            "requested_rpm": int}]
        current_load: {provider: current_committed_rpm}
    """
    load = current_load or {}

    # Build provider buckets
    provider_buckets: Dict[str, ProviderBucket] = {}
    for provider, limit in _PROVIDER_LIMITS.items():
        current = load.get(provider, 0)
        reserved = int(limit * _RESERVE_FRACTION)
        effective_limit = limit - reserved
        available = max(0, effective_limit - current)
        utilization = current / limit if limit > 0 else 0.0
        provider_buckets[provider] = ProviderBucket(
            provider=provider,
            limit_per_minute=limit,
            allocated=current,
            reserved=reserved,
            available=available,
            utilization=utilization,
            is_overloaded=utilization >= _OVERLOAD_THRESHOLD,
        )

    # Allocate per channel, sorted by priority
    sorted_requests = sorted(
        channel_requests,
        key=lambda r: _priority_weight(r.get("priority", "medium")),
        reverse=True,
    )

    allocations: List[ChannelAllocation] = []
    # Track how much we've granted per provider this round
    granted_per_provider: Dict[str, int] = {p: 0 for p in _PROVIDER_LIMITS}

    for req in sorted_requests:
        channel_id  = req.get("channel_id", "unknown")
        platform    = req.get("platform", "internal")
        priority    = req.get("priority", "medium")
        requested   = min(req.get("requested_rpm", 10), _MAX_REQUESTS_PER_CHANNEL)
        providers   = _platform_providers(platform)

        # Check if any required provider is overloaded
        overloaded_for_channel = [
            p for p in providers
            if provider_buckets[p].is_overloaded if p in provider_buckets
        ]
        throttle = bool(overloaded_for_channel)

        # Determine how much we can grant
        if throttle and priority not in ("critical",):
            granted = int(requested * 0.30)   # reduce to 30% under overload
        else:
            granted = requested

        # Deduct from provider buckets
        for p in providers:
            if p in provider_buckets:
                bucket = provider_buckets[p]
                per_provider_cost = max(1, granted // len(providers))
                actual = min(per_provider_cost, bucket.available - granted_per_provider.get(p, 0))
                granted_per_provider[p] = granted_per_provider.get(p, 0) + max(0, actual)
                bucket.allocated += max(0, actual)
                bucket.available = max(0, bucket.available - actual)
                bucket.utilization = bucket.allocated / bucket.limit_per_minute

        rationale = (
            f"Granted {granted}/{requested} rpm. "
            + (f"Throttled: {overloaded_for_channel} overloaded." if throttle else "No throttling.")
        )

        allocations.append(ChannelAllocation(
            channel_id=channel_id,
            platform=platform,
            requests_granted=granted,
            requests_limit=_MAX_REQUESTS_PER_CHANNEL,
            provider_buckets=providers,
            priority_level=priority,
            throttle_active=throttle,
            rationale=rationale,
        ))

    overloaded = [b.provider for b in provider_buckets.values() if b.is_overloaded]
    if provider_buckets:
        global_util = sum(b.utilization for b in provider_buckets.values()) / len(provider_buckets)
    else:
        global_util = 0.0

    return ResourceSnapshot(
        provider_buckets=list(provider_buckets.values()),
        channel_allocations=allocations,
        total_channels=len(allocations),
        overloaded_providers=overloaded,
        global_utilization=global_util,
        is_globally_overloaded=global_util >= _OVERLOAD_THRESHOLD,
        explanation=(
            f"Resource allocation: {len(allocations)} channels, "
            f"{len(overloaded)} overloaded providers. "
            f"Global utilization: {global_util:.0%}."
            + (" OVERLOADED — apply backpressure." if global_util >= _OVERLOAD_THRESHOLD else "")
        ),
    )
