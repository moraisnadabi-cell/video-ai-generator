from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class SnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id:           str
    platform:     str
    channel_id:   str
    video_id:     Optional[str]
    collected_at: datetime

    views:                 int
    likes:                 int
    comments:              int
    shares:                int
    watch_time:            float
    average_view_duration: float
    completion_rate:       float
    impressions:           int
    ctr:                   float
    engagement_rate:       float


class RetentionPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    timestamp_second:     int
    retention_percentage: float
    collected_at:         datetime


class ChannelOverviewOut(BaseModel):
    channel_id:      str
    platform:        str
    total_snapshots: int
    latest:          Optional[SnapshotOut]
    totals:          Dict[str, int]
    averages:        Dict[str, float]


class VideoMetricsOut(BaseModel):
    video_id:  str
    snapshots: List[SnapshotOut]
    total:     int
    page:      int
    limit:     int


class RetentionOut(BaseModel):
    video_id:     str
    collected_at: Optional[str]
    points:       List[RetentionPointOut]
    drop_rate:    float
    early_drop:   float


class CollectTriggerOut(BaseModel):
    status:     str
    channel_id: Optional[str] = None
    video_id:   Optional[str] = None
    platform:   Optional[str] = None
