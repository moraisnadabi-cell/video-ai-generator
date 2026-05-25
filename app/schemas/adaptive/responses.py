from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class AdaptiveParametersOut(BaseModel):
    hook_style:           str
    hook_confidence:      float
    intro_style:          str
    pacing_style:         str
    emotional_intensity:  str
    cta_timing_pct:       float
    cta_timing_label:     str
    ideal_duration_range: Optional[str]
    prompt_modifiers:     List[str]
    source_signals:       List[str]
    version_hash:         str


class ChannelAdaptiveProfileOut(BaseModel):
    channel_id:            str
    platform:              str
    preferred_hook_type:   str
    hook_confidence:       float
    ideal_duration_min:    Optional[int]
    ideal_duration_max:    Optional[int]
    cta_timing_pct:        float
    pacing_style:          str
    intro_style:           str
    emotional_intensity:   str
    scripts_generated:     int
    learning_cycles:       int
    last_refreshed_at:     Optional[datetime]
    created_at:            datetime
    performance_signals:   Dict[str, Any]
    script_parameters:     Dict[str, Any]
    adaptive_parameters:   Optional[AdaptiveParametersOut] = None


class LearningSignalOut(BaseModel):
    id:           str
    signal_type:  str
    signal_value: float
    context:      Dict[str, Any]
    recorded_at:  datetime


class ChannelMemoryOut(BaseModel):
    channel_id:     str
    platform:       str
    total_signals:  int
    signals_by_type: Dict[str, int]
    recent_signals: List[LearningSignalOut]
    best_hook:      Optional[str]
    best_duration:  Optional[str]
    avg_viral_score: float


class OptimizationHistoryEntry(BaseModel):
    session_id:       str
    generated_at:     datetime
    recommendation_count: int
    context_summary:  Dict[str, Any]


class OptimizationHistoryOut(BaseModel):
    channel_id:  str
    platform:    str
    total:       int
    history:     List[OptimizationHistoryEntry]


class RefreshLearningOut(BaseModel):
    channel_id:       str
    platform:         str
    signals_processed: int
    profile_updated:  bool
    new_hook:         str
    new_pacing:       str
    new_cta_timing:   float
    learning_cycles:  int
    message:          str


class AdaptationAnalysisOut(BaseModel):
    video_id:          str
    channel_id:        str
    platform:          str
    hook_type_used:    Optional[str]
    hook_performance:  Optional[str]
    retention_quality: Optional[str]
    engagement_quality: Optional[str]
    cta_effectiveness: Optional[str]
    adaptation_impact: str
    signals_recorded:  int
    insights:          List[str]
