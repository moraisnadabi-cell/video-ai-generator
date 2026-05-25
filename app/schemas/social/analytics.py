from __future__ import annotations
from typing import Optional, List, Any
from datetime import datetime
from pydantic import BaseModel


class AnalyticsResponse(BaseModel):
    id: str
    video_id: str
    collected_at: datetime

    views: int
    likes: int
    comments: int
    shares: int

    watch_time_hours: float
    average_view_duration: float
    average_view_percentage: float
    impressions: int
    click_through_rate: float
    retention_curve: Optional[List[Any]] = None

    model_config = {"from_attributes": True}


class AnalyticsSummary(BaseModel):
    video_id: str
    platform: str
    total_views: int
    total_likes: int
    avg_ctr: float
    avg_retention: float
    latest_collected_at: Optional[datetime] = None
    data_points: int
