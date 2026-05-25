"""
Multi-Variant Script Generator.

Generates actual scripts for each variant config using the existing
generate_script() function with adaptive parameter injection.

Calls generate_script() via asyncio.to_thread (it is synchronous / Groq SDK).
"""
from __future__ import annotations
import asyncio
import logging
from typing import Any, Dict, List

from app.services.execution.variant_generator import VariantConfig

logger = logging.getLogger(__name__)

_CTA_LABEL_MAP = {
    (0.50, 0.70): "early",
    (0.70, 0.80): "mid",
    (0.80, 0.90): "late",
    (0.90, 1.00): "very_late",
}


def _cta_label(pct: float) -> str:
    for (lo, hi), label in _CTA_LABEL_MAP.items():
        if lo <= pct < hi:
            return label
    return "late"


def _build_adaptive_params(variant: VariantConfig) -> Dict[str, Any]:
    return {
        "hook_style":        variant.hook_style,
        "hook_confidence":   0.75,   # moderate default; experiment context
        "pacing_style":      variant.pacing_style,
        "emotional_intensity": variant.emotional_intensity,
        "cta_timing_pct":    variant.cta_timing_pct,
        "cta_timing_label":  _cta_label(variant.cta_timing_pct),
        "cta_wording_style": "generic",
        "intro_style":       variant.intro_style,
    }


async def generate_all(
    topic: str,
    variants: List[VariantConfig],
    language: str = "pt-BR",
    style: str = "viral",
    duration: int = 30,
) -> List[Dict[str, Any]]:
    """
    Generate one script per variant config.
    Returns list of {variant_tag, hook_style, pacing_style, script, params_used}.
    Falls back to empty script on individual variant failure so other variants proceed.
    """
    from app.services.ai_script import generate_script

    async def _one(variant: VariantConfig) -> Dict[str, Any]:
        adaptive = _build_adaptive_params(variant)
        try:
            script = await asyncio.to_thread(
                generate_script,
                topic=topic,
                duration=variant.duration_target or duration,
                style=style,
                language=language,
                adaptive_params=adaptive,
            )
        except Exception as exc:
            logger.warning(
                "[MultiVariantGen] variant=%s failed: %s", variant.variant_tag, exc
            )
            script = ""
        return {
            "variant_tag":  variant.variant_tag,
            "hook_style":   variant.hook_style,
            "pacing_style": variant.pacing_style,
            "script":       script,
            "params_used":  adaptive,
        }

    tasks   = [_one(v) for v in variants]
    results = await asyncio.gather(*tasks)

    logger.info(
        "[MultiVariantGen] topic='%.40s' variants=%d generated=%d",
        topic, len(variants), sum(1 for r in results if r["script"]),
    )
    return list(results)
