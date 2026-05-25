"""
YouTube Data API v3 client — channel info and video listing.
"""
from __future__ import annotations
from typing import Any, Dict, List

import httpx

_BASE = "https://www.googleapis.com/youtube/v3"


class YouTubeClient:
    def __init__(self, access_token: str) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def get_channel_info(self) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(
                f"{_BASE}/channels",
                headers=self._headers,
                params={"part": "id,snippet,statistics", "mine": "true"},
            )
            r.raise_for_status()
            items = r.json().get("items", [])
            if not items:
                raise ValueError("No YouTube channel found for this token")

            ch = items[0]
            stats = ch.get("statistics", {})
            snippet = ch.get("snippet", {})
            thumbnails = snippet.get("thumbnails", {})
            thumb = (
                thumbnails.get("high")
                or thumbnails.get("medium")
                or thumbnails.get("default")
                or {}
            )
            return {
                "platform_channel_id": ch["id"],
                "name": snippet.get("title", ""),
                "handle": snippet.get("customUrl", ""),
                "thumbnail_url": thumb.get("url", ""),
                "subscriber_count": int(stats.get("subscriberCount", 0)),
                "video_count": int(stats.get("videoCount", 0)),
                "view_count": int(stats.get("viewCount", 0)),
            }

    async def list_videos(self, channel_id: str, max_results: int = 50) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=30) as c:
            # 1. Resolve the uploads playlist ID
            ch_r = await c.get(
                f"{_BASE}/channels",
                headers=self._headers,
                params={"part": "contentDetails", "id": channel_id},
            )
            ch_r.raise_for_status()
            ch_items = ch_r.json().get("items", [])
            if not ch_items:
                return []
            uploads_id = (
                ch_items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            )

            # 2. Playlist items → video IDs
            pi_r = await c.get(
                f"{_BASE}/playlistItems",
                headers=self._headers,
                params={
                    "part": "contentDetails",
                    "playlistId": uploads_id,
                    "maxResults": min(max_results, 50),
                },
            )
            pi_r.raise_for_status()
            pi_items = pi_r.json().get("items", [])
            video_ids = [i["contentDetails"]["videoId"] for i in pi_items]
            if not video_ids:
                return []

            # 3. Bulk fetch stats + snippet
            vr = await c.get(
                f"{_BASE}/videos",
                headers=self._headers,
                params={
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(video_ids),
                },
            )
            vr.raise_for_status()

            result = []
            for v in vr.json().get("items", []):
                stats = v.get("statistics", {})
                snippet = v.get("snippet", {})
                thumbs = snippet.get("thumbnails", {})
                thumb = (
                    thumbs.get("maxres")
                    or thumbs.get("high")
                    or thumbs.get("medium")
                    or {}
                )
                result.append(
                    {
                        "platform_video_id": v["id"],
                        "title": snippet.get("title", ""),
                        "description": snippet.get("description", ""),
                        "thumbnail_url": thumb.get("url", ""),
                        "published_at": snippet.get("publishedAt"),
                        "duration": v.get("contentDetails", {}).get("duration"),
                        "views": int(stats.get("viewCount", 0)),
                        "likes": int(stats.get("likeCount", 0)),
                        "comments": int(stats.get("commentCount", 0)),
                        "shares": 0,
                    }
                )
            return result

    async def upload_video(
        self,
        file_path: str,
        title: str,
        description: str = "",
        privacy_status: str = "unlisted",
        category_id: str = "22",
    ) -> Dict[str, Any]:
        """Upload a video file using the YouTube resumable upload protocol."""
        import os
        from pathlib import Path as _Path

        video_path = _Path(file_path)
        file_size = os.path.getsize(video_path)

        metadata = {
            "snippet": {
                "title": title,
                "description": description,
                "categoryId": category_id,
            },
            "status": {"privacyStatus": privacy_status},
        }

        _UPLOAD_BASE = "https://www.googleapis.com/upload/youtube/v3"

        async with httpx.AsyncClient(timeout=30) as c:
            # Step 1 — initiate resumable session
            init_r = await c.post(
                f"{_UPLOAD_BASE}/videos",
                headers={
                    **self._headers,
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Type": "video/mp4",
                    "X-Upload-Content-Length": str(file_size),
                },
                params={"uploadType": "resumable", "part": "snippet,status"},
                json=metadata,
            )
            init_r.raise_for_status()
            upload_uri = init_r.headers["Location"]

        # Step 2 — stream video bytes (separate client for potentially long transfer)
        async with httpx.AsyncClient(timeout=600) as c:
            with open(video_path, "rb") as fh:
                upload_r = await c.put(
                    upload_uri,
                    content=fh.read(),
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(file_size),
                    },
                )
            upload_r.raise_for_status()
            data = upload_r.json()

        video_id = data.get("id", "")
        return {
            "video_id": video_id,
            "title": data.get("snippet", {}).get("title", title),
            "privacy_status": privacy_status,
            "url": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
            "status": data.get("status", {}),
        }

    async def get_video_statistics(self, video_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(
                f"{_BASE}/videos",
                headers=self._headers,
                params={"part": "statistics", "id": video_id},
            )
            r.raise_for_status()
            items = r.json().get("items", [])
            if not items:
                return {}
            stats = items[0].get("statistics", {})
            return {
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": int(stats.get("commentCount", 0)),
                "shares": 0,
            }
