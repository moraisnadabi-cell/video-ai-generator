"""
TikTok API v2 client — user info and video listing.
"""
from __future__ import annotations
from typing import Any, Dict, List

import httpx

_BASE = "https://open.tiktokapis.com/v2"


class TikTokClient:
    def __init__(self, access_token: str) -> None:
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    async def get_user_info(self) -> Dict[str, Any]:
        # user.info.basic:   open_id, union_id, avatar_url, display_name
        # user.info.profile: username, follower_count, following_count, likes_count
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(
                f"{_BASE}/user/info/",
                headers=self._headers,
                params={"fields": "open_id,union_id,avatar_url,display_name"},
            )
            if not r.is_success:
                raise ValueError(
                    f"TikTok /user/info/ {r.status_code}: {r.text[:500]}"
                )
            body = r.json()
            user = body.get("data", {}).get("user", {})
            open_id = user.get("open_id", "")
            if not open_id:
                raise ValueError(f"TikTok /user/info/ returned empty open_id. body={body!r}")
            return {
                "platform_channel_id": open_id,
                "name": user.get("display_name") or user.get("username") or open_id,
                "handle": user.get("username", ""),
                "thumbnail_url": user.get("avatar_url", ""),
            }

    async def list_videos(self, max_count: int = 20) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(
                f"{_BASE}/video/list/",
                headers=self._headers,
                json={
                    "max_count": min(max_count, 20),
                    "fields": [
                        "id",
                        "title",
                        "video_description",
                        "create_time",
                        "cover_image_url",
                        "duration",
                        "like_count",
                        "comment_count",
                        "share_count",
                        "view_count",
                    ],
                },
            )
            r.raise_for_status()
            videos = r.json().get("data", {}).get("videos", [])

        return [
            {
                "platform_video_id": v.get("id", ""),
                "title": v.get("title", ""),
                "description": v.get("video_description", ""),
                "thumbnail_url": v.get("cover_image_url", ""),
                "published_at": v.get("create_time"),   # Unix timestamp
                "duration": v.get("duration"),           # seconds (int)
                "views": v.get("view_count", 0),
                "likes": v.get("like_count", 0),
                "comments": v.get("comment_count", 0),
                "shares": v.get("share_count", 0),
            }
            for v in videos
        ]

    async def get_video_statistics(self, video_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(
                f"{_BASE}/video/query/",
                headers=self._headers,
                json={
                    "filters": {"video_ids": [video_id]},
                    "fields": [
                        "id",
                        "like_count",
                        "comment_count",
                        "share_count",
                        "view_count",
                    ],
                },
            )
            r.raise_for_status()
            videos = r.json().get("data", {}).get("videos", [])

        if not videos:
            return {}
        v = videos[0]
        return {
            "views": v.get("view_count", 0),
            "likes": v.get("like_count", 0),
            "comments": v.get("comment_count", 0),
            "shares": v.get("share_count", 0),
        }
