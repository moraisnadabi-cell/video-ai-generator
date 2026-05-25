"""
Centralized TikTok OAuth v2 configuration.

Single source of truth for all TikTok-related settings.
All values are resolved lazily from environment variables so the module
can be imported before dotenv is loaded (e.g. during test collection).
"""
from __future__ import annotations
import logging
import os
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# ── TikTok API endpoints (stable v2) ──────────────────────────────────────────
TIKTOK_AUTH_URL  = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TIKTOK_API_BASE  = "https://open.tiktokapis.com/v2"

# Scopes required by the Social Integration Engine.
# Must be enabled in TikTok Developer Console → App → Products → Login Kit.
# user.info.basic:   open_id, union_id, avatar_url, display_name
# user.info.profile: username, follower_count, following_count, likes_count, video_count, is_verified
# video.list:        list the user's videos
TIKTOK_SCOPES = [
    "user.info.basic",
    "video.list",
]

# State token TTL in seconds (how long the user has to complete the OAuth flow)
STATE_TTL_SECONDS = 600  # 10 minutes


# ── Helpers ───────────────────────────────────────────────────────────────────

def _normalize_uri(uri: str) -> str:
    """
    Return a character-perfect redirect URI:
    - strip trailing slash
    - strip query string and fragment (not allowed by TikTok)
    - guarantee scheme://host/path format
    """
    parsed = urlparse(uri.strip())
    clean = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
    return clean


def get_redirect_uri() -> str:
    """
    Resolve the redirect URI with this priority:
      1. TIKTOK_REDIRECT_URI env var (explicit, takes precedence)
      2. BASE_URL + "/social/tiktok/callback" (derived from base URL)
      3. http://localhost:8000/social/tiktok/callback (dev fallback)

    Always normalized — no trailing slash, no query params.
    """
    explicit = os.getenv("TIKTOK_REDIRECT_URI", "").strip()
    if explicit:
        return _normalize_uri(explicit)

    base = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/social/tiktok/callback"


def get_client_key() -> str:
    key = os.getenv("TIKTOK_CLIENT_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "TIKTOK_CLIENT_KEY is not set. "
            "Add it to your .env file: TIKTOK_CLIENT_KEY=your_key"
        )
    return key


def get_client_secret() -> str:
    secret = os.getenv("TIKTOK_CLIENT_SECRET", "").strip()
    if not secret:
        raise RuntimeError(
            "TIKTOK_CLIENT_SECRET is not set. "
            "Add it to your .env file: TIKTOK_CLIENT_SECRET=your_secret"
        )
    return secret


def is_production() -> bool:
    """Return True when BASE_URL is an HTTPS non-localhost URL."""
    base = os.getenv("BASE_URL", "http://localhost:8000")
    return base.startswith("https://") and "localhost" not in base and "127.0.0.1" not in base


def log_oauth_config() -> None:
    """Emit a diagnostic log on startup so config issues surface immediately."""
    try:
        key    = get_client_key()
        uri    = get_redirect_uri()
        scopes = ",".join(TIKTOK_SCOPES)
        prod   = is_production()
        logger.info(
            "[TikTok OAuth] client_key=%s… redirect_uri=%s scopes=%s production=%s",
            key[:8], uri, scopes, prod,
        )
        if prod and not uri.startswith("https://"):
            logger.warning(
                "[TikTok OAuth] Production mode detected but redirect_uri is not HTTPS: %s", uri
            )
    except RuntimeError as exc:
        logger.warning("[TikTok OAuth] Configuration incomplete: %s", exc)
