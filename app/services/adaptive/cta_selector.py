"""
CTA Selection Engine.

Determines optimal CTA timing and wording category from historical
retention and engagement signals.  All functions are pure — no DB access.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# CTA wording categories matched to hook/style affinity
_CTA_WORDING: Dict[str, str] = {
    "curiosity":   "reveal-teaser",   # "Segue para descobrir mais"
    "urgency":     "action-now",      # "Comenta AGORA antes que suma"
    "emotional":   "community",       # "Compartilha com quem precisa ouvir isso"
    "question":    "opinion",         # "Comenta o que você acha"
    "story":       "empathy",         # "Salva para quando precisar"
    "educational": "value",           # "Salva para usar depois"
    "number":      "list-save",       # "Salva essa lista"
    "challenge":   "participation",   # "Tenta aí e me conta"
    "unknown":     "generic",         # "Segue o canal"
}

# Platform-specific CTA timing preferences
_PLATFORM_CTA_TIMING: Dict[str, float] = {
    "tiktok":  0.75,   # Earlier CTA — viewers leave fast
    "youtube": 0.82,   # Later is acceptable — longer format
}


@dataclass
class CTASelection:
    timing_pct:      float   # 0–1, position in script (e.g. 0.78 = 78% through)
    timing_label:    str     # "early" | "mid" | "late" | "very_late"
    wording_style:   str     # from _CTA_WORDING values
    confidence:      float
    basis:           str     # "retention_data" | "platform_default"


def _timing_label(pct: float) -> str:
    if pct <= 0.65:  return "early"
    if pct <= 0.75:  return "mid"
    if pct <= 0.87:  return "late"
    return "very_late"


def select(
    signals: List[Dict[str, Any]],
    platform: str,
    hook_style: str = "unknown",
) -> CTASelection:
    """
    Select optimal CTA timing and wording from retention + engagement signals.

    signals: list of learning signal dicts
    platform: "youtube" | "tiktok"
    hook_style: selected hook style (from HookSelector) for wording affinity
    """
    p = platform.lower()
    default_timing = _PLATFORM_TIMING = _PLATFORM_CTA_TIMING.get(p, 0.80)

    # Extract cta_performance signals
    cta_signals = [
        s for s in signals
        if s.get("signal_type") == "cta_performance"
    ]

    best_timing = default_timing
    confidence = 0.50
    basis = "platform_default"

    if cta_signals:
        # signal_value = completion_rate at CTA position (higher = more viewers saw CTA)
        # context.cta_timing_pct = where in video the CTA was placed
        weighted_timing = []
        for s in cta_signals:
            timing = s.get("context", {}).get("cta_timing_pct")
            value  = float(s.get("signal_value", 0))
            if timing is not None and value > 0:
                # Weight higher timing positions by their completion (how many viewers reached them)
                weighted_timing.append((float(timing), value))

        if len(weighted_timing) >= 2:
            # Find the timing that had the highest completion value
            best = max(weighted_timing, key=lambda x: x[1])
            best_timing = round(best[0], 2)
            confidence = min(0.90, 0.60 + len(weighted_timing) * 0.05)
            basis = "retention_data"

            # Slightly earlier than best observed (capture more viewers before they leave)
            best_timing = round(max(0.55, best_timing - 0.05), 2)

    wording = _CTA_WORDING.get(hook_style, _CTA_WORDING["unknown"])

    logger.info(
        "[CTASelector] platform=%s timing=%.2f wording=%s basis=%s",
        p, best_timing, wording, basis,
    )

    return CTASelection(
        timing_pct=best_timing,
        timing_label=_timing_label(best_timing),
        wording_style=wording,
        confidence=confidence,
        basis=basis,
    )
