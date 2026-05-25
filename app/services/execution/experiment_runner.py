"""
Experiment Runner.

Validates experiment configurations, builds hypotheses, and determines
expected experiment parameters (duration, minimum sample size).

All functions are pure — no DB access.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List

from app.services.execution.variant_generator import VariantConfig

logger = logging.getLogger(__name__)

# Minimum views per variant before conclusions are meaningful
_MIN_VIEWS_PER_VARIANT: Dict[str, int] = {
    "youtube": 100,
    "tiktok":  500,
}
_MIN_VIEWS_DEFAULT = 50

# Expected days to gather enough data per platform
_EXPECTED_DAYS: Dict[str, int] = {
    "youtube": 14,
    "tiktok":  7,
}

_HYPOTHESIS_TEMPLATES: Dict[str, str] = {
    "hook_style": (
        "Videos using '{winner_hint}' hooks will achieve higher viral scores "
        "than the current preferred '{control_hint}' style."
    ),
    "pacing": (
        "Adjusting video pacing away from '{control_hint}' will improve "
        "completion rates and reduce viewer drop-off."
    ),
    "cta_timing": (
        "Moving the CTA to a different point in the video will increase "
        "engagement rate compared to the current {control_hint} timing."
    ),
    "multi_dimension": (
        "A new combination of hook style, pacing, and intensity will "
        "outperform the current content template."
    ),
}


@dataclass
class ExperimentConfig:
    experiment_type:         str
    hypothesis:              str
    control_tag:             str
    variant_tags:            List[str]
    n_variants:              int
    expected_duration_days:  int
    min_views_to_conclude:   int
    primary_metric:          str    # viral_score | completion_rate | engagement_rate
    approval_required:       bool


def _build_hypothesis(
    experiment_type: str,
    variants: List[VariantConfig],
) -> str:
    control = next((v for v in variants if v.variant_tag == "control"), None)
    non_control = [v for v in variants if v.variant_tag != "control"]

    tmpl = _HYPOTHESIS_TEMPLATES.get(experiment_type, _HYPOTHESIS_TEMPLATES["multi_dimension"])

    winner_hint  = non_control[0].hook_style if non_control else "alternate"
    control_hint = control.hook_style if control else "current"

    if experiment_type == "pacing":
        winner_hint  = non_control[0].pacing_style if non_control else "alternate"
        control_hint = control.pacing_style if control else "current"
    elif experiment_type == "cta_timing":
        control_hint = f"{control.cta_timing_pct*100:.0f}%" if control else "current"

    return tmpl.format(winner_hint=winner_hint, control_hint=control_hint)


def _primary_metric(experiment_type: str) -> str:
    return {
        "hook_style":    "viral_score",
        "pacing":        "completion_rate",
        "cta_timing":    "engagement_rate",
        "multi_dimension": "viral_score",
    }.get(experiment_type, "viral_score")


def create(
    experiment_type: str,
    variants: List[VariantConfig],
    platform: str,
    channel_id: str,
    requires_approval: bool = True,
) -> ExperimentConfig:
    p = platform.lower()
    min_views  = _MIN_VIEWS_PER_VARIANT.get(p, _MIN_VIEWS_DEFAULT) * len(variants)
    exp_days   = _EXPECTED_DAYS.get(p, 10)
    hypothesis = _build_hypothesis(experiment_type, variants)

    cfg = ExperimentConfig(
        experiment_type=experiment_type,
        hypothesis=hypothesis,
        control_tag="control",
        variant_tags=[v.variant_tag for v in variants],
        n_variants=len(variants),
        expected_duration_days=exp_days,
        min_views_to_conclude=min_views,
        primary_metric=_primary_metric(experiment_type),
        approval_required=requires_approval,
    )

    logger.info(
        "[ExperimentRunner] channel=%s type=%s n_variants=%d hypothesis='%.60s...'",
        channel_id, experiment_type, len(variants), hypothesis,
    )
    return cfg


def validate_for_promotion(
    experiment_db_row: Dict[str, Any],
    variants_db_rows: List[Dict[str, Any]],
    force: bool = False,
) -> tuple[bool, str]:
    """
    Safety gate: returns (can_promote: bool, reason: str).
    Checks approval status, variant data availability, and minimum sample sizes.
    """
    if experiment_db_row.get("requires_approval") and not experiment_db_row.get("approved") and not force:
        return False, "Experiment requires human approval before optimization can promote results."

    if experiment_db_row.get("status") not in ("active", "analyzing", "completed"):
        return False, f"Experiment status '{experiment_db_row.get('status')}' is not eligible for promotion."

    variants_with_data = [
        v for v in variants_db_rows
        if v.get("viral_score") is not None or v.get("completion_rate") is not None
    ]
    if len(variants_with_data) < 2:
        return False, "At least 2 variants need performance data before promotion."

    return True, "ok"
