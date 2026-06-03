"""
Channel Intelligence API — endpoints for the learning agent dashboard.
Prefix: /channel-intel
"""
from __future__ import annotations
import logging
import asyncio
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/channel-intel", tags=["channel-intel"])


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_channel(channel_id: str, db: AsyncSession, user: dict | None = None):
    """Busca o canal e impõe isolamento por usuário.

    Só o dono (channel.user_id == user.id), canais legados sem dono
    (user_id NULL) ou um admin podem acessar. Caso contrário responde 404
    (não 403) para não revelar a existência do canal de outro usuário.
    """
    from app.models.social.channel import SocialChannel
    r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    ch = r.scalar_one_or_none()
    if not ch:
        raise HTTPException(404, f"Canal {channel_id} não encontrado.")
    if user is not None:
        owner = ch.user_id
        if owner is not None and owner != user.get("id") and user.get("role") != "admin":
            raise HTTPException(404, f"Canal {channel_id} não encontrado.")
    return ch


# ── Channels list ─────────────────────────────────────────────────────────────

@router.get("/channels")
async def list_channels(
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all connected channels with their latest insight summary."""
    from app.models.social.channel import SocialChannel
    from app.models.agents.channel_intel_models import ChannelInsightRecord

    # Isolamento por usuário: cada um vê só os próprios canais (+ legados sem
    # dono). Admin vê todos.
    q = select(SocialChannel).where(SocialChannel.is_active.is_(True))
    if user.get("role") != "admin":
        q = q.where(
            (SocialChannel.user_id == user.get("id")) | (SocialChannel.user_id.is_(None))
        )
    r = await db.execute(q)
    channels = list(r.scalars().all())

    result = []
    for ch in channels:
        platform = ch.platform.value if hasattr(ch.platform, "value") else str(ch.platform)
        ins_r = await db.execute(
            select(ChannelInsightRecord)
            .where(ChannelInsightRecord.channel_id == ch.id)
            .order_by(desc(ChannelInsightRecord.generated_at))
            .limit(1)
        )
        insight = ins_r.scalar_one_or_none()
        result.append({
            "channel_id": ch.id,
            "name": ch.name,
            "platform": platform,
            "handle": ch.handle,
            "is_active": ch.is_active,
            "latest_insight_summary": insight.summary if insight else None,
            "latest_insight_at": insight.generated_at.isoformat() if insight else None,
            "videos_analyzed": insight.videos_analyzed if insight else 0,
            "avg_views": insight.avg_views if insight else 0,
        })
    return result


# ── Diagnóstico ───────────────────────────────────────────────────────────────

@router.get("/{channel_id}/diagnose")
async def diagnose_channel(
    channel_id: str,
    run_sync: bool = False,
    run_collect: bool = False,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Diagnóstico ao vivo: token, chamada real à API, contagem de vídeos/snapshots.

    Mostra o erro REAL (em vez da mensagem genérica de 500) para descobrir
    por que o dashboard fica vazio. Não expõe tokens.

    Query params (opcionais):
      ?run_sync=1     → roda sync_videos SÍNCRONO e reporta quantos vídeos entraram
      ?run_collect=1  → roda a coleta de analytics SÍNCRONA e reporta snapshots
    """
    from app.models.social.video import SocialVideo
    from app.models.analytics.snapshot import AnalyticsSnapshot
    from app.services.social.channel_service import ensure_valid_token
    from app.integrations.youtube.client import YouTubeClient
    from sqlalchemy import func

    ch = await _get_channel(channel_id, db, user)

    out: dict = {
        "channel_id": ch.id,
        "name": ch.name,
        "platform": ch.platform.value if hasattr(ch.platform, "value") else str(ch.platform),
        "is_active": ch.is_active,
        "channel_user_id": ch.user_id,
        "requested_by_user_id": user.get("id"),
        "has_refresh_token": bool(ch.refresh_token),
        "token_expires_at": ch.token_expires_at.isoformat() if ch.token_expires_at else None,
    }

    # 1. Token: tenta obter um access token válido (refresh se preciso)
    token = None
    try:
        token = await ensure_valid_token(ch, db)
        out["token_status"] = "ok"
    except Exception as exc:
        out["token_status"] = "FALHOU"
        out["token_error"] = f"{type(exc).__name__}: {exc}"

    # 2. Chamada real à API do YouTube (só se temos token)
    if token:
        try:
            info = await YouTubeClient(token).get_channel_info()
            out["youtube_api"] = "ok"
            out["youtube_video_count"] = info.get("video_count")
            out["youtube_subscriber_count"] = info.get("subscriber_count")
        except Exception as exc:
            out["youtube_api"] = "FALHOU"
            detail = ""
            resp = getattr(exc, "response", None)
            if resp is not None:
                try:
                    detail = f" | http={resp.status_code} body={resp.text[:300]}"
                except Exception:
                    pass
            out["youtube_api_error"] = f"{type(exc).__name__}: {exc}{detail}"

    # 3. Ações síncronas opcionais (sync / collect) com erro real reportado
    if run_sync:
        try:
            from app.services.social.video_service import sync_videos
            synced = await sync_videos(ch, db)
            out["run_sync_result"] = f"ok — {len(synced)} vídeo(s) sincronizado(s)"
        except Exception as exc:
            out["run_sync_result"] = f"FALHOU — {type(exc).__name__}: {exc}"

    if run_collect:
        try:
            from app.services.analytics.youtube_collector import collect_channel
            saved = await collect_channel(ch, db)
            out["run_collect_result"] = f"ok — {saved} snapshot(s) salvos"
        except Exception as exc:
            out["run_collect_result"] = f"FALHOU — {type(exc).__name__}: {exc}"

    # 4. Estado no banco (após as ações, se houver)
    vids = await db.execute(
        select(func.count()).select_from(SocialVideo).where(SocialVideo.channel_id == channel_id)
    )
    snaps = await db.execute(
        select(func.count()).select_from(AnalyticsSnapshot).where(AnalyticsSnapshot.channel_id == channel_id)
    )
    out["videos_synced_in_db"] = vids.scalar() or 0
    out["analytics_snapshots_in_db"] = snaps.scalar() or 0

    return out


# ── Insights ──────────────────────────────────────────────────────────────────

@router.get("/{channel_id}/insights")
async def get_insights(
    channel_id: str,
    limit: int = 5,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the latest AI-generated insights for a channel."""
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_models import ChannelInsightRecord

    r = await db.execute(
        select(ChannelInsightRecord)
        .where(ChannelInsightRecord.channel_id == channel_id)
        .order_by(desc(ChannelInsightRecord.generated_at))
        .limit(limit)
    )
    insights = list(r.scalars().all())
    return [
        {
            "id": i.id,
            "summary": i.summary,
            "full_analysis": i.full_analysis,
            "strengths": i.strengths or [],
            "weaknesses": i.weaknesses or [],
            "opportunities": i.opportunities or [],
            "videos_analyzed": i.videos_analyzed,
            "avg_views": i.avg_views,
            "avg_engagement": i.avg_engagement,
            "avg_completion": i.avg_completion,
            "top_video_title": i.top_video_title,
            "top_video_views": i.top_video_views,
            "source": i.source,
            "generated_at": i.generated_at.isoformat() if i.generated_at else None,
        }
        for i in insights
    ]


# ── Patterns ──────────────────────────────────────────────────────────────────

@router.get("/{channel_id}/patterns")
async def get_patterns(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get learned channel patterns (latest cycle)."""
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_models import ChannelPatternRecord

    r = await db.execute(
        select(ChannelPatternRecord)
        .where(ChannelPatternRecord.channel_id == channel_id)
        .order_by(desc(ChannelPatternRecord.learned_at))
        .limit(1)
    )
    p = r.scalar_one_or_none()
    if not p:
        return {"message": "Nenhum padrão aprendido ainda. Execute uma análise primeiro."}
    return {
        "channel_id": p.channel_id,
        "best_topics": p.best_topics or [],
        "best_durations": p.best_durations or [],
        "best_hook_style": p.best_hook_style,
        "best_posting_hour": p.best_posting_hour,
        "avg_views_top10": p.avg_views_top10,
        "avg_views_bottom10": p.avg_views_bottom10,
        "performance_ratio": p.performance_ratio,
        "views_trend": p.views_trend,
        "engagement_trend": p.engagement_trend,
        "learned_at": p.learned_at.isoformat() if p.learned_at else None,
    }


# ── Recommendations ───────────────────────────────────────────────────────────

@router.get("/{channel_id}/recommendations")
async def get_recommendations(
    channel_id: str,
    limit: int = 5,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get AI content recommendations for the channel."""
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_models import ContentRecommendationRecord

    r = await db.execute(
        select(ContentRecommendationRecord)
        .where(ContentRecommendationRecord.channel_id == channel_id)
        .order_by(desc(ContentRecommendationRecord.created_at))
        .limit(limit)
    )
    recs = list(r.scalars().all())
    return [
        {
            "id": r.id,
            "topic": r.topic,
            "hook_style": r.hook_style,
            "suggested_duration": r.suggested_duration,
            "posting_hour": r.posting_hour,
            "format_type": r.format_type,
            "reasoning": r.reasoning,
            "predicted_views": r.predicted_views,
            "confidence": r.confidence,
            "used": r.used,
            "source": r.source,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in recs
    ]


# ── Performance data (for charts) ─────────────────────────────────────────────

@router.get("/{channel_id}/performance")
async def get_performance(
    channel_id: str,
    days: int = 30,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get performance time-series data for charts + top/worst videos."""
    await _get_channel(channel_id, db, user)
    from app.models.analytics.snapshot import AnalyticsSnapshot
    from app.models.social.video import SocialVideo
    from datetime import timedelta, timezone, datetime
    from sqlalchemy import and_

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # Channel-level time series (snapshots with no video_id = channel aggregate)
    hist_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(
            and_(
                AnalyticsSnapshot.channel_id == channel_id,
                AnalyticsSnapshot.video_id.is_(None),
                AnalyticsSnapshot.collected_at >= cutoff,
            )
        )
        .order_by(AnalyticsSnapshot.collected_at)
    )
    history = [
        {
            "date": s.collected_at.strftime("%Y-%m-%d") if s.collected_at else "",
            "views": int(s.views or 0),
            "engagement_rate": round(float(s.engagement_rate or 0), 2),
            "ctr": round(float(s.ctr or 0), 2),
        }
        for s in hist_r.scalars().all()
    ]

    # Videos for this channel
    vid_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(50)
    )
    videos = list(vid_r.scalars().all())

    video_perf = []
    for v in videos:
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == v.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        video_perf.append({
            "id": v.id,
            "title": (v.title or "Sem título")[:80],
            "published_at": v.published_at.strftime("%Y-%m-%d") if v.published_at else "",
            "duration_seconds": int(v.duration_seconds or 0),
            "views": int(snap.views or 0) if snap else 0,
            "likes": int(snap.likes or 0) if snap else 0,
            "comments": int(snap.comments or 0) if snap else 0,
            "completion_rate": round(float(snap.completion_rate or 0), 1) if snap else 0,
            "ctr": round(float(snap.ctr or 0), 2) if snap else 0,
            "engagement_rate": round(float(snap.engagement_rate or 0), 2) if snap else 0,
        })

    video_perf.sort(key=lambda x: x["views"], reverse=True)
    return {
        "history": history,
        "top_videos": video_perf[:10],
        "all_videos": video_perf,
        "total_videos": len(video_perf),
    }


# ── Manual trigger ────────────────────────────────────────────────────────────

@router.post("/{channel_id}/analyze")
async def trigger_analysis(
    channel_id: str,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger a learning cycle in the background (non-blocking)."""
    await _get_channel(channel_id, db, user)

    async def _run():
        from app.database import AsyncSessionLocal
        from app.services.agents.channel_learning_agent import run_analysis
        async with AsyncSessionLocal() as bg_db:
            await run_analysis(channel_id, bg_db)

    background_tasks.add_task(_run)
    return {"status": "started", "message": "Análise iniciada em background. Aguarde ~20s e recarregue."}


# ── Mark recommendation as used ──────────────────────────────────────────────

@router.post("/recommendations/{rec_id}/use")
async def mark_recommendation_used(
    rec_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark a recommendation as used (feeds back into the learning loop)."""
    from app.models.agents.channel_intel_models import ContentRecommendationRecord
    r = await db.execute(
        select(ContentRecommendationRecord).where(ContentRecommendationRecord.id == rec_id)
    )
    rec = r.scalar_one_or_none()
    if not rec:
        raise HTTPException(404, "Recomendação não encontrada.")
    rec.used = True
    await db.commit()
    return {"status": "marked_as_used"}


# ── Calendar ──────────────────────────────────────────────────────────────────

@router.get("/{channel_id}/calendar")
async def get_calendar(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.services.agents.channel_intel_enhanced import get_calendar as _get_cal
    return await _get_cal(channel_id, db)


@router.post("/{channel_id}/calendar/generate")
async def generate_calendar(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.services.agents.channel_intel_enhanced import generate_calendar as _gen
    entries = await _gen(channel_id, db)
    return {"status": "ok", "entries": len(entries)}


@router.patch("/{channel_id}/calendar/{entry_id}/status")
async def update_calendar_status(
    channel_id: str,
    entry_id: str,
    body: dict,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_enhanced_models import ContentCalendarEntry
    r = await db.execute(
        select(ContentCalendarEntry)
        .where(ContentCalendarEntry.id == entry_id,
               ContentCalendarEntry.channel_id == channel_id)
    )
    entry = r.scalar_one_or_none()
    if not entry:
        raise HTTPException(404, "Entrada não encontrada.")
    status = body.get("status", "pending")
    if status in ("pending", "published", "skipped"):
        entry.status = status
        await db.commit()
    return {"status": entry.status}


# ── Per-video analysis ────────────────────────────────────────────────────────

@router.get("/{channel_id}/videos/{video_id}/analysis")
async def get_video_analysis(
    channel_id: str,
    video_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_enhanced_models import VideoPerformanceAnalysis
    r = await db.execute(
        select(VideoPerformanceAnalysis)
        .where(VideoPerformanceAnalysis.video_id == video_id)
        .order_by(desc(VideoPerformanceAnalysis.analyzed_at))
        .limit(1)
    )
    a = r.scalar_one_or_none()
    if not a:
        return {"analyzed": False}
    return {
        "analyzed": True, "video_id": a.video_id, "video_title": a.video_title,
        "viral_score": a.viral_score, "grade": a.grade,
        "summary": a.summary, "full_analysis": a.full_analysis,
        "strengths": a.strengths or [], "weaknesses": a.weaknesses or [],
        "suggestions": a.suggestions or [],
        "metrics": {"views": a.views, "engagement_rate": a.engagement_rate,
                    "completion_rate": a.completion_rate, "ctr": a.ctr},
        "vs_channel": {"views": a.vs_avg_views, "engagement": a.vs_avg_engagement},
        "analyzed_at": a.analyzed_at.isoformat() if a.analyzed_at else None,
    }


@router.post("/{channel_id}/videos/{video_id}/analyze")
async def analyze_video(
    channel_id: str,
    video_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.services.agents.channel_intel_enhanced import analyze_video as _analyze
    return await _analyze(video_id, channel_id, db)


# ── Niche Benchmarks ──────────────────────────────────────────────────────────

@router.get("/{channel_id}/benchmarks")
async def get_benchmarks(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_enhanced_models import NicheBenchmarkRecord
    r = await db.execute(
        select(NicheBenchmarkRecord)
        .where(NicheBenchmarkRecord.channel_id == channel_id)
        .order_by(desc(NicheBenchmarkRecord.fetched_at))
        .limit(1)
    )
    b = r.scalar_one_or_none()
    if not b:
        return {"fetched": False}
    return {
        "fetched": True, "niche": b.niche, "platform": b.platform,
        "saturation_score": b.saturation_score, "opportunity_score": b.opportunity_score,
        "metrics": [
            {"metric": "Views médias", "channel": b.channel_avg_views,
             "benchmark": b.bench_avg_views, "unit": ""},
            {"metric": "Engajamento", "channel": b.channel_engagement_rate,
             "benchmark": b.bench_engagement_rate, "unit": "%"},
            {"metric": "Conclusão", "channel": b.channel_completion_rate,
             "benchmark": b.bench_completion_rate, "unit": "%"},
            {"metric": "CTR", "channel": b.channel_ctr, "benchmark": b.bench_ctr, "unit": "%"},
        ],
        "summary": b.summary, "source": b.source,
        "fetched_at": b.fetched_at.isoformat() if b.fetched_at else None,
    }


@router.post("/{channel_id}/benchmarks/fetch")
async def fetch_benchmarks(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.services.agents.channel_intel_enhanced import fetch_benchmarks as _fetch
    return await _fetch(channel_id, db)


# ── Trend Alerts ──────────────────────────────────────────────────────────────

@router.get("/{channel_id}/alerts")
async def get_alerts(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.models.agents.channel_intel_enhanced_models import TrendAlertRecord
    r = await db.execute(
        select(TrendAlertRecord)
        .where(TrendAlertRecord.channel_id == channel_id)
        .order_by(TrendAlertRecord.trend_strength.desc())
        .limit(10)
    )
    return [
        {
            "id": a.id, "topic": a.topic, "urgency": a.urgency,
            "window_days": a.window_days, "trend_strength": a.trend_strength,
            "opportunity_score": a.opportunity_score,
            "suggested_hook": a.suggested_hook, "reasoning": a.reasoning,
            "is_read": a.is_read,
            "detected_at": a.detected_at.isoformat() if a.detected_at else None,
        }
        for a in r.scalars().all()
    ]


@router.post("/{channel_id}/alerts/refresh")
async def refresh_alerts(
    channel_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_channel(channel_id, db, user)
    from app.services.agents.channel_intel_enhanced import detect_trends
    alerts = await detect_trends(channel_id, db)
    return {"status": "ok", "alerts": len(alerts)}


@router.patch("/alerts/{alert_id}/read")
async def mark_alert_read(
    alert_id: str,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.agents.channel_intel_enhanced_models import TrendAlertRecord
    r = await db.execute(select(TrendAlertRecord).where(TrendAlertRecord.id == alert_id))
    a = r.scalar_one_or_none()
    if a:
        a.is_read = True
        await db.commit()
    return {"status": "read"}
