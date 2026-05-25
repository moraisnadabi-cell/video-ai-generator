"""
Structure Optimizer.

Builds an ideal structural blueprint for the next generated script based on
historical performance signals.  All functions are pure — no DB access.

Output: StructuralBlueprint that describes the recommended script architecture.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Pacing classification thresholds (avg_drop_rate from retention analysis)
_PACING_THRESHOLDS = {
    "fast":   0.5,   # drop rate < 0.5 → content is already fast-paced
    "medium": 1.5,   # drop rate 0.5–1.5
    "slow":   9999,  # drop rate > 1.5 → too slow, needs tightening
}

# Platform-specific structural defaults
_PLATFORM_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "tiktok": {
        "intro_duration_pct":  0.10,   # 10% of video = intro
        "section_count":       3,
        "climax_position_pct": 0.65,
        "transition_density":  "high",
        "emotional_curve":     "spike_early",
    },
    "youtube": {
        "intro_duration_pct":  0.15,
        "section_count":       4,
        "climax_position_pct": 0.70,
        "transition_density":  "medium",
        "emotional_curve":     "build_steady",
    },
}


@dataclass
class StructuralBlueprint:
    """Recommended structure for the next generated script."""
    intro_duration_pct:   float    # fraction of total duration for intro
    section_count:        int      # number of main content sections
    climax_position_pct:  float    # where the highest-value moment should fall
    cta_position_pct:     float    # where the CTA should be inserted
    pacing_style:         str      # fast | medium | slow
    emotional_curve:      str      # spike_early | build_steady | sustained_peak
    transition_density:   str      # high | medium | low
    intro_style:          str      # direct | question | contextual
    emotional_intensity:  str      # low | medium | high
    source_signals:       List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intro_duration_pct":  round(self.intro_duration_pct, 2),
            "section_count":       self.section_count,
            "climax_position_pct": round(self.climax_position_pct, 2),
            "cta_position_pct":    round(self.cta_position_pct, 2),
            "pacing_style":        self.pacing_style,
            "emotional_curve":     self.emotional_curve,
            "transition_density":  self.transition_density,
            "intro_style":         self.intro_style,
            "emotional_intensity": self.emotional_intensity,
            "source_signals":      self.source_signals,
        }


def _classify_pacing(avg_drop_signals: List[float]) -> str:
    if not avg_drop_signals:
        return "medium"
    avg = sum(avg_drop_signals) / len(avg_drop_signals)
    if avg < _PACING_THRESHOLDS["fast"]:
        return "fast"       # retention holds well — keep it fast
    if avg < _PACING_THRESHOLDS["medium"]:
        return "medium"
    return "slow"           # high drop → needs faster pacing


def _classify_emotional_intensity(engagement_signals: List[float]) -> str:
    if not engagement_signals:
        return "medium"
    avg = sum(engagement_signals) / len(engagement_signals)
    if avg > 0.70:  return "high"
    if avg > 0.35:  return "medium"
    return "low"


def _classify_intro_style(hook_performance_signals: List[Dict[str, Any]]) -> str:
    """Infer best intro style from hook performance history."""
    hook_counts: Dict[str, int] = {}
    for s in hook_performance_signals:
        ht = s.get("context", {}).get("hook_type", "unknown")
        hook_counts[ht] = hook_counts.get(ht, 0) + 1
    if not hook_counts:
        return "direct"
    top = max(hook_counts, key=hook_counts.get)  # type: ignore[arg-type]
    mapping = {
        "question":   "question",
        "curiosity":  "contextual",
        "story":      "contextual",
        "urgency":    "direct",
        "emotional":  "direct",
        "educational":"contextual",
        "number":     "direct",
        "challenge":  "direct",
    }
    return mapping.get(top, "direct")


def optimize(
    signals: List[Dict[str, Any]],
    platform: str,
    cta_timing_pct: float = 0.80,
) -> StructuralBlueprint:
    """
    Build a structural blueprint from historical learning signals.

    signals: list of learning signal dicts from performance_memory
    platform: "youtube" | "tiktok"
    cta_timing_pct: recommended CTA position (from CTASelector)
    """
    p = platform.lower()
    defaults = _PLATFORM_DEFAULTS.get(p, _PLATFORM_DEFAULTS["youtube"])
    source_signals: List[str] = []

    # ── Pacing ────────────────────────────────────────────────────────────────
    drop_signals = [
        float(s["signal_value"])
        for s in signals
        if s.get("signal_type") == "retention_quality"
        and s.get("context", {}).get("avg_drop_rate") is not None
    ]
    pacing = _classify_pacing(
        [s.get("context", {}).get("avg_drop_rate", 0) for s in signals
         if s.get("signal_type") == "retention_quality"]
    )
    if drop_signals:
        source_signals.append(f"pacing from {len(drop_signals)} retention signal(s)")

    # ── Emotional intensity ───────────────────────────────────────────────────
    eng_signals = [
        float(s["signal_value"])
        for s in signals
        if s.get("signal_type") == "engagement"
    ]
    emotional_intensity = _classify_emotional_intensity(eng_signals)
    if eng_signals:
        source_signals.append(f"intensity from {len(eng_signals)} engagement signal(s)")

    # ── Intro style ───────────────────────────────────────────────────────────
    hook_signals = [s for s in signals if s.get("signal_type") == "hook_performance"]
    intro_style  = _classify_intro_style(hook_signals)
    if hook_signals:
        source_signals.append(f"intro style from {len(hook_signals)} hook signal(s)")

    # ── Emotional curve ───────────────────────────────────────────────────────
    # If hook confidence is high, spike early (strong opening)
    # Otherwise, build steadily
    hook_retention_avg = (
        sum(float(s["signal_value"]) for s in hook_signals) / len(hook_signals)
        if hook_signals else 0.0
    )
    if hook_retention_avg > 75:
        emotional_curve = "spike_early"
    elif hook_retention_avg > 55:
        emotional_curve = "build_steady"
    else:
        emotional_curve = defaults["emotional_curve"]

    # ── Section count: reduce for fast pacing, increase for slow ─────────────
    section_count = defaults["section_count"]
    if pacing == "fast" and p == "tiktok":
        section_count = max(2, section_count - 1)
    elif pacing == "slow":
        section_count = min(5, section_count + 1)

    if not source_signals:
        source_signals.append("platform defaults (no learning signals yet)")

    logger.info(
        "[StructureOptimizer] platform=%s pacing=%s intensity=%s intro=%s sections=%d",
        p, pacing, emotional_intensity, intro_style, section_count,
    )

    return StructuralBlueprint(
        intro_duration_pct=defaults["intro_duration_pct"],
        section_count=section_count,
        climax_position_pct=defaults["climax_position_pct"],
        cta_position_pct=cta_timing_pct,
        pacing_style=pacing,
        emotional_curve=emotional_curve,
        transition_density=defaults["transition_density"],
        intro_style=intro_style,
        emotional_intensity=emotional_intensity,
        source_signals=source_signals,
    )
