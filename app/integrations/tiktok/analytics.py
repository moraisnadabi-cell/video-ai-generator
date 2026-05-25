"""
TikTok analytics client.

Basic engagement metrics come from the video.list / video.query endpoints.
Deep metrics (watch time, retention, CTR) require the TikTok Research API,
which needs a separate application approval. The structure is ready to plug
Research API data in when access is granted.
"""
from __future__ import annotations
from typing import Any, Dict, List

from app.integrations.tiktok.client import TikTokClient


class TikTokAnalyticsClient:
    def __init__(self, access_token: str) -> None:
        self._token = access_token
        self._client = TikTokClient(access_token)

    async def get_video_analytics(self, video_id: str) -> Dict[str, Any]:
        """Return available metrics. Deep metrics default to 0 until Research API."""
        stats = await self._client.get_video_statistics(video_id)
        return {
            "views": stats.get("views", 0),
            "likes": stats.get("likes", 0),
            "comments": stats.get("comments", 0),
            "shares": stats.get("shares", 0),
            # Research API fields — populated when available
            "watch_time_hours": 0.0,
            "average_view_duration": 0.0,
            "average_view_percentage": 0.0,
            "impressions": 0,
            "click_through_rate": 0.0,
        }

    async def get_retention_curve(self, video_id: str) -> List[Dict[str, Any]]:
        """Retention curve requires TikTok Research API — returns empty until approved."""
        return []
