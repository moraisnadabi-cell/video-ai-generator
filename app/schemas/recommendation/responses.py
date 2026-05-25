from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class RecommendationOut(BaseModel):
    id:                  str
    recommendation_type: str
    title:               str
    description:         str
    priority:            str
    confidence:          float
    platform:            str
    channel_id:          str
    video_id:            Optional[str] = None
    supporting_metrics:  Dict[str, Any]
    generated_at:        datetime
    is_active:           bool = True


class ChannelRecommendationsOut(BaseModel):
    channel_id:      str
    platform:        str
    session_id:      str
    generated_at:    datetime
    total:           int
    recommendations: List[RecommendationOut]


class VideoRecommendationsOut(BaseModel):
    video_id:        str
    channel_id:      str
    platform:        str
    session_id:      str
    generated_at:    datetime
    total:           int
    recommendations: List[RecommendationOut]


class HookRecommendationOut(BaseModel):
    channel_id:          str
    platform:            str
    top_hook_type:       str
    avg_retention_delta: float
    recommendations:     List[RecommendationOut]
    hook_performance:    List[Dict[str, Any]]   # [{hook_type, avg_early_retention, sample_count}]
    insights:            List[str]


class PostingStrategyOut(BaseModel):
    channel_id:          str
    platform:            str
    best_days:           List[str]
    best_hours:          List[int]
    posting_frequency:   str              # "daily" | "3x/week" | "weekly" | "irregular"
    consistency_score:   float            # 0–1
    recommendations:     List[RecommendationOut]
    insights:            List[str]


class DurationAdviceOut(BaseModel):
    channel_id:          str
    platform:            str
    current_avg_duration: float           # seconds
    ideal_range:         str              # "61–180s"
    platform_ideal:      str
    top_bucket:          Optional[str]
    recommendations:     List[RecommendationOut]
    bucket_stats:        List[Dict[str, Any]]
    insights:            List[str]


class CTAAnalysisOut(BaseModel):
    channel_id:          str
    platform:            str
    avg_completion_rate: float
    late_exit_detected:  bool
    suggested_cta_window: str             # e.g. "75%–85% of video"
    recommendations:     List[RecommendationOut]
    insights:            List[str]
