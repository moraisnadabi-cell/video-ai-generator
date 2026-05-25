"""
Variant Generator.

Produces N deterministic variant configurations for a controlled experiment.
Varies ONE primary dimension (hook_style, pacing, cta_timing) for clean A/B tests,
or multiple dimensions for exploratory multi_dimension experiments.

All functions are pure — no DB access.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_ALL_HOOKS    = ["question", "number", "curiosity", "urgency", "emotional",
                 "challenge", "story", "educational"]
_PACING_CYCLE = ["fast", "medium", "slow"]
_INTENSITY_CYCLE = ["low", "medium", "high"]

_PLATFORM_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "youtube": {"pacing": "medium", "intensity": "medium", "cta": 0.82, "duration": 60},
    "tiktok":  {"pacing": "fast",   "intensity": "high",   "cta": 0.75, "duration": 30},
}


@dataclass
class VariantConfig:
    variant_tag:          str
    hook_style:           str
    pacing_style:         str
    emotional_intensity:  str
    cta_timing_pct:       float
    duration_target:      int
    intro_style:          str
    experiment_dimension: str
    rationale:            str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "variant_tag":          self.variant_tag,
            "hook_style":           self.hook_style,
            "pacing_style":         self.pacing_style,
            "emotional_intensity":  self.emotional_intensity,
            "cta_timing_pct":       self.cta_timing_pct,
            "duration_target":      self.duration_target,
            "intro_style":          self.intro_style,
            "experiment_dimension": self.experiment_dimension,
            "rationale":            self.rationale,
        }


def _next_hook(current: str, exclude: List[str]) -> str:
    """Pick the next hook in the list that is not excluded."""
    for h in _ALL_HOOKS:
        if h not in exclude:
            return h
    return "curiosity"


def _pacing_step(current: str, direction: int) -> str:
    idx = _PACING_CYCLE.index(current) if current in _PACING_CYCLE else 1
    return _PACING_CYCLE[max(0, min(2, idx + direction))]


def _intensity_step(current: str, direction: int) -> str:
    idx = _INTENSITY_CYCLE.index(current) if current in _INTENSITY_CYCLE else 1
    return _INTENSITY_CYCLE[max(0, min(2, idx + direction))]


def _tags(n: int) -> List[str]:
    labels = ["control", "variant_a", "variant_b", "variant_c", "variant_d"]
    return labels[:n]


def _hook_style_variants(
    n: int,
    profile: Dict[str, Any],
    platform: str,
) -> List[VariantConfig]:
    defaults = _PLATFORM_DEFAULTS.get(platform, _PLATFORM_DEFAULTS["youtube"])
    preferred = profile.get("preferred_hook_type", "curiosity") or "curiosity"
    pacing    = profile.get("pacing_style", defaults["pacing"]) or defaults["pacing"]
    intensity = profile.get("emotional_intensity", defaults["intensity"]) or defaults["intensity"]
    cta       = float(profile.get("cta_timing_pct", defaults["cta"]) or defaults["cta"])
    duration  = int(profile.get("ideal_duration_min", defaults["duration"]) or defaults["duration"])
    intro     = profile.get("intro_style", "direct") or "direct"

    tags      = _tags(n)
    used_hooks = [preferred]
    configs: List[VariantConfig] = []

    for i, tag in enumerate(tags):
        hook = preferred if i == 0 else _next_hook(preferred, used_hooks)
        used_hooks.append(hook)
        configs.append(VariantConfig(
            variant_tag=tag,
            hook_style=hook,
            pacing_style=pacing,
            emotional_intensity=intensity,
            cta_timing_pct=cta,
            duration_target=duration,
            intro_style=intro,
            experiment_dimension="hook_style",
            rationale=(
                "Control: current preferred hook." if i == 0
                else f"Test '{hook}' hook style — unexplored alternative."
            ),
        ))
    return configs


def _pacing_variants(
    n: int,
    profile: Dict[str, Any],
    platform: str,
) -> List[VariantConfig]:
    defaults = _PLATFORM_DEFAULTS.get(platform, _PLATFORM_DEFAULTS["youtube"])
    hook     = profile.get("preferred_hook_type", "curiosity") or "curiosity"
    pacing   = profile.get("pacing_style", defaults["pacing"]) or defaults["pacing"]
    intensity = profile.get("emotional_intensity", defaults["intensity"]) or defaults["intensity"]
    cta      = float(profile.get("cta_timing_pct", defaults["cta"]) or defaults["cta"])
    duration = int(profile.get("ideal_duration_min", defaults["duration"]) or defaults["duration"])
    intro    = profile.get("intro_style", "direct") or "direct"

    tags = _tags(n)
    directions = [0, 1, -1, 2, -2]
    configs: List[VariantConfig] = []

    for i, tag in enumerate(tags):
        pace = _pacing_step(pacing, directions[i])
        configs.append(VariantConfig(
            variant_tag=tag,
            hook_style=hook,
            pacing_style=pace,
            emotional_intensity=intensity,
            cta_timing_pct=cta,
            duration_target=duration,
            intro_style=intro,
            experiment_dimension="pacing",
            rationale=(
                f"Control: current '{pacing}' pacing." if i == 0
                else f"Test '{pace}' pacing — {'faster' if directions[i] > 0 else 'slower'} than control."
            ),
        ))
    return configs


def _cta_timing_variants(
    n: int,
    profile: Dict[str, Any],
    platform: str,
) -> List[VariantConfig]:
    defaults = _PLATFORM_DEFAULTS.get(platform, _PLATFORM_DEFAULTS["youtube"])
    hook     = profile.get("preferred_hook_type", "curiosity") or "curiosity"
    pacing   = profile.get("pacing_style", defaults["pacing"]) or defaults["pacing"]
    intensity = profile.get("emotional_intensity", defaults["intensity"]) or defaults["intensity"]
    cta      = float(profile.get("cta_timing_pct", defaults["cta"]) or defaults["cta"])
    duration = int(profile.get("ideal_duration_min", defaults["duration"]) or defaults["duration"])
    intro    = profile.get("intro_style", "direct") or "direct"

    tags   = _tags(n)
    # Probe earlier and later
    offsets = [0.0, -0.10, +0.05, -0.15, +0.10]
    configs: List[VariantConfig] = []

    for i, tag in enumerate(tags):
        new_cta = round(min(0.95, max(0.50, cta + offsets[i])), 2)
        configs.append(VariantConfig(
            variant_tag=tag,
            hook_style=hook,
            pacing_style=pacing,
            emotional_intensity=intensity,
            cta_timing_pct=new_cta,
            duration_target=duration,
            intro_style=intro,
            experiment_dimension="cta_timing",
            rationale=(
                f"Control: CTA at {cta*100:.0f}%." if i == 0
                else f"Test CTA at {new_cta*100:.0f}% — "
                     f"{'earlier' if offsets[i] < 0 else 'later'} than control."
            ),
        ))
    return configs


def _multi_dimension_variants(
    n: int,
    profile: Dict[str, Any],
    platform: str,
) -> List[VariantConfig]:
    defaults  = _PLATFORM_DEFAULTS.get(platform, _PLATFORM_DEFAULTS["youtube"])
    hook      = profile.get("preferred_hook_type", "curiosity") or "curiosity"
    pacing    = profile.get("pacing_style", defaults["pacing"]) or defaults["pacing"]
    intensity = profile.get("emotional_intensity", defaults["intensity"]) or defaults["intensity"]
    cta       = float(profile.get("cta_timing_pct", defaults["cta"]) or defaults["cta"])
    duration  = int(profile.get("ideal_duration_min", defaults["duration"]) or defaults["duration"])
    intro     = profile.get("intro_style", "direct") or "direct"

    alt_hook   = _next_hook(hook, [hook])
    alt_hook2  = _next_hook(hook, [hook, alt_hook])
    fast_pacing = _pacing_step(pacing, 1)
    slow_pacing = _pacing_step(pacing, -1)
    hi_intensity = _intensity_step(intensity, 1)
    early_cta = round(max(0.55, cta - 0.10), 2)

    templates = [
        # control
        dict(hook=hook, pace=pacing, intens=intensity, cta=cta, dim="multi_dimension",
             rationale="Control: all current adaptive parameters."),
        # variant_a: best hook + fast pace
        dict(hook=hook, pace=fast_pacing, intens=hi_intensity, cta=cta, dim="multi_dimension",
             rationale=f"Test current hook '{hook}' with faster pacing and higher intensity."),
        # variant_b: alternative hook + different pace
        dict(hook=alt_hook, pace=slow_pacing, intens=intensity, cta=early_cta, dim="multi_dimension",
             rationale=f"Test alternate hook '{alt_hook}' with slower pacing and earlier CTA."),
        # variant_c: second alternative hook
        dict(hook=alt_hook2, pace=pacing, intens=hi_intensity, cta=cta, dim="multi_dimension",
             rationale=f"Test '{alt_hook2}' hook at high intensity with current pacing."),
        # variant_d: radical change
        dict(hook=alt_hook, pace=fast_pacing, intens="high", cta=early_cta, dim="multi_dimension",
             rationale=f"Radical test: '{alt_hook}' hook + fast pace + high intensity + early CTA."),
    ]

    configs: List[VariantConfig] = []
    for tag, tmpl in zip(_tags(n), templates[:n]):
        configs.append(VariantConfig(
            variant_tag=tag,
            hook_style=tmpl["hook"],
            pacing_style=tmpl["pace"],
            emotional_intensity=tmpl["intens"],
            cta_timing_pct=tmpl["cta"],
            duration_target=duration,
            intro_style=intro,
            experiment_dimension=tmpl["dim"],
            rationale=tmpl["rationale"],
        ))
    return configs


def generate(
    experiment_type: str,
    n_variants: int,
    current_profile: Dict[str, Any],
    platform: str,
    channel_id: str,
) -> List[VariantConfig]:
    """
    Generate n_variants configs for the given experiment_type.
    Always includes a "control" variant (index 0) that matches current profile.
    """
    n = max(2, min(5, n_variants))
    p = platform.lower()

    if experiment_type == "hook_style":
        variants = _hook_style_variants(n, current_profile, p)
    elif experiment_type == "pacing":
        variants = _pacing_variants(n, current_profile, p)
    elif experiment_type == "cta_timing":
        variants = _cta_timing_variants(n, current_profile, p)
    else:
        variants = _multi_dimension_variants(n, current_profile, p)

    logger.info(
        "[VariantGenerator] channel=%s type=%s n=%d",
        channel_id, experiment_type, len(variants),
    )
    return variants
