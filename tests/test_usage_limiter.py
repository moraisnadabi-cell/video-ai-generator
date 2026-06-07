"""
Testes do enforcement de cota (app/services/usage_limiter.py).

Cobre o que sustenta a monetização: limite mensal, limite diário, concorrência
por usuário e o ESTORNO de crédito em falha (regressão direta da mudança feita
para não punir o pagante quando o render falha).
"""
from datetime import datetime

import pytest
from fastapi import HTTPException

from app.services import usage_limiter as ul
from app.services.usage_limiter import (
    enforce_quota,
    get_current_period_usage,
    get_today_usage,
    increment_video_usage,
    refund_video_usage,
)
from app.models.billing import DailyUsage, UsageTracking


@pytest.fixture(autouse=True)
def _reset_concurrency():
    """O contador de concorrência é global (in-memory) — zera entre testes."""
    ul._active_by_user.clear()
    yield
    ul._active_by_user.clear()


def _month_start() -> datetime:
    return datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _day_start() -> datetime:
    return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


async def _run_quota(user: dict, db, weight: int = 1) -> dict:
    """Itera enforce_quota uma vez e fecha (libera o slot de concorrência)."""
    gen = enforce_quota(user, db, weight=weight)
    enriched = await gen.__anext__()
    await gen.aclose()
    return enriched


# ── Caminho feliz ──────────────────────────────────────────────────────────────

async def test_free_user_under_limit_debits_credit(db):
    enriched = await _run_quota({"id": "u1", "email": "a@b.c"}, db)

    assert enriched["plan"]["name"] == "Free"
    assert await get_current_period_usage("u1", db) == 1
    assert await get_today_usage("u1", db) == 1


# ── Limite mensal ────────────────────────────────────────────────────────────────

async def test_monthly_limit_blocks_with_403(db):
    # Free = 5 vídeos/mês. Pré-carrega 5 no mês (diário zerado, não interfere).
    db.add(UsageTracking(
        user_id="u1", period_start=_month_start(),
        videos_generated=5, videos_published=0, api_calls=0,
        updated_at=datetime.utcnow(),
    ))
    await db.commit()

    with pytest.raises(HTTPException) as ei:
        await _run_quota({"id": "u1", "email": "a@b.c"}, db)

    assert ei.value.status_code == 403
    assert ei.value.detail["error"] == "quota_exceeded"
    # Não debitou crédito extra ao bloquear
    assert await get_current_period_usage("u1", db) == 5


# ── Limite diário ────────────────────────────────────────────────────────────────

async def test_daily_limit_blocks_with_403(db):
    # Free = 2/dia. Mensal em 2 (sob o teto de 5), diário no teto.
    db.add(UsageTracking(
        user_id="u1", period_start=_month_start(),
        videos_generated=2, videos_published=0, api_calls=0,
        updated_at=datetime.utcnow(),
    ))
    db.add(DailyUsage(
        user_id="u1", day=_day_start(),
        videos_generated=2, updated_at=datetime.utcnow(),
    ))
    await db.commit()

    with pytest.raises(HTTPException) as ei:
        await _run_quota({"id": "u1", "email": "a@b.c"}, db)

    assert ei.value.status_code == 403
    assert ei.value.detail["error"] == "daily_limit"


# ── Concorrência por usuário ─────────────────────────────────────────────────────

async def test_concurrency_limit_blocks_second_generation(db):
    user = {"id": "u1", "email": "a@b.c"}

    # Primeira geração mantém o slot ocupado (não fechamos o generator).
    gen1 = enforce_quota(user, db)
    await gen1.__anext__()

    with pytest.raises(HTTPException) as ei:
        gen2 = enforce_quota(user, db)
        await gen2.__anext__()

    assert ei.value.status_code == 429
    assert ei.value.detail["error"] == "concurrency_limit"

    await gen1.aclose()  # libera o slot


# ── Estorno de crédito (anti-punição do pagante) ─────────────────────────────────

async def test_refund_decrements_monthly_and_daily(db):
    await increment_video_usage("u1", db, weight=1)
    assert await get_current_period_usage("u1", db) == 1
    assert await get_today_usage("u1", db) == 1

    await refund_video_usage("u1", db, weight=1)
    assert await get_current_period_usage("u1", db) == 0
    assert await get_today_usage("u1", db) == 0


async def test_refund_floors_at_zero(db):
    await increment_video_usage("u1", db, weight=1)
    await refund_video_usage("u1", db, weight=1)
    # Estorno repetido nunca deixa o contador negativo
    await refund_video_usage("u1", db, weight=1)
    assert await get_current_period_usage("u1", db) == 0
    assert await get_today_usage("u1", db) == 0
