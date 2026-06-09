"""
Agendador do Channel Factory — roda séries devidas na cadência configurada.

A cada tick (default 5 min) verifica séries com `enabled=True` e `next_run_at <= agora`,
produz um lote (em threadpool, pois geração é CPU-pesada) e reagenda conforme a cadência.

Cadências: once (roda uma vez e desativa) | daily | weekly.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta

from sqlalchemy import select

logger = logging.getLogger(__name__)

_task: asyncio.Task | None = None
_TICK_SECONDS = int(os.getenv("FACTORY_TICK_SECONDS", "300"))   # 5 min
_running_series: set[str] = set()   # evita rodar a mesma série em paralelo

_CADENCE_DELTA = {
    "daily": timedelta(days=1),
    "weekly": timedelta(weeks=1),
}


def start() -> None:
    global _task
    if _task and not _task.done():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.error("[FactoryScheduler] Sem event loop — não iniciado")
        return
    _task = loop.create_task(_run_loop(), name="factory-scheduler")
    logger.info("[FactoryScheduler] Iniciado | tick=%ds", _TICK_SECONDS)


def stop() -> None:
    global _task
    if _task and not _task.done():
        _task.cancel()
        logger.info("[FactoryScheduler] Parado")


async def _run_loop() -> None:
    await asyncio.sleep(40)   # deixa o app terminar de subir
    while True:
        try:
            await _tick()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("[FactoryScheduler] Tick falhou: %s", exc)
        await asyncio.sleep(_TICK_SECONDS)


async def _tick() -> None:
    from app.database import get_db_ctx
    from app.models.channel_factory import ChannelSeries

    now = datetime.utcnow()
    async with get_db_ctx() as session:
        due = (await session.execute(
            select(ChannelSeries).where(
                ChannelSeries.enabled == True,        # noqa: E712
                ChannelSeries.next_run_at != None,     # noqa: E711
                ChannelSeries.next_run_at <= now,
            )
        )).scalars().all()
        # snapshot dos campos (evita usar objeto detached depois)
        due_snapshot = [_snapshot(s) for s in due if s.id not in _running_series]

    if not due_snapshot:
        return

    logger.info("[FactoryScheduler] %d série(s) devida(s)", len(due_snapshot))
    for snap in due_snapshot:
        await _run_one_series(snap)


async def _run_one_series(snap) -> None:
    """Roda uma série em threadpool e persiste o resultado + reagendamento."""
    from app.database import get_db_ctx
    from app.models.channel_factory import ChannelSeries
    from app.services.channel_factory.series_engine import run_series_batch

    sid = snap.id
    if sid in _running_series:
        return
    _running_series.add(sid)
    try:
        # marca como running
        await _update_series(sid, {"status": "running"})

        # Auto-publish no YouTube é exclusivo de planos com a feature (Criadores).
        # Resolve a capacidade do DONO aqui (async) e passa pro engine.
        from app.database import get_db_ctx
        from app.services.usage_limiter import user_can_auto_publish
        async with get_db_ctx() as _db:
            _allow_pub = await user_can_auto_publish(snap.user_id, _db)

        # geração é síncrona/pesada → threadpool para não travar o loop
        result = await asyncio.to_thread(run_series_batch, snap, snap.videos_per_run, _allow_pub)

        updates = result.get("series_updates", {})
        # reagenda conforme cadência
        delta = _CADENCE_DELTA.get(snap.cadence)
        if delta:
            updates["next_run_at"] = datetime.utcnow() + delta
        else:  # once → desativa
            updates["next_run_at"] = None
            updates["enabled"] = False

        await _update_series(sid, updates)
        logger.info("[FactoryScheduler] Série %s: %d/%d produzidos",
                    sid, result.get("produced", 0), result.get("planned", 0))
    except Exception as exc:
        logger.exception("[FactoryScheduler] Série %s falhou: %s", sid, exc)
        await _update_series(sid, {"status": "error", "last_error": str(exc)[:500]})
    finally:
        _running_series.discard(sid)


async def _update_series(series_id: str, updates: dict) -> None:
    from app.database import get_db_ctx
    from app.models.channel_factory import ChannelSeries

    async with get_db_ctx() as session:
        s = (await session.execute(
            select(ChannelSeries).where(ChannelSeries.id == series_id)
        )).scalar_one_or_none()
        if not s:
            return
        for k, v in updates.items():
            setattr(s, k, v)
        await session.commit()


def _snapshot(s):
    """Cópia leve dos campos da série para uso fora da sessão DB."""
    from types import SimpleNamespace
    return SimpleNamespace(
        id=s.id, user_id=s.user_id, name=s.name, niche=s.niche,
        fmt=s.fmt, duration=s.duration, minutes=s.minutes, style=s.style,
        language=s.language, voice=s.voice, voice_mode=s.voice_mode,
        videos_per_run=s.videos_per_run, cadence=s.cadence,
        youtube_channel_id=s.youtube_channel_id, auto_publish=s.auto_publish,
        youtube_privacy=s.youtube_privacy, produced_topics=list(s.produced_topics or []),
        total_produced=s.total_produced or 0,
        buyer_intent=bool(getattr(s, "buyer_intent", False)),
        affiliate_link=getattr(s, "affiliate_link", "") or "",
        affiliate_pitch=getattr(s, "affiliate_pitch", "") or "",
    )
