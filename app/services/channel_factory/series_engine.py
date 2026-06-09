"""
Motor de Série — Channel Factory

Produz um LOTE de vídeos para uma ChannelSeries:
  1. planeja N temas distintos (topic_planner), evitando os já produzidos
  2. gera cada vídeo (Short ou longform) usando os geradores NOVOS
  3. opcionalmente publica no YouTube (se a série tem canal + auto_publish)
  4. atualiza histórico/contadores da série

Roda de forma síncrona (cada vídeo é CPU-pesado). Pensado para ser chamado pelo
scheduler em background ou sob demanda via endpoint.
"""
from __future__ import annotations

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def run_series_batch(series, n: int | None = None, allow_publish: bool = False) -> dict:
    """
    Produz um lote de vídeos para a série. `series` é uma instância ChannelSeries
    (detached é ok — usamos só os campos). Retorna resumo do lote.

    `allow_publish`: se o DONO da série tem plano com auto_publish (resolvido pelo
    caller). Se False, os vídeos são gerados mas NÃO publicados no YouTube.

    NÃO persiste a série; o caller (endpoint/scheduler) é responsável por salvar
    os campos atualizados que devolvemos em 'series_updates'.
    """
    from app.services.channel_factory.topic_planner import plan_series_topics

    n = n or series.videos_per_run or 3
    niche = series.niche
    produced_topics = list(series.produced_topics or [])

    # ── 1. Planeja temas distintos ────────────────────────────────────────────
    plan = plan_series_topics(
        niche, n=n, avoid_topics=produced_topics,
        buyer_intent=bool(getattr(series, "buyer_intent", False)),
    )
    logger.info(f"[SeriesEngine] Série '{series.name}': {len(plan)} temas planejados")

    results = []
    for i, item in enumerate(plan, 1):
        topic = item["topic"]
        try:
            out = _produce_one(series, topic, allow_publish)
            results.append({"topic": topic, "ok": out["ok"], **out})
            if out["ok"]:
                produced_topics.append(topic)
            logger.info(f"[SeriesEngine] {i}/{len(plan)} '{topic[:50]}' → {'OK' if out['ok'] else 'FALHOU'}")
        except Exception as exc:
            logger.warning(f"[SeriesEngine] Falha no tema '{topic[:50]}': {exc}")
            results.append({"topic": topic, "ok": False, "error": str(exc)})

    ok_count = sum(1 for r in results if r.get("ok"))

    series_updates = {
        "produced_topics": produced_topics[-100:],   # mantém só os 100 últimos
        "total_produced": (series.total_produced or 0) + ok_count,
        "last_run_at": datetime.utcnow(),
        "status": "done" if ok_count else "error",
        "last_error": None if ok_count else "Nenhum vídeo produzido no lote",
    }

    return {
        "series_id": series.id,
        "planned": len(plan),
        "produced": ok_count,
        "failed": len(results) - ok_count,
        "items": results,
        "series_updates": series_updates,
    }


def _produce_one(series, topic: str, allow_publish: bool = False) -> dict:
    """Gera um único vídeo (Short ou longform) e devolve metadados."""
    # Propaga a capacidade de auto-publish do dono pro gate do generate_video.
    # Sem isso, o user fabricado não tem 'plan' e o gate bloquearia ATÉ os Criadores.
    user = {
        "id": series.user_id, "email": "", "role": "user", "_factory": True,
        "plan": {"auto_publish": bool(allow_publish), "name": "factory"},
    }
    _pub_channel = series.youtube_channel_id or "" if (series.auto_publish and allow_publish) else ""

    _aff_link = getattr(series, "affiliate_link", "") or ""
    _aff_pitch = getattr(series, "affiliate_pitch", "") or ""

    if series.fmt == "longform":
        from app.models.video_request import LongFormRequest
        from app.routes.video import generate_longform
        req = LongFormRequest(
            topic=topic, minutes=series.minutes or 6,
            language=series.language, voice=series.voice, voice_mode=series.voice_mode,
            youtube_channel_id=_pub_channel,
            youtube_privacy=series.youtube_privacy or "unlisted",
            affiliate_link=_aff_link, affiliate_pitch=_aff_pitch,
        )
        resp = generate_longform(req, current_user=user)
        return {
            "ok": bool(resp.success), "format": "longform",
            "filename": resp.filename, "title": resp.title,
            "monetization": resp.monetization,
        }
    else:
        from app.models.video_request import VideoRequest
        from app.routes.video import generate_video
        # CTA do outro: se tem link de afiliado/ebook, usa chamada específica
        _cta_text = "Acessa o link na descrição!" if _aff_link else "Curtiu? Segue o canal!"
        _cta_sub  = "Guia completo + 50 prompts 👇" if _aff_link else "Ativa o sino pra não perder!"

        req = VideoRequest(
            topic=topic, duration=series.duration or 30, style=series.style,
            language=series.language, voice=series.voice, voice_mode=series.voice_mode,
            background="real", add_intro=True, add_outro=True, music=True,
            cta_text=_cta_text, cta_sub=_cta_sub,
            youtube_channel_id=_pub_channel,
            youtube_privacy=series.youtube_privacy or "unlisted",
            affiliate_link=_aff_link, affiliate_pitch=_aff_pitch,
        )
        resp = generate_video(req, current_user=user)
        return {
            "ok": bool(resp.success), "format": "short",
            "filename": resp.filename, "youtube_url": resp.youtube_url,
        }
