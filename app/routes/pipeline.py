"""
Autonomous Pipeline API.
Prefix: /pipeline
"""
from __future__ import annotations
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pipeline", tags=["pipeline"])


def _now():
    return datetime.now(timezone.utc)


# ── Config ────────────────────────────────────────────────────────────────────

@router.get("/{channel_id}/config")
async def get_config(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.agents.pipeline_models import PipelineConfig
    r = await db.execute(select(PipelineConfig).where(PipelineConfig.channel_id == channel_id))
    cfg = r.scalar_one_or_none()
    if not cfg:
        return {
            "channel_id": channel_id, "style": "viral", "duration": 30,
            "language": "pt-BR", "voice": "masculina", "voice_mode": "api",
            "caption_style": "capcut", "background": "gradient",
            "privacy_status": "unlisted", "auto_publish": False,
            "min_urgency": "high", "enabled": False,
        }
    return {
        "channel_id": cfg.channel_id, "style": cfg.style, "duration": cfg.duration,
        "language": cfg.language, "voice": cfg.voice, "voice_mode": cfg.voice_mode,
        "caption_style": cfg.caption_style, "background": cfg.background,
        "privacy_status": cfg.privacy_status, "auto_publish": cfg.auto_publish,
        "min_urgency": cfg.min_urgency, "enabled": cfg.enabled,
    }


@router.post("/{channel_id}/config")
async def save_config(
    channel_id: str,
    body: dict,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.agents.pipeline_models import PipelineConfig
    r = await db.execute(select(PipelineConfig).where(PipelineConfig.channel_id == channel_id))
    cfg = r.scalar_one_or_none()
    if not cfg:
        cfg = PipelineConfig(
            id=str(uuid.uuid4()), channel_id=channel_id,
            user_id=user["id"],
        )
        db.add(cfg)

    fields = ["style","duration","language","voice","voice_mode","caption_style",
              "background","privacy_status","auto_publish","min_urgency","enabled"]
    for f in fields:
        if f in body:
            setattr(cfg, f, body[f])
    cfg.updated_at = _now()
    await db.commit()
    return {"status": "saved"}


# ── Run ───────────────────────────────────────────────────────────────────────

@router.post("/{channel_id}/run")
async def trigger_run(
    channel_id: str,
    body: dict,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger one autonomous pipeline cycle."""
    from app.models.agents.pipeline_models import PipelineRun, PipelineConfig
    from app.models.agents.channel_intel_enhanced_models import TrendAlertRecord

    # Config: UI override > saved DB config > defaults
    config_override = body.get("config_override", {})
    cfg_r = await db.execute(select(PipelineConfig).where(PipelineConfig.channel_id == channel_id))
    cfg = cfg_r.scalar_one_or_none()
    config = {}
    if cfg:
        config = {
            "style": cfg.style, "duration": cfg.duration, "language": cfg.language,
            "voice": cfg.voice, "voice_mode": cfg.voice_mode,
            "caption_style": cfg.caption_style, "background": cfg.background,
            "privacy_status": cfg.privacy_status, "auto_publish": cfg.auto_publish,
        }
    # UI override takes precedence for any key provided
    if config_override:
        config.update({k: v for k, v in config_override.items() if v is not None})

    # Topic: from body, or best alert, or default
    topic = body.get("topic", "").strip()
    alert_id = body.get("alert_id")
    urgency = "manual"

    if not topic:
        # Pick top unread alert
        alert_r = await db.execute(
            select(TrendAlertRecord)
            .where(TrendAlertRecord.channel_id == channel_id,
                   TrendAlertRecord.is_read.is_(False))
            .order_by(desc(TrendAlertRecord.trend_strength))
            .limit(1)
        )
        alert = alert_r.scalar_one_or_none()
        if alert:
            topic = alert.topic[:200]
            alert_id = alert.id
            urgency = alert.urgency
            alert.is_read = True
            await db.commit()

    if not topic:
        topic = body.get("topic") or "Conteúdo viral do canal"

    # Create run record
    run_id = str(uuid.uuid4())
    run = PipelineRun(
        id=run_id, channel_id=channel_id, user_id=user["id"],
        trigger_topic=topic, trigger_urgency=urgency,
        trend_alert_id=alert_id, status="running",
        current_step="setup", steps_log=[],
    )
    db.add(run)
    await db.commit()

    async def _exec():
        from app.database import AsyncSessionLocal
        from app.services.agents.autonomous_pipeline import run_pipeline
        async with AsyncSessionLocal() as bg_db:
            await run_pipeline(run_id, channel_id, user["id"], config, bg_db)

    background_tasks.add_task(_exec)
    return {"run_id": run_id, "topic": topic, "status": "started"}


# ── Status & History ──────────────────────────────────────────────────────────

@router.get("/{channel_id}/runs")
async def list_runs(
    channel_id: str,
    limit: int = 10,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.agents.pipeline_models import PipelineRun
    r = await db.execute(
        select(PipelineRun)
        .where(PipelineRun.channel_id == channel_id)
        .order_by(desc(PipelineRun.started_at))
        .limit(limit)
    )
    runs = list(r.scalars().all())
    return [_run_dict(run) for run in runs]


@router.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.agents.pipeline_models import PipelineRun
    r = await db.execute(select(PipelineRun).where(PipelineRun.id == run_id))
    run = r.scalar_one_or_none()
    if not run:
        raise HTTPException(404, "Run não encontrado")
    return _run_dict(run)


@router.post("/runs/{run_id}/approve")
async def approve_run(
    run_id: str,
    body: dict,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Approve a run that's waiting for manual publish."""
    from app.models.agents.pipeline_models import PipelineRun
    r = await db.execute(select(PipelineRun).where(PipelineRun.id == run_id))
    run = r.scalar_one_or_none()
    if not run or run.status != "waiting_approval":
        raise HTTPException(400, "Run não está aguardando aprovação")

    privacy = body.get("privacy_status", "unlisted")

    from app.services.agents.autonomous_pipeline import _publish_youtube
    result = await _publish_youtube(
        run.channel_id, run.video_filename,
        run.trigger_topic or "Vídeo gerado por IA",
        run.script or "", privacy, db
    )
    if result.get("video_id"):
        run.youtube_video_id = result["video_id"]
        run.youtube_url = f"https://youtu.be/{result['video_id']}"
        run.status = "completed"
        run.finished_at = _now()
        steps = list(run.steps_log or [])
        steps.append({"step": "publish", "status": "ok",
                       "message": f"Publicado manualmente: {run.youtube_url}",
                       "ts": _now().isoformat()})
        run.steps_log = steps
        await db.commit()
        return {"status": "published", "youtube_url": run.youtube_url}
    else:
        raise HTTPException(502, result.get("error", "Publish failed"))


def _run_dict(run) -> dict:
    return {
        "run_id": run.id, "channel_id": run.channel_id,
        "topic": run.trigger_topic, "urgency": run.trigger_urgency,
        "status": run.status, "current_step": run.current_step,
        "steps_log": run.steps_log or [],
        "error_message": run.error_message,
        "script_preview": (run.script or "")[:200] + "..." if run.script and len(run.script) > 200 else run.script,
        "video_filename": run.video_filename,
        "youtube_video_id": run.youtube_video_id,
        "youtube_url": run.youtube_url,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }
