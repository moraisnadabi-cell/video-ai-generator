from __future__ import annotations
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel


class VideoResponse(BaseModel):
    id: str
    channel_id: str
    platform_video_id: str
    title: Optional[str] = None
    description: Optional[str] = None
    thumbnail_url: Optional[str] = None
    published_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    last_synced_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class VideoListResponse(BaseModel):
    videos: List[VideoResponse]
    total: int
    channel_id: str
