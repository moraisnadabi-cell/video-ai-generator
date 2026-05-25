"""
TikTok OAuth 2.0 helpers — Login Kit v2 compliant.

Authorization URL : https://www.tiktok.com/v2/auth/authorize/
Token exchange URL: https://open.tiktokapis.com/v2/oauth/token/

Required env vars (see app/integrations/tiktok/config.py):
  TIKTOK_CLIENT_KEY
  TIKTOK_CLIENT_SECRET
  TIKTOK_REDIRECT_URI  (or BASE_URL for derived redirect URI)
"""
from __future__ import annotations
import logging
from typing import Any, Dict
from urllib.parse import urlencode

import httpx

from app.integrations.tiktok.config import (
    TIKTOK_AUTH_URL,
    TIKTOK_TOKEN_URL,
    TIKTOK_SCOPES,
    get_client_key,
    get_client_secret,
    get_redirect_uri,
)

logger = logging.getLogger(__name__)


class TikTokOAuthError(Exception):
    """Raised when TikTok returns an API-level error during the OAuth flow."""

    def __init__(self, code: str, message: str, log_id: str = "") -> None:
        self.code = code
        self.log_id = log_id
        super().__init__(f"TikTok OAuth error [{code}]: {message} (log_id={log_id})")


def _check_tiktok_response(body: Dict[str, Any]) -> Dict[str, Any]:
    """
    TikTok wraps successful data in {"data": {...}, "error": {"code": "ok"}}.
    Raise TikTokOAuthError when error.code != "ok".
    Return the inner data dict on success.
    """
    error_block = body.get("error", {})
    code = error_block.get("code", "ok")
    if code not in ("ok", ""):
        raise TikTokOAuthError(
            code=code,
            message=error_block.get("message", "Unknown TikTok error"),
            log_id=error_block.get("log_id", ""),
        )
    # Some endpoints return data at top level, others nested under "data"
    return body.get("data", body)


# ── Authorization URL ─────────────────────────────────────────────────────────

def get_auth_url(state: str) -> str:
    """
    Build the TikTok v2 authorization URL.
    The redirect_uri is resolved from config and logged for diagnostics.
    """
    client_key   = get_client_key()
    redirect_uri = get_redirect_uri()

    params = {
        "client_key":    client_key,
        "redirect_uri":  redirect_uri,
        "response_type": "code",
        "scope":         ",".join(TIKTOK_SCOPES),
        "state":         state,
    }
    url = f"{TIKTOK_AUTH_URL}?{urlencode(params)}"

    logger.info(
        "[TikTok OAuth] Authorization URL generated | state=%s… redirect_uri=%s scopes=%s",
        state[:8],
        redirect_uri,
        ",".join(TIKTOK_SCOPES),
    )
    return url


# ── Token exchange ────────────────────────────────────────────────────────────

async def exchange_code(code: str) -> Dict[str, Any]:
    """
    Exchange an authorization code for access + refresh tokens.

    Returns the normalized token data dict:
      access_token, refresh_token, expires_in, refresh_expires_in, open_id, scope
    """
    client_key   = get_client_key()
    client_secret = get_client_secret()
    redirect_uri = get_redirect_uri()

    payload = {
        "client_key":    client_key,
        "client_secret": client_secret,
        "code":          code,
        "grant_type":    "authorization_code",
        "redirect_uri":  redirect_uri,
    }

    logger.info(
        "[TikTok OAuth] Exchanging authorization code | redirect_uri=%s", redirect_uri
    )

    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            TIKTOK_TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=payload,
        )

    if r.status_code != 200:
        logger.error(
            "[TikTok OAuth] Token exchange HTTP error | status=%d body=%s",
            r.status_code, r.text[:500],
        )
        r.raise_for_status()

    body = r.json()
    try:
        data = _check_tiktok_response(body)
    except TikTokOAuthError:
        logger.error("[TikTok OAuth] Token exchange API error | body=%s", body)
        raise

    access_token = data.get("access_token", "")
    open_id      = data.get("open_id", "")
    expires_in   = data.get("expires_in", 86400)

    if not access_token:
        logger.error("[TikTok OAuth] Token exchange returned empty access_token | body=%s", body)
        raise TikTokOAuthError("empty_token", "access_token is empty in TikTok response")

    logger.info(
        "[TikTok OAuth] Token exchange successful | open_id=%s… expires_in=%ss",
        open_id[:8] if open_id else "?",
        expires_in,
    )
    return data


# ── Token refresh ─────────────────────────────────────────────────────────────

async def refresh_token(refresh_token_str: str) -> Dict[str, Any]:
    """
    Obtain a new access token using a refresh token.
    Returns the normalized token data dict.
    """
    client_key    = get_client_key()
    client_secret = get_client_secret()

    logger.info("[TikTok OAuth] Refreshing access token")

    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            TIKTOK_TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "client_key":    client_key,
                "client_secret": client_secret,
                "grant_type":    "refresh_token",
                "refresh_token": refresh_token_str,
            },
        )

    if r.status_code != 200:
        logger.error(
            "[TikTok OAuth] Token refresh HTTP error | status=%d body=%s",
            r.status_code, r.text[:500],
        )
        r.raise_for_status()

    body = r.json()
    try:
        data = _check_tiktok_response(body)
    except TikTokOAuthError:
        logger.error("[TikTok OAuth] Token refresh API error | body=%s", body)
        raise

    expires_in = data.get("expires_in", 86400)
    logger.info("[TikTok OAuth] Token refresh successful | new expires_in=%ss", expires_in)
    return data
