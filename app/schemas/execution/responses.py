from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class VariantConfigOut(BaseModel):
    variant_tag:          str
    hook_style:           str
    pacing_style:         str
    emotional_intensity:  str
    cta_timing_pct:       float
    duration_target:      int
    intro_style:          str
    experiment_dimension: str
    rationale:            str


class ExperimentOut(BaseModel):
    id:                str
    channel_id:        str
    platform:          str
    topic:             str
    experiment_type:   str
    hypothesis:        str
    status:            str
    n_variants:        int
    requires_approval: bool
    approved:          bool
    created_at:        datetime
    variants:          List[VariantConfigOut]


class VariantResultOut(BaseModel):
    variant_tag:     str
    hook_style:      str
    viral_score:     Optional[float]
    completion_rate: Optional[float]
    engagement_rate: Optional[float]
    views:           Optional[int]
    composite_score: Optional[float]
    is_winner:       bool
    status:          str
    config:          Dict[str, Any]


class ExperimentResultsOut(BaseModel):
    experiment_id:     str
    channel_id:        str
    platform:          str
    topic:             str
    status:            str
    winner_tag:        Optional[str]
    winner_score:      Optional[float]
    winner_confidence: Optional[float]
    explanation:       Optional[str]
    sufficient_data:   bool
    variants:          List[VariantResultOut]
    results_summary:   Dict[str, Any]
    generated_at:      datetime


class VariantScriptOut(BaseModel):
    variant_tag:  str
    hook_style:   str
    pacing_style: str
    script:       str
    params_used:  Dict[str, Any]


class GenerateVariantsOut(BaseModel):
    experiment_id:      str
    channel_id:         str
    platform:           str
    topic:              str
    variants_generated: int
    variants:           List[VariantScriptOut]
    generated_at:       datetime


class OptimizationRunOut(BaseModel):
    channel_id:           str
    platform:             str
    cycle_id:             str
    experiments_analyzed: int
    patterns_promoted:    int
    improvement_score:    float
    promoted_patterns:    List[str]
    skipped_reason:       Optional[str]
    message:              str
    generated_at:         datetime


class PromotedPatternOut(BaseModel):
    id:                     str
    pattern_type:           str
    pattern_value:          str
    confidence:             float
    promotion_score:        float
    times_promoted:         int
    is_active:              bool
    source_experiment_id:   Optional[str]
    promoted_at:            datetime
    last_reinforced_at:     Optional[datetime]


class PromotedPatternsOut(BaseModel):
    channel_id: str
    platform:   str
    total:      int
    patterns:   List[PromotedPatternOut]
