"""
Google OAuth 2.0 helpers for YouTube Data API v3 + YouTube Analytics API.
Required env vars:
  YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REDIRECT_URI
"""
import os
from typing import Any, Dict
from urllib.parse import urlencode

import httpx

_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"

_SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def _get_redirect_uri() -> str:
    explicit = os.getenv("YOUTUBE_REDIRECT_URI", "").strip()
    if explicit:
        return explicit
    base = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/social/youtube/callback"


def get_auth_url(state: str) -> str:
    params = {
        "client_id": os.getenv("YOUTUBE_CLIENT_ID", ""),
        "redirect_uri": _get_redirect_uri(),
        "response_type": "code",
        "scope": " ".join(_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{_AUTH_URL}?{urlencode(params)}"


async def exchange_code(code: str) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            _TOKEN_URL,
            data={
                "code": code,
                "client_id": os.getenv("YOUTUBE_CLIENT_ID", ""),
                "client_secret": os.getenv("YOUTUBE_CLIENT_SECRET", ""),
                "redirect_uri": _get_redirect_uri(),
                "grant_type": "authorization_code",
            },
        )
        r.raise_for_status()
        return r.json()


async def refresh_token(refresh_token_str: str) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            _TOKEN_URL,
            data={
                "refresh_token": refresh_token_str,
                "client_id": os.getenv("YOUTUBE_CLIENT_ID", ""),
                "client_secret": os.getenv("YOUTUBE_CLIENT_SECRET", ""),
                "grant_type": "refresh_token",
            },
        )
        r.raise_for_status()
        return r.json()
