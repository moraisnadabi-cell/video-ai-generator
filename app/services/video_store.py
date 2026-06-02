"""Persistência de metadados de vídeo no Postgres (fonte da verdade da listagem)
+ bridge sync→async para uso dentro do generate_video (que roda em threadpool).

Arquivos ficam no R2 (cloud_storage); os metadados aqui. Ambos persistem a redeploys.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "static" / "outputs"

_FIELDS = ("user_id", "topic", "style", "voice", "language", "caption_style",
           "duration", "viral_score", "size_mb", "r2_url", "thumb_url", "script")


async def upsert_video(fields: dict, db) -> None:
    """Insere/atualiza um registro de vídeo pela filename."""
    from sqlalchemy import select
    from app.models.video import Video

    fn = fields.get("filename")
    if not fn:
        return
    res = await db.execute(select(Video).where(Video.filename == fn))
    row = res.scalar_one_or_none()
    if row is None:
        row = Video(filename=fn)
        db.add(row)
    for k in _FIELDS:
        if fields.get(k) is not None:
            setattr(row, k, fields[k])
    ca = fields.get("created_at")
    if ca:
        try:
            if isinstance(ca, (int, float)) or (isinstance(ca, str) and ca.isdigit()):
                row.created_at = datetime.utcfromtimestamp(int(ca))
        except Exception:
            pass
    await db.commit()


def _meta_to_fields(meta: dict) -> dict:
    """Converte um meta JSON em campos do Video, calculando size/thumb do disco se houver."""
    fn = meta.get("filename", "")
    fields = {
        "filename": fn,
        "user_id": meta.get("user_id", ""),
        "topic": meta.get("topic", ""),
        "style": meta.get("style"),
        "voice": meta.get("voice"),
        "language": meta.get("language"),
        "caption_style": meta.get("caption_style"),
        "duration": int(meta.get("duration") or 0),
        "viral_score": (float(meta["viral_score"]) if meta.get("viral_score") not in (None, "") else None),
        "r2_url": meta.get("r2_url") or None,
        "thumb_url": meta.get("thumb_url") or None,
        "script": meta.get("script"),
        "created_at": meta.get("created_at"),
    }
    if meta.get("size_mb") is not None:
        fields["size_mb"] = meta["size_mb"]
    else:
        try:
            p = OUTPUT_DIR / fn
            if p.exists():
                fields["size_mb"] = round(p.stat().st_size / (1024 * 1024), 2)
        except Exception:
            pass
    if not fields["thumb_url"]:
        stem = fn[:-4] if fn.endswith(".mp4") else fn
        if (OUTPUT_DIR / f"thumb_{stem}.jpg").exists():
            fields["thumb_url"] = f"/static/outputs/thumb_{stem}.jpg"
    return fields


async def import_disk_meta(db) -> int:
    """Importa meta_*.json do disco para a tabela videos (idempotente). Backward-compat."""
    if not OUTPUT_DIR.exists():
        return 0
    n = 0
    for mp in OUTPUT_DIR.glob("meta_*.json"):
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
            if not meta.get("filename"):
                meta["filename"] = f"video_{mp.stem.replace('meta_', '', 1)}.mp4"
            await upsert_video(_meta_to_fields(meta), db)
            n += 1
        except Exception as e:
            logger.debug("[video_store] import %s falhou: %s", mp.name, e)
    return n


async def list_for_user(user_id: str, db) -> list[dict]:
    from sqlalchemy import select
    from app.models.video import Video
    res = await db.execute(
        select(Video).where(Video.user_id == user_id).order_by(Video.created_at.desc())
    )
    return [v.to_dict() for v in res.scalars().all()]


async def rows_for_user(user_id: str, db) -> list:
    from sqlalchemy import select
    from app.models.video import Video
    res = await db.execute(select(Video).where(Video.user_id == user_id))
    return list(res.scalars().all())


async def get_video(filename: str, db):
    from sqlalchemy import select
    from app.models.video import Video
    res = await db.execute(select(Video).where(Video.filename == filename))
    return res.scalar_one_or_none()


async def delete_for_user(filename: str, user_id: str, db) -> str:
    """Retorna 'ok' | 'not_found' | 'forbidden'."""
    from sqlalchemy import select, delete as _del
    from app.models.video import Video
    res = await db.execute(select(Video).where(Video.filename == filename))
    row = res.scalar_one_or_none()
    if row is None:
        return "not_found"
    if row.user_id and row.user_id != user_id:
        return "forbidden"
    await db.execute(_del(Video).where(Video.filename == filename))
    await db.commit()
    return "ok"


def record_meta_sync(meta: dict) -> None:
    """Grava o vídeo no DB a partir do generate_video (sync/threadpool). Best-effort."""
    fields = _meta_to_fields(meta)

    async def _run():
        from app.database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            await upsert_video(fields, db)

    try:
        import asyncio
        loop = None
        try:
            from app.main import _main_loop as loop
        except Exception:
            loop = None
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(_run(), loop).result(timeout=30)
        else:
            asyncio.run(_run())
    except Exception as e:
        logger.warning("[video_store] record_meta_sync falhou: %s", e)
