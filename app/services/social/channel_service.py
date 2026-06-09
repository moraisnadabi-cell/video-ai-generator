"""
Channel lifecycle: OAuth init, callback handling, token refresh, CRUD.
"""
from __future__ import annotations
import logging
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.social.channel import Platform, SocialChannel
from app.integrations.youtube import auth as yt_auth, client as yt_client
from app.integrations.tiktok import auth as tt_auth, client as tt_client
from app.integrations.tiktok.config import STATE_TTL_SECONDS

logger = logging.getLogger(__name__)


# ── OAuth state store ─────────────────────────────────────────────────────────
# In-memory with TTL. Replace with Redis for multi-worker / multi-process setups.

@dataclass
class _OAuthState:
    platform: str
    user_id: str = ""
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def is_expired(self) -> bool:
        age = (datetime.now(timezone.utc) - self.created_at).total_seconds()
        return age > STATE_TTL_SECONDS


_pending_states: Dict[str, _OAuthState] = {}


def _cleanup_states() -> None:
    """Remove expired states to prevent unbounded memory growth."""
    expired = [k for k, v in _pending_states.items() if v.is_expired()]
    for k in expired:
        del _pending_states[k]
    if expired:
        logger.debug("[OAuth] Cleaned up %d expired state(s)", len(expired))


# ── OAuth initiation ──────────────────────────────────────────────────────────

def get_oauth_url(platform: str, user_id: str = "") -> Dict[str, Any]:
    _cleanup_states()

    state = secrets.token_urlsafe(32)   # 256 bits entropy
    _pending_states[state] = _OAuthState(platform=platform, user_id=user_id)

    if platform == "youtube":
        url = yt_auth.get_auth_url(state)
    elif platform == "tiktok":
        url = tt_auth.get_auth_url(state)
    else:
        raise ValueError(f"Unsupported platform: {platform!r}")

    logger.info(
        "[OAuth] Flow initiated | platform=%s state=%s… ttl=%ds pending_total=%d",
        platform, state[:8], STATE_TTL_SECONDS, len(_pending_states),
    )
    return {"auth_url": url, "state": state, "platform": platform}


# ── OAuth callback ────────────────────────────────────────────────────────────

async def handle_oauth_callback(
    platform: str, code: str, state: str, db: AsyncSession, user_id: str = ""
) -> SocialChannel:
    _cleanup_states()

    pending = _pending_states.get(state)

    if pending is None:
        logger.warning(
            "[OAuth] Unknown state received | platform=%s state=%s…",
            platform, state[:8],
        )
        raise ValueError("Invalid or expired OAuth state — please start the authorization flow again")

    if pending.is_expired():
        del _pending_states[state]
        logger.warning(
            "[OAuth] Expired state received | platform=%s state=%s… age>%ds",
            platform, state[:8], STATE_TTL_SECONDS,
        )
        raise ValueError("OAuth state expired — please start the authorization flow again")

    if pending.platform != platform:
        logger.warning(
            "[OAuth] State platform mismatch | expected=%s got=%s state=%s…",
            pending.platform, platform, state[:8],
        )
        raise ValueError(f"OAuth state platform mismatch: expected {pending.platform!r}, got {platform!r}")

    # Prefer user_id from the state (stored at OAuth start); fall back to caller-supplied value
    resolved_user_id = pending.user_id or user_id
    del _pending_states[state]
    logger.info("[OAuth] Callback received | platform=%s state=%s…", platform, state[:8])

    # ── Token exchange ────────────────────────────────────────────────────────

    if platform == "youtube":
        tokens = await yt_auth.exchange_code(code)
        access  = tokens["access_token"]
        refresh = tokens.get("refresh_token")
        expires_at = datetime.now(timezone.utc) + timedelta(
            seconds=int(tokens.get("expires_in", 3600))
        )
        info = await yt_client.YouTubeClient(access).get_channel_info()

    elif platform == "tiktok":
        data    = await tt_auth.exchange_code(code)  # already returns inner data dict
        access  = data.get("access_token", "")
        refresh = data.get("refresh_token")
        open_id = data.get("open_id", "")
        expires_at = datetime.now(timezone.utc) + timedelta(
            seconds=int(data.get("expires_in", 86400))
        )
        logger.info(
            "[OAuth] TikTok token exchange result | open_id=%s… token_len=%d scopes=%s",
            open_id[:8] if open_id else "EMPTY",
            len(access),
            data.get("scope", "not_returned"),
        )
        if not access:
            raise ValueError("TikTok token exchange returned empty access_token")
        info = await tt_client.TikTokClient(access).get_user_info()

    else:
        raise ValueError(f"Unsupported platform: {platform!r}")

    # ── Upsert channel ────────────────────────────────────────────────────────

    existing = await db.execute(
        select(SocialChannel).where(
            SocialChannel.platform == platform,
            SocialChannel.platform_channel_id == info["platform_channel_id"],
        )
    )
    channel = existing.scalar_one_or_none()

    if channel:
        channel.access_token     = access
        channel.refresh_token    = refresh
        channel.token_expires_at = expires_at
        channel.name             = info["name"]
        channel.handle           = info.get("handle", channel.handle)
        channel.thumbnail_url    = info.get("thumbnail_url", channel.thumbnail_url)
        channel.is_active        = True
        channel.needs_reauth     = False   # reconectou → token válido de novo
        if resolved_user_id:
            channel.user_id = resolved_user_id
        logger.info(
            "[OAuth] Re-connected channel | platform=%s name=%r id=%s",
            platform, channel.name, channel.id,
        )
    else:
        channel = SocialChannel(
            platform=platform,
            platform_channel_id=info["platform_channel_id"],
            name=info["name"],
            handle=info.get("handle"),
            thumbnail_url=info.get("thumbnail_url"),
            access_token=access,
            refresh_token=refresh,
            token_expires_at=expires_at,
            user_id=resolved_user_id or None,
        )
        db.add(channel)
        logger.info(
            "[OAuth] New channel connected | platform=%s name=%r platform_id=%s",
            platform, channel.name, info["platform_channel_id"],
        )

    await db.commit()
    await db.refresh(channel)
    return channel


# ── Token refresh ─────────────────────────────────────────────────────────────

async def ensure_valid_token(channel: SocialChannel, db: AsyncSession) -> str:
    """Return a valid access token, transparently refreshing if needed."""
    now = datetime.now(timezone.utc)

    # Give a 2-minute buffer so we don't hand out a token that expires mid-request
    # SQLite returns naive datetimes even for timezone=True columns — normalise here.
    expires = channel.token_expires_at
    if expires is not None:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires > now + timedelta(minutes=2):
            return channel.access_token  # type: ignore[return-value]

    if not channel.refresh_token:
        raise ValueError(
            f"Token expired for channel {channel.id!r} and no refresh_token is stored. "
            "Please reconnect the channel."
        )

    logger.info("[OAuth] Token expired — refreshing | channel=%s platform=%s", channel.id, channel.platform)

    try:
        if channel.platform == Platform.youtube:
            tokens = await yt_auth.refresh_token(channel.refresh_token)
            channel.access_token = tokens["access_token"]
            if "refresh_token" in tokens:
                channel.refresh_token = tokens["refresh_token"]
            channel.token_expires_at = now + timedelta(seconds=int(tokens.get("expires_in", 3600)))

        elif channel.platform == Platform.tiktok:
            data = await tt_auth.refresh_token(channel.refresh_token)  # inner data dict
            channel.access_token = data.get("access_token", channel.access_token)
            if "refresh_token" in data:
                channel.refresh_token = data["refresh_token"]
            channel.token_expires_at = now + timedelta(seconds=int(data.get("expires_in", 86400)))
    except Exception as exc:
        # Refresh token morreu (revogado, expirado em modo Testing, senha alterada…).
        # Marca o canal para reconexão para a UI avisar — em vez de falhar em silêncio.
        channel.needs_reauth = True
        await db.commit()
        logger.warning("[OAuth] Refresh FALHOU — canal marcado p/ reconectar | channel=%s | %s", channel.id, exc)
        raise

    channel.needs_reauth = False
    await db.commit()
    logger.info("[OAuth] Token refreshed successfully | channel=%s", channel.id)
    return channel.access_token  # type: ignore[return-value]


# ── CRUD ──────────────────────────────────────────────────────────────────────

async def list_channels(db: AsyncSession, user_id: str | None = None) -> List[SocialChannel]:
    q = select(SocialChannel).where(SocialChannel.is_active == True)
    if user_id:
        q = q.where(
            (SocialChannel.user_id == user_id) | (SocialChannel.user_id == None)
        )
    result = await db.execute(q.order_by(SocialChannel.created_at))
    return list(result.scalars().all())


async def get_channel(channel_id: str, db: AsyncSession) -> Optional[SocialChannel]:
    result = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    return result.scalar_one_or_none()


async def disconnect_channel(channel_id: str, db: AsyncSession) -> bool:
    channel = await get_channel(channel_id, db)
    if not channel:
        return False
    channel.is_active = False
    await db.commit()
    logger.info("[OAuth] Channel disconnected | id=%s platform=%s name=%r", channel_id, channel.platform, channel.name)
    return True
