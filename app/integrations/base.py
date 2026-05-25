"""
Abstract contract that every platform integration must implement.
Adding a new platform = subclass PlatformIntegration and register it.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class PlatformIntegration(ABC):
    platform_name: str

    @abstractmethod
    def get_auth_url(self, state: str) -> str:
        """Return the OAuth authorization URL for the platform."""

    @abstractmethod
    async def exchange_code(self, code: str) -> Dict[str, Any]:
        """Exchange an auth code for access + refresh tokens."""

    @abstractmethod
    async def refresh_token(self, refresh_token: str) -> Dict[str, Any]:
        """Return fresh tokens using a stored refresh_token."""

    @abstractmethod
    async def get_channel_info(self, access_token: str) -> Dict[str, Any]:
        """
        Return normalized channel info:
        {platform_channel_id, name, handle, thumbnail_url}
        """

    @abstractmethod
    async def list_videos(
        self, access_token: str, channel_id: str, max_results: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Return a list of video dicts:
        {platform_video_id, title, description, thumbnail_url,
         published_at, duration, views, likes, comments, shares}
        """

    @abstractmethod
    async def get_video_statistics(
        self, access_token: str, video_id: str
    ) -> Dict[str, Any]:
        """Return current raw counts for a video."""

    @abstractmethod
    async def get_video_analytics(
        self, access_token: str, video_id: str
    ) -> Dict[str, Any]:
        """
        Return deep analytics:
        {views, watch_time_hours, average_view_duration,
         average_view_percentage, impressions, click_through_rate,
         retention_curve}
        """
