"""
Subscription quota enforcement.

Usage: add `current_user: dict = Depends(require_video_quota)` to protected routes.
The dependency enforces, em ordem:
  1. Concorrência por usuário (in-memory)  → 429 se exceder
  2. Teto MENSAL de créditos               → 403 se exceder
  3. Teto DIÁRIO de créditos               → 403 se exceder
e então incrementa os contadores (mensal + diário) pelo peso do conteúdo.

Fails open on DB errors so outages never block users.

NOTA: o crédito é debitado na ADMISSÃO (antes do render). Spam de requisições
que falham ainda consome cota — proposital (anti-abuso). O contador de
concorrência é in-memory: não sobrevive a restart nem escala horizontalmente
(mesma limitação do rate-limiter por IP). Aceitável em instância única.
"""
from __future__ import annotations
import logging
import threading
from datetime import datetime
from typing import Optional

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.services.stripe_service import PLANS

logger = logging.getLogger(__name__)

# ── Concorrência por usuário (in-memory) ──────────────────────────────────────
_active_by_user: dict[str, int] = {}
_active_lock = threading.Lock()


def _acquire_slot(user_id: str, limit: int) -> bool:
    """Tenta ocupar um slot de geração simultânea. True se conseguiu."""
    with _active_lock:
        active = _active_by_user.get(user_id, 0)
        if limit > 0 and active >= limit:
            return False
        _active_by_user[user_id] = active + 1
        return True


def _release_slot(user_id: str) -> None:
    with _active_lock:
        active = _active_by_user.get(user_id, 0) - 1
        if active > 0:
            _active_by_user[user_id] = active
        else:
            _active_by_user.pop(user_id, None)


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


async def user_can_auto_publish(user_id: str, db: AsyncSession) -> bool:
    """True se o plano do usuário permite auto-publish no YouTube (ex.: Criadores).

    Usado pelos sistemas autônomos (Channel Factory, Pipeline) que rodam fora de um
    request — eles não têm current_user['plan'], então resolvem a capacidade aqui.
    Fail-safe: em erro retorna False (não publica).
    """
    try:
        sub = await get_user_subscription(user_id, db)
        plan = PLANS.get(sub["plan_id"], PLANS["free"])
        return bool(plan.get("auto_publish"))
    except Exception:
        return False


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


async def get_today_usage(user_id: str, db: AsyncSession) -> int:
    """Return videos_generated count for the current UTC day."""
    from app.models.billing import DailyUsage

    day_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(DailyUsage).where(
            DailyUsage.user_id == user_id,
            DailyUsage.day >= day_start,
        )
    )
    usage = result.scalar_one_or_none()
    return usage.videos_generated if usage else 0


async def increment_video_usage(user_id: str, db: AsyncSession, weight: int = 1) -> None:
    """Increment videos_generated (mensal + diário) by `weight`, upserting both rows."""
    from app.models.billing import DailyUsage, UsageTracking

    now = datetime.utcnow()
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # ── Mensal ────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(UsageTracking).where(
            UsageTracking.user_id == user_id,
            UsageTracking.period_start >= period_start,
        )
    )
    usage = result.scalar_one_or_none()
    if usage:
        usage.videos_generated += weight
        usage.updated_at = now
    else:
        db.add(
            UsageTracking(
                user_id=user_id,
                period_start=period_start,
                videos_generated=weight,
                videos_published=0,
                api_calls=0,
                updated_at=now,
            )
        )

    # ── Diário ────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(DailyUsage).where(
            DailyUsage.user_id == user_id,
            DailyUsage.day >= day_start,
        )
    )
    daily = result.scalar_one_or_none()
    if daily:
        daily.videos_generated += weight
        daily.updated_at = now
    else:
        db.add(
            DailyUsage(
                user_id=user_id,
                day=day_start,
                videos_generated=weight,
                updated_at=now,
            )
        )

    await db.commit()


async def refund_video_usage(user_id: str, db: AsyncSession, weight: int = 1) -> None:
    """
    Estorna `weight` créditos (mensal + diário) quando uma geração FALHA antes de
    produzir um vídeo. Nunca deixa o contador abaixo de zero. Best-effort.

    O crédito é debitado na ADMISSÃO (ver enforce_quota); se o render falhar, o
    usuário pagante não pode perder o crédito — este estorno é a contrapartida.
    """
    from app.models.billing import DailyUsage, UsageTracking

    now = datetime.utcnow()
    period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # ── Mensal ────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(UsageTracking).where(
            UsageTracking.user_id == user_id,
            UsageTracking.period_start >= period_start,
        )
    )
    usage = result.scalar_one_or_none()
    if usage:
        usage.videos_generated = max(0, usage.videos_generated - weight)
        usage.updated_at = now

    # ── Diário ────────────────────────────────────────────────────────────────
    result = await db.execute(
        select(DailyUsage).where(
            DailyUsage.user_id == user_id,
            DailyUsage.day >= day_start,
        )
    )
    daily = result.scalar_one_or_none()
    if daily:
        daily.videos_generated = max(0, daily.videos_generated - weight)
        daily.updated_at = now

    await db.commit()


def refund_video_usage_sync(user_id: str, weight: int = 1) -> None:
    """
    Wrapper síncrono de refund_video_usage para uso em generate_video (threadpool).
    Roda a coroutine no loop principal capturado no startup. Best-effort — falha
    de estorno nunca propaga para o cliente (já está em caminho de erro).
    """
    if not user_id:
        return

    async def _run():
        from app.database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            await refund_video_usage(user_id, db, weight=weight)

    try:
        import asyncio
        try:
            from app.main import _main_loop as loop
        except Exception:
            loop = None
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(_run(), loop).result(timeout=30)
        else:
            asyncio.run(_run())
    except Exception as exc:
        logger.warning("[usage_limiter] refund de crédito falhou para %s: %s", user_id, exc)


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


async def enforce_quota(
    current_user: dict,
    db: AsyncSession,
    weight: int = 1,
):
    """
    Núcleo de cota como ASYNC GENERATOR (dependency com teardown).

    Ordem: concorrência → mensal → diário → incrementa. Faz `yield` exatamente
    uma vez (sucesso ou fail-open) e libera o slot de concorrência no finally.

    Admins não têm limite de quota — bypassa todas as verificações.
    """
    user_id = current_user["id"]
    is_admin = current_user.get("role") == "admin"
    enriched = {**current_user, "subscription": {"plan_id": "free"}, "plan": PLANS["free"]}
    slot_acquired = False

    try:
        # Admins bypassa todos os limites
        if not is_admin:
            sub = await get_user_subscription(user_id, db)
            plan = PLANS.get(sub["plan_id"], PLANS["free"])
            enriched = {**current_user, "subscription": sub, "plan": plan}

            # 1) Concorrência por usuário (in-memory, atômico) ── antes de debitar ──
            climit = int(plan.get("concurrent_limit", 1) or 0)
            if climit > 0:
                if not _acquire_slot(user_id, climit):
                    raise HTTPException(
                        status_code=429,
                        detail={
                            "error": "concurrency_limit",
                            "message": (
                                f"Você já tem {climit} vídeo(s) sendo gerado(s) no plano "
                                f"{plan['name']}. Aguarde concluir ou faça upgrade."
                            ),
                            "concurrent_limit": climit,
                            "upgrade_url": "/billing",
                        },
                    )
                slot_acquired = True

            # 2) Teto MENSAL ──────────────────────────────────────────────────────
            mlimit: int = plan["video_limit"]
            if mlimit != -1:
                used = await get_current_period_usage(user_id, db)
                if used + weight > mlimit:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "quota_exceeded",
                            "message": (
                                f"Você atingiu o limite de {mlimit} vídeos/mês do plano "
                                f"{plan['name']}. Faça upgrade para continuar."
                            ),
                            "videos_used": used,
                            "videos_limit": mlimit,
                            "upgrade_url": "/billing",
                        },
                    )

            # 3) Teto DIÁRIO (uso justo) ──────────────────────────────────────────
            dlimit = int(plan.get("daily_limit", -1) or -1)
            if dlimit != -1:
                used_today = await get_today_usage(user_id, db)
                if used_today + weight > dlimit:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "daily_limit",
                            "message": (
                                f"Você atingiu o limite de {dlimit} vídeos/dia do plano "
                                f"{plan['name']}. Volte amanhã ou faça upgrade."
                            ),
                            "videos_used_today": used_today,
                            "daily_limit": dlimit,
                            "upgrade_url": "/billing",
                        },
                    )

        # 4) Debita crédito (mensal + diário) ─────────────────────────────────
        await increment_video_usage(user_id, db, weight=weight)

    except HTTPException:
        if slot_acquired:
            _release_slot(user_id)
            slot_acquired = False
        raise
    except Exception as exc:
        # Fail open — soluço de DB não pode bloquear o usuário
        logger.warning("[usage_limiter] quota check failed for %s: %s", user_id, exc)

    try:
        yield enriched
    finally:
        if slot_acquired:
            _release_slot(user_id)


async def require_video_quota(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Dependency para geração de Short (peso 1). Ver enforce_quota."""
    async for enriched in enforce_quota(current_user, db, weight=1):
        yield enriched
