"""
Channel Learning Agent — Phase: Channel Intelligence.

Reads YouTube/TikTok analytics from DB, runs statistical analysis,
calls Groq to generate Portuguese insights, stores results back to DB.

Entry point: run_analysis(channel_id) — called by scheduler after each collection.
"""
from __future__ import annotations

import json
import logging
import os
import re
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean, median
from typing import Any

from pathlib import Path as _Path
from dotenv import load_dotenv as _load_dotenv
_load_dotenv(dotenv_path=_Path(__file__).parent.parent.parent.parent / ".env", override=False)

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
_GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
_GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")


# ── Main entry point ──────────────────────────────────────────────────────────

async def run_analysis(channel_id: str, db: AsyncSession) -> bool:
    """
    Full learning cycle for one channel.
    1. Load data from DB
    2. Compute statistics
    3. Generate Groq insights (PT-BR)
    4. Store results
    Returns True if successful.
    """
    try:
        data = await _load_channel_data(channel_id, db)
        if not data or data["total_videos"] == 0:
            logger.info("[ChannelAgent] No videos yet for channel=%s — skipping", channel_id)
            return False

        stats = _compute_stats(data)
        patterns = await _save_patterns(channel_id, data["platform"], stats, db)
        insight = await _generate_insight(channel_id, data, stats, db)
        await _generate_recommendation(channel_id, data["platform"], stats, db)

        logger.info(
            "[ChannelAgent] Analysis complete | channel=%s videos=%d source=%s",
            channel_id, data["total_videos"], insight.source,
        )
        return True
    except Exception as exc:
        logger.exception("[ChannelAgent] Analysis failed | channel=%s: %s", channel_id, exc)
        return False


# ── Data loading ──────────────────────────────────────────────────────────────

async def _load_channel_data(channel_id: str, db: AsyncSession) -> dict | None:
    from app.models.social.channel import SocialChannel
    from app.models.social.video import SocialVideo
    from app.models.analytics.snapshot import AnalyticsSnapshot

    # Channel info
    ch_r = await db.execute(select(SocialChannel).where(SocialChannel.id == channel_id))
    channel = ch_r.scalar_one_or_none()
    if not channel:
        return None

    platform = channel.platform.value if hasattr(channel.platform, "value") else str(channel.platform)

    # All videos
    vid_r = await db.execute(
        select(SocialVideo)
        .where(SocialVideo.channel_id == channel_id)
        .order_by(desc(SocialVideo.published_at))
        .limit(100)
    )
    videos = list(vid_r.scalars().all())
    if not videos:
        return {"channel": channel, "platform": platform, "total_videos": 0, "videos_data": []}

    # Latest snapshot per video
    videos_data = []
    for v in videos:
        snap_r = await db.execute(
            select(AnalyticsSnapshot)
            .where(AnalyticsSnapshot.video_id == v.id)
            .order_by(desc(AnalyticsSnapshot.collected_at))
            .limit(1)
        )
        snap = snap_r.scalar_one_or_none()
        videos_data.append({
            "id": v.id,
            "title": v.title or "Sem título",
            "duration_seconds": v.duration_seconds or 0,
            "published_at": v.published_at,
            "views": snap.views if snap else 0,
            "likes": snap.likes if snap else 0,
            "comments": snap.comments if snap else 0,
            "shares": snap.shares if snap else 0,
            "watch_time": snap.watch_time if snap else 0,
            "completion_rate": snap.completion_rate if snap else 0,
            "ctr": snap.ctr if snap else 0,
            "engagement_rate": snap.engagement_rate if snap else 0,
            "avg_view_duration": snap.average_view_duration if snap else 0,
        })

    # Historical channel-level snapshots (last 30 days)
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    hist_r = await db.execute(
        select(AnalyticsSnapshot)
        .where(
            AnalyticsSnapshot.channel_id == channel_id,
            AnalyticsSnapshot.video_id.is_(None),
            AnalyticsSnapshot.collected_at >= cutoff,
        )
        .order_by(AnalyticsSnapshot.collected_at)
    )
    channel_history = [
        {
            "date": s.collected_at.isoformat() if s.collected_at else "",
            "views": s.views,
            "engagement_rate": s.engagement_rate,
        }
        for s in hist_r.scalars().all()
    ]

    return {
        "channel": channel,
        "platform": platform,
        "channel_name": channel.name or "Canal",
        "total_videos": len(videos_data),
        "videos_data": videos_data,
        "channel_history": channel_history,
    }


# ── Statistics ────────────────────────────────────────────────────────────────

def _compute_stats(data: dict) -> dict:
    vds = data["videos_data"]
    if not vds:
        return {}

    def avg(key): return mean(v[key] for v in vds if v[key] > 0) if any(v[key] > 0 for v in vds) else 0

    sorted_by_views = sorted(vds, key=lambda x: x["views"], reverse=True)
    top10 = sorted_by_views[:10]
    bottom10 = sorted_by_views[-10:] if len(sorted_by_views) >= 10 else sorted_by_views

    # Duration buckets
    dur_buckets: dict[str, list] = defaultdict(list)
    for v in vds:
        d = v["duration_seconds"]
        if d <= 15:   dur_buckets["≤15s"].append(v["views"])
        elif d <= 30: dur_buckets["16-30s"].append(v["views"])
        elif d <= 60: dur_buckets["31-60s"].append(v["views"])
        elif d <= 180: dur_buckets["1-3min"].append(v["views"])
        else:          dur_buckets[">3min"].append(v["views"])
    best_durations = sorted(
        [{"range": k, "avg_views": int(mean(v))} for k, v in dur_buckets.items() if v],
        key=lambda x: x["avg_views"], reverse=True
    )

    # Topic extraction from titles
    topic_words: dict[str, list] = defaultdict(list)
    stopwords = {"como", "para", "com", "que", "no", "na", "do", "da", "de", "em", "uma", "um",
                 "the", "how", "to", "and", "in", "my", "is", "a", "of", "this"}
    for v in vds:
        words = re.findall(r'\b\w{4,}\b', (v["title"] or "").lower())
        for w in words:
            if w not in stopwords:
                topic_words[w].append(v["views"])
    best_topics = sorted(
        [{"topic": k, "avg_views": int(mean(v)), "count": len(v)} for k, v in topic_words.items() if len(v) >= 2],
        key=lambda x: x["avg_views"], reverse=True
    )[:10]

    # Views trend (channel history)
    history = data.get("channel_history", [])
    views_trend = "stable"
    if len(history) >= 4:
        half = len(history) // 2
        old_avg = mean(h["views"] for h in history[:half]) if history[:half] else 0
        new_avg = mean(h["views"] for h in history[half:]) if history[half:] else 0
        if old_avg > 0:
            delta = (new_avg - old_avg) / old_avg
            views_trend = "growing" if delta > 0.1 else "declining" if delta < -0.1 else "stable"

    return {
        "total_videos": len(vds),
        "avg_views": int(avg("views")),
        "avg_engagement": round(avg("engagement_rate"), 2),
        "avg_completion": round(avg("completion_rate"), 2),
        "avg_ctr": round(avg("ctr"), 2),
        "avg_duration": int(avg("duration_seconds")),
        "top_video": sorted_by_views[0] if sorted_by_views else None,
        "worst_video": sorted_by_views[-1] if sorted_by_views else None,
        "top10": top10,
        "bottom10": bottom10,
        "avg_views_top10": int(mean(v["views"] for v in top10)) if top10 else 0,
        "avg_views_bottom10": int(mean(v["views"] for v in bottom10)) if bottom10 else 0,
        "best_durations": best_durations,
        "best_topics": best_topics,
        "views_trend": views_trend,
        "channel_history": history,
    }


# ── Groq insight generation ───────────────────────────────────────────────────

def _build_prompt(channel_name: str, platform: str, stats: dict) -> str:
    top5 = stats.get("top10", [])[:5]
    top5_text = "\n".join(
        f"  {i+1}. \"{v['title']}\" — {v['views']:,} views | {v['engagement_rate']:.1f}% eng | {v['completion_rate']:.1f}% conclusão"
        for i, v in enumerate(top5)
    ) or "  (nenhum vídeo ainda)"

    dur_text = ", ".join(
        f"{d['range']} ({d['avg_views']:,} views médias)" for d in stats.get("best_durations", [])[:3]
    ) or "dados insuficientes"

    topics_text = ", ".join(t["topic"] for t in stats.get("best_topics", [])[:8]) or "dados insuficientes"

    return f"""Você é um especialista em crescimento de canais {platform} para criadores brasileiros de conteúdo short-form.

DADOS DO CANAL: {channel_name}
- Total de vídeos analisados: {stats.get('total_videos', 0)}
- Média de views por vídeo: {stats.get('avg_views', 0):,}
- Taxa de engajamento média: {stats.get('avg_engagement', 0):.1f}%
- Taxa de conclusão média: {stats.get('avg_completion', 0):.1f}%
- CTR médio: {stats.get('avg_ctr', 0):.1f}%
- Tendência de views: {stats.get('views_trend', 'estável')}

TOP 5 VÍDEOS MAIS VISTOS:
{top5_text}

DURAÇÕES QUE PERFORMAM MELHOR: {dur_text}
PALAVRAS-CHAVE DOS VÍDEOS COM MAIS VIEWS: {topics_text}

Com base nesses dados, gere uma análise em português brasileiro no formato JSON exato abaixo:
{{
  "summary": "Uma frase resumindo o estado atual do canal (máx 120 chars)",
  "full_analysis": "Análise completa em 3-4 parágrafos sobre o que está funcionando, o que não está, e as oportunidades principais. Seja específico e use os dados.",
  "strengths": ["ponto forte 1", "ponto forte 2", "ponto forte 3"],
  "weaknesses": ["ponto fraco 1", "ponto fraco 2"],
  "opportunities": ["oportunidade 1", "oportunidade 2", "oportunidade 3"],
  "next_video_topic": "Tópico concreto para o próximo vídeo",
  "next_video_hook": "Frase de abertura sugerida para o próximo vídeo",
  "next_video_duration": "duração ideal em segundos (número inteiro)",
  "next_video_format": "tutorial|challenge|trend|reaction|educational",
  "next_video_reasoning": "Por que esse vídeo tem potencial para este canal (2 frases)"
}}
Responda APENAS com o JSON, sem texto extra."""


async def _call_groq(prompt: str) -> dict | None:
    """Run sync Groq client in thread pool — same pattern as ai_script.py."""
    if not _GROQ_API_KEY:
        logger.warning("[ChannelAgent] GROQ_API_KEY not set")
        return None
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _call_groq_sync, prompt)


def _call_groq_sync(prompt: str) -> dict | None:
    try:
        from groq import Groq
        client = Groq(api_key=_GROQ_API_KEY, timeout=30.0)
        resp = client.chat.completions.create(
            model=_GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=1000,
        )
        text = resp.choices[0].message.content.strip()
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            return json.loads(m.group())
        return json.loads(text)
    except Exception as exc:
        logger.warning("[ChannelAgent] Groq sync failed: %s", exc)
        return None
        return None


def _fallback_insight(channel_name: str, stats: dict) -> dict:
    top = stats.get("top_video")
    trend = stats.get("views_trend", "estável")
    trend_pt = {"growing": "crescendo", "declining": "em queda", "stable": "estável"}.get(trend, "estável")
    best_dur = stats.get("best_durations", [{}])[0].get("range", "—") if stats.get("best_durations") else "—"
    top_topics = [t["topic"] for t in stats.get("best_topics", [])[:3]]

    return {
        "summary": f"{channel_name}: {stats.get('total_videos', 0)} vídeos analisados. Views {trend_pt}.",
        "full_analysis": (
            f"O canal {channel_name} tem {stats.get('total_videos', 0)} vídeos com média de "
            f"{stats.get('avg_views', 0):,} views por vídeo. "
            f"A taxa de engajamento média é {stats.get('avg_engagement', 0):.1f}% e a taxa de conclusão "
            f"é {stats.get('avg_completion', 0):.1f}%. "
            f"As views estão {trend_pt}.\n\n"
            f"O melhor vídeo é '{top['title'] if top else '—'}' com {top['views']:,} views. "
            f"Vídeos de duração {best_dur} performam melhor no canal. "
            f"Os tópicos mais fortes são: {', '.join(top_topics) or 'dados insuficientes'}.\n\n"
            f"Para crescer, foque nos formatos que já funcionam e mantenha consistência na publicação."
        ),
        "strengths": [
            f"Conteúdo com {best_dur} de duração performa acima da média",
            f"Taxa de engajamento de {stats.get('avg_engagement', 0):.1f}%",
            f"Top 10 vídeos têm {stats.get('avg_views_top10', 0):,} views em média",
        ],
        "weaknesses": [
            "Dados históricos insuficientes para análise mais precisa" if stats.get('total_videos', 0) < 10 else
            f"Videos mais fracos têm apenas {stats.get('avg_views_bottom10', 0):,} views — gap de {stats.get('performance_ratio', 1):.1f}×",
            "Consistência de publicação não pôde ser avaliada",
        ],
        "opportunities": [
            f"Explorar mais tópicos sobre '{top_topics[0]}'" if top_topics else "Mapear tópicos de tendência do nicho",
            f"Padronizar duração em {best_dur} nos próximos vídeos",
            "Aumentar frequência de publicação para acelerar aprendizado do algoritmo",
        ],
        "next_video_topic": f"Continuação ou variação do tema '{top['title'][:50] if top else 'seu melhor vídeo'}'",
        "next_video_hook": "Você sabia que a maioria dos criadores erra nesse ponto?",
        "next_video_duration": str(stats.get("avg_duration", 45)),
        "next_video_format": "tutorial",
        "next_video_reasoning": f"Baseado nos dados, este formato tem potencial para {stats.get('avg_views_top10', 0):,} views. Aproveite o momentum do canal.",
    }


# ── DB persistence ────────────────────────────────────────────────────────────

async def _save_patterns(channel_id: str, platform: str, stats: dict, db: AsyncSession):
    from app.models.agents.channel_intel_models import ChannelPatternRecord

    top10_views = stats.get("avg_views_top10", 0)
    bottom10_views = stats.get("avg_views_bottom10", 1)
    ratio = top10_views / bottom10_views if bottom10_views > 0 else 1.0

    rec = ChannelPatternRecord(
        id=str(uuid.uuid4()),
        channel_id=channel_id,
        platform=platform,
        best_topics=stats.get("best_topics", [])[:10],
        best_durations=stats.get("best_durations", []),
        best_hook_style=None,
        best_posting_hour=None,
        best_ctr_topics=[],
        avg_views_top10=top10_views,
        avg_views_bottom10=stats.get("avg_views_bottom10", 0),
        performance_ratio=round(ratio, 2),
        views_trend=stats.get("views_trend", "stable"),
        engagement_trend="stable",
    )
    db.add(rec)
    await db.commit()
    return rec


async def _generate_insight(channel_id: str, data: dict, stats: dict, db: AsyncSession):
    from app.models.agents.channel_intel_models import ChannelInsightRecord

    channel_name = data.get("channel_name", "Canal")
    platform = data.get("platform", "youtube")
    prompt = _build_prompt(channel_name, platform, stats)

    groq_data = await _call_groq(prompt)
    source = "groq" if groq_data else "fallback"
    result = groq_data or _fallback_insight(channel_name, stats)

    top_video = stats.get("top_video")
    rec = ChannelInsightRecord(
        id=str(uuid.uuid4()),
        channel_id=channel_id,
        platform=platform,
        channel_name=channel_name,
        summary=result.get("summary", ""),
        full_analysis=result.get("full_analysis", ""),
        strengths=result.get("strengths", []),
        weaknesses=result.get("weaknesses", []),
        opportunities=result.get("opportunities", []),
        videos_analyzed=stats.get("total_videos", 0),
        avg_views=stats.get("avg_views", 0),
        avg_engagement=stats.get("avg_engagement", 0),
        avg_completion=stats.get("avg_completion", 0),
        top_video_title=top_video["title"] if top_video else None,
        top_video_views=top_video["views"] if top_video else 0,
        source=source,
    )
    db.add(rec)
    await db.commit()
    return rec


async def _generate_recommendation(channel_id: str, platform: str, stats: dict, db: AsyncSession):
    from sqlalchemy import delete as _delete
    from app.models.agents.channel_intel_models import ContentRecommendationRecord as _CR
    # Remove antigas antes de gerar novas (evita duplicatas)
    await db.execute(_delete(_CR).where(_CR.channel_id == channel_id))
    await db.commit()
    from app.models.agents.channel_intel_models import ContentRecommendationRecord

    channel_name = "Canal"
    prompt = _build_prompt(channel_name, platform, stats)
    groq_data = await _call_groq(prompt)
    result = groq_data or _fallback_insight(channel_name, stats)

    best_dur = stats.get("best_durations", [{}])[0].get("range", "") if stats.get("best_durations") else ""
    duration_map = {"≤15s": 15, "16-30s": 30, "31-60s": 45, "1-3min": 90, ">3min": 180}
    duration = int(result.get("next_video_duration", duration_map.get(best_dur, 45)) or 45)

    rec = ContentRecommendationRecord(
        id=str(uuid.uuid4()),
        channel_id=channel_id,
        platform=platform,
        topic=result.get("next_video_topic", "Explore um tópico do seu nicho"),
        hook_style=result.get("next_video_hook", ""),
        suggested_duration=duration,
        posting_hour=18,  # peak hour
        format_type=result.get("next_video_format", "tutorial"),
        reasoning=result.get("next_video_reasoning", ""),
        predicted_views=stats.get("avg_views_top10", stats.get("avg_views", 0)),
        confidence=0.75 if groq_data else 0.5,
        source="groq" if groq_data else "fallback",
    )
    db.add(rec)
    await db.commit()
