from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class FactorOut(BaseModel):
    name:      str
    score:     float
    max_score: float
    pct:       float
    label:     str
    reason:    str


class ViralScoreOut(BaseModel):
    video_id:          str
    platform:          str
    viral_score:       float
    confidence:        float
    classification:    str
    factors:           List[FactorOut]
    strongest_factors: List[str]
    weakest_factors:   List[str]
    computed_at:       str
    snapshot_id:       Optional[str] = None


class DropPointOut(BaseModel):
    timestamp_second: int
    retention_before: float
    retention_after:  float
    drop_magnitude:   float
    severity:         str
    label:            str


class RetentionAnalysisOut(BaseModel):
    video_id:        str
    hook_retention:  float
    early_retention: float
    mid_retention:   float
    completion_rate: float
    slope:           float
    avg_drop_rate:   float
    drop_points:     List[DropPointOut]
    classification:  str
    insights:        List[str]


class HookAnalysisOut(BaseModel):
    video_id:           str
    hook_types:         List[str]
    primary_hook:       str
    expected_retention: float
    actual_retention:   Optional[float]
    performance_delta:  Optional[float]
    patterns_found:     List[str]
    insights:           List[str]


class PatternOut(BaseModel):
    id:               str
    pattern_type:     str
    pattern_label:    str
    severity:         str
    confidence:       float
    timestamp_second: Optional[int]
    metrics:          Dict[str, Any]
    detected_at:      datetime


class MetricTrendOut(BaseModel):
    metric:      str
    slope:       float
    direction:   str
    first_value: float
    last_value:  float
    change_pct:  float
    r_squared:   float
    confidence:  float


class ChannelTrendOut(BaseModel):
    channel_id:     str
    platform:       str
    snapshot_count: int
    time_span_days: float
    overall:        str
    metric_trends:  List[MetricTrendOut]
    insights:       List[str]


class VideoRankOut(BaseModel):
    video_id:        str
    title:           str
    viral_score:     float
    classification:  str
    views:           int
    engagement_rate: float
    completion_rate: float
    computed_at:     Optional[str]
