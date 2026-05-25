"""
Hook Selection Engine.

Ranks historical hook performance signals and selects the best hook style
for the next generated script.  All functions are pure — no DB access.

Supported hook styles (aligned with hook_analyzer taxonomy):
  curiosity | question | urgency | emotional | story |
  number | educational | challenge | unknown
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Platform affinity weights — some hook styles perform structurally better per platform
_PLATFORM_AFFINITY: Dict[str, Dict[str, float]] = {
    "tiktok": {
        "curiosity":   1.15,
        "urgency":     1.10,
        "emotional":   1.10,
        "question":    1.05,
        "story":       0.95,
        "educational": 0.85,
        "number":      1.00,
        "challenge":   1.05,
        "unknown":     1.00,
    },
    "youtube": {
        "educational": 1.15,
        "number":      1.10,
        "story":       1.10,
        "curiosity":   1.05,
        "question":    1.05,
        "emotional":   1.00,
        "urgency":     0.95,
        "challenge":   1.00,
        "unknown":     1.00,
    },
}

# Baseline expected early retention per hook type (from hook_analyzer._HOOK_BASELINE)
_BASELINE: Dict[str, float] = {
    "question":    75.0,
    "number":      72.0,
    "curiosity":   78.0,
    "urgency":     70.0,
    "emotional":   68.0,
    "challenge":   65.0,
    "story":       63.0,
    "educational": 60.0,
    "unknown":     55.0,
}


@dataclass
class HookSelection:
    hook_style:     str
    confidence:     float    # 0–1
    score:          float    # composite score
    basis:          str      # "historical_data" | "platform_default" | "insufficient_data"
    ranked_hooks:   List[Dict[str, Any]]


def select(
    signals: List[Dict[str, Any]],
    platform: str,
    min_samples: int = 2,
) -> HookSelection:
    """
    Select the best hook style from historical learning signals.

    signals: list of dicts with keys:
      signal_type == "hook_performance"
      signal_value: float (early retention %, 0–100)
      context.hook_type: str
    platform: "youtube" | "tiktok"
    min_samples: minimum signals per hook type to trust the data
    """
    p = platform.lower()
    affinity = _PLATFORM_AFFINITY.get(p, _PLATFORM_AFFINITY["youtube"])

    # Aggregate hook_performance signals by hook_type
    from collections import defaultdict
    by_hook: Dict[str, List[float]] = defaultdict(list)
    for s in signals:
        if s.get("signal_type") != "hook_performance":
            continue
        hook_type = s.get("context", {}).get("hook_type", "unknown")
        by_hook[hook_type].append(float(s.get("signal_value", 0)))

    ranked: List[Dict[str, Any]] = []

    for hook_type, retentions in by_hook.items():
        if len(retentions) < min_samples:
            continue
        avg_ret = sum(retentions) / len(retentions)
        baseline = _BASELINE.get(hook_type, 55.0)
        delta = avg_ret - baseline
        aff   = affinity.get(hook_type, 1.0)
        # Composite: raw performance × platform affinity, normalised 0–1
        composite = min(1.0, (avg_ret / 100) * aff)
        ranked.append({
            "hook_type":    hook_type,
            "avg_retention": round(avg_ret, 1),
            "delta":         round(delta, 1),
            "sample_count":  len(retentions),
            "composite":     round(composite, 3),
        })

    ranked.sort(key=lambda x: x["composite"], reverse=True)

    if ranked:
        top = ranked[0]
        confidence = min(0.95, 0.50 + top["sample_count"] * 0.05)
        logger.info(
            "[HookSelector] platform=%s top_hook=%s composite=%.3f samples=%d",
            p, top["hook_type"], top["composite"], top["sample_count"],
        )
        return HookSelection(
            hook_style=top["hook_type"],
            confidence=confidence,
            score=top["composite"],
            basis="historical_data",
            ranked_hooks=ranked,
        )

    # Fallback: pick platform-preferred hook by affinity alone
    best_default = max(affinity, key=affinity.get)  # type: ignore[arg-type]
    logger.info("[HookSelector] platform=%s insufficient_data — default=%s", p, best_default)
    return HookSelection(
        hook_style=best_default,
        confidence=0.40,
        score=affinity[best_default],
        basis="platform_default",
        ranked_hooks=[],
    )
