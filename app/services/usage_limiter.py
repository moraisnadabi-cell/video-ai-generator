"""
Subscription quota enforcement.

Usage: add `current_user: dict = Depends(require_video_quota)` to protected routes.
The dependency checks the monthly video limit, increments the counter, and raises
HTTP 403 with structured data if the quota is exceeded.

Fails open on DB errors so outages never block users.
"""
from __future__ import annotations
import logging
from datetime import datetime
from typing import Optional

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.services.stripe_service import PLANS

logger = logging.getLogger(__name__)


async def get_user_subscription(user_id: str, db: AsyncSession) -> dict:
    """
    Return the active subscription dict for a user.
    Defaults to free plan if no paid subscription exists.
    """
    from app.models.billing import Subscription

    result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    sub = result.scalar_one_or_none()

    if not sub or sub.status not in ("active", "trialing"):
        return {
            "plan_id": "free",
            "status": "active",
            "stripe_customer_id": None,
            "stripe_subscription_id": None,
            "cancel_at_period_end": False,
            "current_period_end": None,
        }

    return {
        "plan_id": sub.plan_id,
        "status": sub.status,
        "stripe_customer_id": sub.stripe_customer_id,
        "stripe_subscription_id": sub.stripe_subscription_id,
        "cancel_at_period_end": sub.cancel_at_period_end,
        "current_period_end": sub.current_period_end,
    }


async def get_current_period_usage(user_id: str, db: AsyncSession) -> int:
    """Return videos_generated count for the current calendar month."""
    from app.models.billing import UsageTracking

    now = datetime.utcnow()
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(UsageTracking).where(
            UsageTracking.user_id == user_id,
            UsageTracking.period_start >= period_start,
        )
    )
    usage = result.scalar_one_or_none()
    return usage.videos_generated if usage else 0


async def increment_video_usage(user_id: str, db: AsyncSession) -> None:
    """Increment videos_generated for the current month, upserting the row."""
    from app.models.billing import UsageTracking

    now = datetime.utcnow()
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(UsageTracking).where(
            UsageTracking.user_id == user_id,
            UsageTracking.period_start >= period_start,
        )
    )
    usage = result.scalar_one_or_none()

    if usage:
        usage.videos_generated += 1
        usage.updated_at = now
    else:
        db.add(
            UsageTracking(
                user_id=user_id,
                period_start=period_start,
                videos_generated=1,
                videos_published=0,
                api_calls=0,
                updated_at=now,
            )
        )

    await db.commit()


async def increment_publish_usage(user_id: str, db: AsyncSession) -> None:
    """Increment videos_published for the current month."""
    from app.models.billing import UsageTracking

    now = datetime.utcnow()
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(UsageTracking).where(
            UsageTracking.user_id == user_id,
            UsageTracking.period_start >= period_start,
        )
    )
    usage = result.scalar_one_or_none()

    if usage:
        usage.videos_published += 1
        usage.updated_at = now
    else:
        db.add(
            UsageTracking(
                user_id=user_id,
                period_start=period_start,
                videos_generated=0,
                videos_published=1,
                api_calls=0,
                updated_at=now,
            )
        )

    await db.commit()


async def require_video_quota(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    FastAPI dependency for video generation endpoints.
    Checks the monthly quota, increments the counter, and raises 403 if exceeded.
    Returns the enriched user dict (includes `subscription` and `plan` keys).
    Fails open on DB errors to avoid blocking users during outages.
    """
    user_id = current_user["id"]

    try:
        sub = await get_user_subscription(user_id, db)
        plan = PLANS[sub["plan_id"]]
        limit: int = plan["video_limit"]

        if limit != -1:  # -1 = unlimited (Pro plan)
            used = await get_current_period_usage(user_id, db)
            if used >= limit:
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error": "quota_exceeded",
                        "message": (
                            f"Você atingiu o limite de {limit} vídeos/mês do plano {plan['name']}. "
                            "Faça upgrade para continuar."
                        ),
                        "videos_used": used,
                        "videos_limit": limit,
                        "upgrade_url": "/billing",
                    },
                )

        await increment_video_usage(user_id, db)
        return {**current_user, "subscription": sub, "plan": plan}

    except HTTPException:
        raise
    except Exception as exc:
        # Fail open — DB hiccup should not block the user
        logger.warning("[usage_limiter] quota check failed for %s: %s", user_id, exc)
        return {**current_user, "subscription": {"plan_id": "free"}, "plan": PLANS["free"]}
