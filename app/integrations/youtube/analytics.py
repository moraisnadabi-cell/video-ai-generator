"""
YouTube Analytics API v2 — watch time, CTR, and audience retention.
Requires scope: https://www.googleapis.com/auth/yt-analytics.readonly
"""
from __future__ import annotations
from datetime import date, timedelta
from typing import Any, Dict, List

import httpx

_BASE = "https://youtubeanalytics.googleapis.com/v2"


class YouTubeAnalyticsClient:
    def __init__(self, access_token: str) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def get_video_analytics(
        self,
        video_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> Dict[str, Any]:
        end = end_date or date.today().isoformat()
        start = start_date or (date.today() - timedelta(days=28)).isoformat()

        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(
                f"{_BASE}/reports",
                headers=self._headers,
                params={
                    "ids": "channel==MINE",
                    "startDate": start,
                    "endDate": end,
                    "metrics": (
                        "views,"
                        "estimatedMinutesWatched,"
                        "averageViewDuration,"
                        "averageViewPercentage,"
                        "impressions,"
                        "impressionClickThroughRate"
                    ),
                    "filters": f"video=={video_id}",
                    "dimensions": "video",
                },
            )

        if r.status_code != 200:
            return {}

        rows = r.json().get("rows", [])
        if not rows:
            return {}

        row = rows[0]

        def _f(idx: int) -> float:
            return float(row[idx]) if len(row) > idx else 0.0

        return {
            "views": int(_f(1)),
            "watch_time_hours": _f(2) / 60,
            "average_view_duration": _f(3),
            "average_view_percentage": _f(4),
            "impressions": int(_f(5)),
            "click_through_rate": _f(6),
        }

    async def get_retention_curve(self, video_id: str) -> List[Dict[str, float]]:
        """
        Returns audience retention at each elapsed-time segment.
        Shape: [{"position": 0.0-1.0, "retention": 0-100}, ...]
        """
        start = (date.today() - timedelta(days=28)).isoformat()
        end = date.today().isoformat()

        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(
                f"{_BASE}/reports",
                headers=self._headers,
                params={
                    "ids": "channel==MINE",
                    "startDate": start,
                    "endDate": end,
                    "metrics": "audienceWatchRatio",
                    "filters": f"video=={video_id}",
                    "dimensions": "elapsedVideoTimeRatio",
                },
            )

        if r.status_code != 200:
            return []

        return [
            {
                "position": round(float(row[0]), 4),
                "retention": round(float(row[1]) * 100, 2),
            }
            for row in r.json().get("rows", [])
        ]
