from __future__ import annotations
from enum import Enum
from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class Platform(str, Enum):
    youtube = "youtube"
    tiktok = "tiktok"


class ChannelResponse(BaseModel):
    id: str
    platform: Platform
    platform_channel_id: str
    name: str
    handle: Optional[str] = None
    thumbnail_url: Optional[str] = None
    is_active: bool
    needs_reauth: bool = False
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class OAuthURLResponse(BaseModel):
    auth_url: str
    state: str
    platform: Platform
