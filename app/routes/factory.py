"""
Channel Factory — endpoints de produção em série automatizada.

  POST /factory/series          — cria uma série (e agenda o 1º lote)
  GET  /factory/series          — lista séries do usuário
  GET  /factory/series/{id}     — detalhe de uma série
  PATCH /factory/series/{id}    — atualiza (enabled, cadência, etc.)
  DELETE /factory/series/{id}   — remove
  POST /factory/series/{id}/run — roda um lote AGORA (background)
  POST /factory/plan-preview    — prévia: planeja N temas sem produzir
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, delete

from app.auth.dependencies import get_current_user
from app.database import get_db_ctx

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/factory", tags=["channel-factory"])

_MAX_SERIES_PER_USER = 20


@router.post("/plan-preview", summary="Prévia de temas planejados (sem produzir)")
async def plan_preview(body: dict, user: dict = Depends(get_current_user)):
    from app.services.channel_factory.topic_planner import plan_series_topics
    niche = (body.get("niche") or "").strip()
    if len(niche) < 3:
        raise HTTPException(status_code=400, detail="Informe um nicho (mín. 3 caracteres).")
    n = max(1, min(int(body.get("n", 5)), 15))
    avoid = body.get("avoid_topics") or []
    buyer = bool(body.get("buyer_intent", False))
    topics = await asyncio.to_thread(plan_series_topics, niche, n, avoid, buyer)
    return {"niche": niche, "count": len(topics), "topics": topics}


@router.post("/series", summary="Criar série de produção")
async def create_series(body: dict, user: dict = Depends(get_current_user)):
    from app.models.channel_factory import ChannelSeries

    niche = (body.get("niche") or "").strip()
    if len(niche) < 3:
        raise HTTPException(status_code=400, detail="Informe um nicho válido.")

    async with get_db_ctx() as session:
        count = len((await session.execute(
            select(ChannelSeries).where(ChannelSeries.user_id == user["id"])
        )).scalars().all())
        if count >= _MAX_SERIES_PER_USER:
            raise HTTPException(status_code=400, detail=f"Limite de {_MAX_SERIES_PER_USER} séries.")

        fmt = body.get("fmt", "short")
        if fmt not in ("short", "longform"):
            fmt = "short"
        cadence = body.get("cadence", "once")
        if cadence not in ("once", "daily", "weekly"):
            cadence = "once"

        s = ChannelSeries(
            user_id=user["id"],
            name=(body.get("name") or "Minha Série")[:120],
            niche=niche[:300],
            fmt=fmt,
            duration=int(body.get("duration", 30)),
            minutes=int(body.get("minutes", 6)),
            style=body.get("style", "misterioso")[:50],
            language=body.get("language", "pt-BR")[:10],
            voice=body.get("voice", "masculina")[:20],
            voice_mode=body.get("voice_mode", "api")[:10],
            videos_per_run=max(1, min(int(body.get("videos_per_run", 3)), 10)),
            cadence=cadence,
            enabled=bool(body.get("enabled", True)),
            buyer_intent=bool(body.get("buyer_intent", False)),
            affiliate_link=(body.get("affiliate_link") or None),
            affiliate_pitch=(body.get("affiliate_pitch") or None),
            youtube_channel_id=body.get("youtube_channel_id") or None,
            auto_publish=bool(body.get("auto_publish", False)),
            youtube_privacy=body.get("youtube_privacy", "unlisted")[:20],
            status="idle",
            produced_topics=[],
            total_produced=0,
            next_run_at=datetime.utcnow() if body.get("enabled", True) else None,
        )
        session.add(s)
        await session.commit()
        sid = s.id

    return {"id": sid, "status": "created", "scheduled": bool(body.get("enabled", True))}


@router.get("/series", summary="Listar séries do usuário")
async def list_series(user: dict = Depends(get_current_user)):
    from app.models.channel_factory import ChannelSeries
    async with get_db_ctx() as session:
        rows = (await session.execute(
            select(ChannelSeries).where(ChannelSeries.user_id == user["id"])
            .order_by(ChannelSeries.created_at.desc())
        )).scalars().all()
    return {"series": [_serialize(s) for s in rows]}


@router.get("/series/{series_id}", summary="Detalhe da série")
async def get_series(series_id: str, user: dict = Depends(get_current_user)):
    s = await _get_owned(series_id, user["id"])
    return _serialize(s, full=True)


@router.patch("/series/{series_id}", summary="Atualizar série")
async def update_series(series_id: str, body: dict, user: dict = Depends(get_current_user)):
    from app.models.channel_factory import ChannelSeries
    allowed = {"name", "enabled", "cadence", "videos_per_run", "auto_publish",
               "youtube_channel_id", "youtube_privacy", "style", "voice", "minutes", "duration"}
    async with get_db_ctx() as session:
        s = (await session.execute(
            select(ChannelSeries).where(ChannelSeries.id == series_id, ChannelSeries.user_id == user["id"])
        )).scalar_one_or_none()
        if not s:
            raise HTTPException(status_code=404, detail="Série não encontrada.")
        for k, v in body.items():
            if k in allowed:
                setattr(s, k, v)
        # se reabilitou e não tem agendamento, agenda já
        if body.get("enabled") and s.next_run_at is None:
            s.next_run_at = datetime.utcnow()
        await session.commit()
    return {"status": "updated"}


@router.delete("/series/{series_id}", summary="Remover série")
async def remove_series(series_id: str, user: dict = Depends(get_current_user)):
    from app.models.channel_factory import ChannelSeries
    async with get_db_ctx() as session:
        s = (await session.execute(
            select(ChannelSeries).where(ChannelSeries.id == series_id, ChannelSeries.user_id == user["id"])
        )).scalar_one_or_none()
        if not s:
            raise HTTPException(status_code=404, detail="Série não encontrada.")
        await session.execute(delete(ChannelSeries).where(ChannelSeries.id == series_id))
        await session.commit()
    return {"status": "deleted"}


@router.post("/series/{series_id}/run", summary="Rodar um lote agora (background)")
async def run_now(series_id: str, user: dict = Depends(get_current_user)):
    """Dispara um lote imediatamente, em background (não bloqueia a resposta)."""
    s = await _get_owned(series_id, user["id"])
    from app.services.channel_factory.scheduler import _snapshot, _run_one_series
    snap = _snapshot(s)
    # roda em background — a geração leva minutos
    asyncio.create_task(_run_one_series(snap))
    return {"status": "started", "series_id": series_id,
            "message": f"Produzindo {snap.videos_per_run} vídeo(s) em background."}


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_owned(series_id: str, user_id: str):
    from app.models.channel_factory import ChannelSeries
    async with get_db_ctx() as session:
        s = (await session.execute(
            select(ChannelSeries).where(ChannelSeries.id == series_id, ChannelSeries.user_id == user_id)
        )).scalar_one_or_none()
        if not s:
            raise HTTPException(status_code=404, detail="Série não encontrada.")
        session.expunge(s)
        return s


def _serialize(s, full: bool = False) -> dict:
    d = {
        "id": s.id, "name": s.name, "niche": s.niche, "fmt": s.fmt,
        "cadence": s.cadence, "enabled": s.enabled, "status": s.status,
        "videos_per_run": s.videos_per_run, "total_produced": s.total_produced,
        "auto_publish": s.auto_publish,
        "next_run_at": s.next_run_at.isoformat() if s.next_run_at else None,
        "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }
    if full:
        d["produced_topics"] = list(s.produced_topics or [])
        d["last_error"] = s.last_error
        d["style"] = s.style
        d["minutes"] = s.minutes
        d["duration"] = s.duration
        d["buyer_intent"] = bool(getattr(s, "buyer_intent", False))
        d["affiliate_link"] = getattr(s, "affiliate_link", "") or ""
        d["affiliate_pitch"] = getattr(s, "affiliate_pitch", "") or ""
    return d
