"""
Adaptive Script Engine.

Coordinates the pure adaptive services (hook_selector, cta_selector,
structure_optimizer, prompt_optimizer) to produce a single AdaptiveParameters
object that can be passed to ai_script.generate_script().

This module contains no DB access — all signal data is passed in as plain
dicts fetched by the caller (route or refresh-learning task).

Usage:
    signals = await performance_memory.get_channel_signals(channel_id, db)
    params  = build(signals, platform="tiktok", channel_id="abc")
    # Then pass params to ai_script.generate_script(..., adaptive_params=params.to_dict())
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.services.adaptive.hook_selector      import select as select_hook
from app.services.adaptive.cta_selector       import select as select_cta
from app.services.adaptive.structure_optimizer import optimize as optimize_structure
from app.services.adaptive.prompt_optimizer    import optimize as optimize_prompt, OptimizedPrompt

logger = logging.getLogger(__name__)


@dataclass
class AdaptiveParameters:
    """Fully resolved adaptive settings for one script generation."""
    hook_style:           str
    hook_confidence:      float
    intro_style:          str
    pacing_style:         str
    emotional_intensity:  str
    cta_timing_pct:       float
    cta_timing_label:     str
    cta_wording_style:    str
    ideal_duration_range: Optional[str]   # e.g. "31–60s" or None
    prompt_modifiers:     List[str]       # human-readable list of applied modifiers
    source_signals:       List[str]       # which signals drove this adaptation
    version_hash:         str             # prompt version for change tracking

    def to_dict(self) -> Dict[str, Any]:
        """Serialisable form passed to ai_script.generate_script()."""
        return {
            "hook_style":           self.hook_style,
            "hook_confidence":      self.hook_confidence,
            "intro_style":          self.intro_style,
            "pacing_style":         self.pacing_style,
            "emotional_intensity":  self.emotional_intensity,
            "cta_timing_pct":       self.cta_timing_pct,
            "cta_timing_label":     self.cta_timing_label,
            "cta_wording_style":    self.cta_wording_style,
            "ideal_duration_range": self.ideal_duration_range,
            "prompt_modifiers":     self.prompt_modifiers,
            "source_signals":       self.source_signals,
            "version_hash":         self.version_hash,
        }


# ── Core builder ──────────────────────────────────────────────────────────────

def build(
    signals: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
    ideal_duration_min: Optional[int] = None,
    ideal_duration_max: Optional[int] = None,
) -> AdaptiveParameters:
    """
    Build AdaptiveParameters from historical learning signals.

    signals:  list of signal dicts from performance_memory.get_channel_signals()
    platform: "youtube" | "tiktok"
    """
    p = platform.lower()

    # ── 1. Hook selection ─────────────────────────────────────────────────────
    hook_sel = select_hook(signals, p)

    # ── 2. CTA selection ──────────────────────────────────────────────────────
    cta_sel = select_cta(signals, p, hook_style=hook_sel.hook_style)

    # ── 3. Structure optimisation ─────────────────────────────────────────────
    blueprint = optimize_structure(signals, p, cta_timing_pct=cta_sel.timing_pct)

    # ── 4. Prompt optimisation ────────────────────────────────────────────────
    # Build a representative base prompt to derive the version hash from
    representative_prompt = (
        f"[{p}] hook={hook_sel.hook_style} pacing={blueprint.pacing_style} "
        f"cta={cta_sel.timing_label} intensity={blueprint.emotional_intensity}"
    )
    optimized = optimize_prompt(
        base_prompt=representative_prompt,
        hook_style=hook_sel.hook_style,
        hook_confidence=hook_sel.confidence,
        pacing_style=blueprint.pacing_style,
        cta_timing_label=cta_sel.timing_label,
        cta_wording_style=cta_sel.wording_style,
        emotional_intensity=blueprint.emotional_intensity,
    )

    # ── 5. Duration range string ──────────────────────────────────────────────
    ideal_range: Optional[str] = None
    if ideal_duration_min and ideal_duration_max:
        ideal_range = f"{ideal_duration_min}–{ideal_duration_max}s"

    # ── 6. Aggregate source signals ───────────────────────────────────────────
    all_sources = (
        [f"hook basis: {hook_sel.basis}"]
        + [f"cta basis: {cta_sel.basis}"]
        + blueprint.source_signals
    )

    logger.info(
        "[AdaptiveScriptEngine] channel=%s platform=%s hook=%s(%.2f) "
        "pacing=%s cta=%.2f intensity=%s hash=%s",
        channel_id, p,
        hook_sel.hook_style, hook_sel.confidence,
        blueprint.pacing_style,
        cta_sel.timing_pct,
        blueprint.emotional_intensity,
        optimized.version_hash,
    )

    return AdaptiveParameters(
        hook_style=hook_sel.hook_style,
        hook_confidence=hook_sel.confidence,
        intro_style=blueprint.intro_style,
        pacing_style=blueprint.pacing_style,
        emotional_intensity=blueprint.emotional_intensity,
        cta_timing_pct=cta_sel.timing_pct,
        cta_timing_label=cta_sel.timing_label,
        cta_wording_style=cta_sel.wording_style,
        ideal_duration_range=ideal_range,
        prompt_modifiers=optimized.modifiers_applied,
        source_signals=all_sources,
        version_hash=optimized.version_hash,
    )


# ── Refresh helper (used by /refresh-learning endpoint) ──────────────────────

def build_refresh_summary(
    old_profile: Dict[str, Any],
    new_params: AdaptiveParameters,
) -> Dict[str, Any]:
    """Return a dict summarising what changed between cycles."""
    changes = []
    if old_profile.get("preferred_hook_type") != new_params.hook_style:
        changes.append(
            f"hook: {old_profile.get('preferred_hook_type')} → {new_params.hook_style}"
        )
    if old_profile.get("pacing_style") != new_params.pacing_style:
        changes.append(
            f"pacing: {old_profile.get('pacing_style')} → {new_params.pacing_style}"
        )
    old_cta = round(old_profile.get("cta_timing_pct", 0), 2)
    new_cta = round(new_params.cta_timing_pct, 2)
    if abs(old_cta - new_cta) >= 0.05:
        changes.append(f"cta_timing: {old_cta:.0%} → {new_cta:.0%}")
    return {"changes": changes, "total_changes": len(changes)}
