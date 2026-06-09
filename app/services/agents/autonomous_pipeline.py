"""
Autonomous Content Pipeline.

Full cycle: Trend → Script → Video → Publish → Analyze → Learn
Calls internal service functions directly (no internal HTTP).
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_OUTPUTS_DIR = Path(__file__).parent.parent.parent / "app" / "static" / "outputs"
# Fix path — this file is inside app/services/agents/
_OUTPUTS_DIR = Path(__file__).parent.parent.parent / "static" / "outputs"


def _now():
    return datetime.now(timezone.utc)


# ── Step logger ───────────────────────────────────────────────────────────────

def _step(steps_log: list, step: str, status: str, message: str) -> None:
    steps_log.append({
        "step": step, "status": status, "message": message,
        "ts": _now().isoformat(),
    })
    icon = "✅" if status == "ok" else "❌" if status == "error" else "⏳"
    logger.info("[Pipeline] %s %s: %s", icon, step, message)


# ── Main entry point ──────────────────────────────────────────────────────────

async def run_pipeline(
    run_id: str,
    channel_id: str,
    user_id: str,
    config: dict,
    db: AsyncSession,
) -> dict:
    """
    Execute one full pipeline cycle.
    Updates PipelineRun in DB at each step.
    Returns final run dict.
    """
    from app.models.agents.pipeline_models import PipelineRun, PipelineConfig

    steps_log: list = []
    run = await _get_run(run_id, db)
    if not run:
        return {"error": "Run not found"}

    async def _save(step: str, status: str = "running", **kwargs):
        run.current_step = step
        run.status = status if status in ("completed", "failed", "waiting_approval") else "running"
        run.steps_log = list(steps_log)
        for k, v in kwargs.items():
            setattr(run, k, v)
        await db.commit()

    try:
        # ── Step 1: Load config & pick alert ─────────────────────────────────
        topic         = run.trigger_topic or "Conteúdo viral"
        style         = config.get("style", "viral")
        duration      = int(config.get("duration", 30))
        language      = config.get("language", "pt-BR")
        voice         = config.get("voice", "masculina")
        voice_mode    = config.get("voice_mode", "api")
        caption_style = config.get("caption_style", "capcut")
        background    = config.get("background", "gradient")
        privacy       = config.get("privacy_status", "unlisted")
        # Auto-publish no YouTube é exclusivo de planos com a feature (Criadores).
        # Sem a capacidade do dono, o vídeo é criado mas fica aguardando aprovação.
        from app.services.usage_limiter import user_can_auto_publish
        _can_pub      = await user_can_auto_publish(user_id, db)
        auto_pub      = bool(config.get("auto_publish", False)) and _can_pub

        _step(steps_log, "setup", "ok",
              f"Config: estilo={style} dur={duration}s voz={voice} fundo={background} legenda={caption_style}")
        await _save("setup")

        # ── Step 2: Generate script ──────────────────────────────────────────
        _step(steps_log, "script", "running", f"Gerando roteiro para: {topic[:60]}")
        await _save("script")

        script = await asyncio.get_event_loop().run_in_executor(
            None, _generate_script, topic, duration, style, language
        )
        run.script = script
        _step(steps_log, "script", "ok", f"Roteiro gerado ({len(script.split())} palavras)")
        await _save("script")

        # ── Step 3: Generate audio ────────────────────────────────────────────
        _step(steps_log, "audio", "running", "Gerando narração com voz IA")
        await _save("audio")

        video_id = uuid.uuid4().hex[:10]
        ts       = int(_now().timestamp())
        audio_filename = f"audio_{video_id}_{ts}.mp3"
        audio_path = _OUTPUTS_DIR / audio_filename

        audio_ok = await asyncio.get_event_loop().run_in_executor(
            None, _generate_audio, script, audio_path, voice_mode, language, voice
        )
        if not audio_ok:
            _step(steps_log, "audio", "error", "Falha na geração de áudio")
            await _save("audio", status="failed", error_message="Audio generation failed")
            return {"status": "failed", "step": "audio"}
        _step(steps_log, "audio", "ok", "Narração gerada")
        await _save("audio")

        # ── Step 4a: Fetch Pexels background (if requested) ───────────────────
        bg_video_path = None
        if background == "real":
            _step(steps_log, "background", "running", "Buscando vídeo de fundo Pexels")
            await _save("background")
            try:
                bg_video_path = await _fetch_pexels_bg(topic, video_id, ts, duration)
                if bg_video_path:
                    _step(steps_log, "background", "ok", "Fundo Pexels obtido")
                else:
                    _step(steps_log, "background", "error", "Pexels indisponível — usando gradiente")
            except Exception as exc:
                _step(steps_log, "background", "error", f"Pexels falhou: {exc} — usando gradiente")
            await _save("background")

        # ── Step 4b: Create video ─────────────────────────────────────────────
        _step(steps_log, "video", "running", "Renderizando vídeo com PIL + FFmpeg (~30-60s)")
        await _save("video")

        video_filename = f"video_{video_id}_{ts}.mp4"
        video_path = _OUTPUTS_DIR / video_filename

        video_ok = await asyncio.get_event_loop().run_in_executor(
            None, _create_video,
            script, video_path, audio_path, duration, caption_style, bg_video_path
        )
        if not video_ok:
            _step(steps_log, "video", "error", "Falha na renderização")
            await _save("video", status="failed", error_message="Video creation failed")
            return {"status": "failed", "step": "video"}

        run.video_filename = video_filename
        _step(steps_log, "video", "ok", f"Vídeo criado: {video_filename}")
        await _save("video")

        # ── Step 5: Save meta JSON ────────────────────────────────────────────
        _save_meta(video_id, ts, user_id, topic, style, duration)
        _step(steps_log, "meta", "ok", "Metadados salvos")

        # ── Step 6: Publish or wait ───────────────────────────────────────────
        if auto_pub:
            _step(steps_log, "publish", "running", "Publicando no YouTube")
            await _save("publish")

            yt_result = await _publish_youtube(
                channel_id, video_filename, topic, script, privacy, db
            )
            if yt_result.get("video_id"):
                run.youtube_video_id = yt_result["video_id"]
                run.youtube_url = f"https://youtu.be/{yt_result['video_id']}"
                _step(steps_log, "publish", "ok", f"Publicado: {run.youtube_url}")
                await _save("publish")
            else:
                _step(steps_log, "publish", "error", yt_result.get("error", "Publish failed"))
                # Don't fail the run — video was created
        else:
            _step(steps_log, "publish", "ok", "Vídeo criado — aguardando aprovação manual para publicar")
            run.status = "waiting_approval"
            await _save("waiting_approval", status="waiting_approval")
            run.finished_at = _now()
            await db.commit()
            return {"status": "waiting_approval", "video_filename": video_filename}

        # ── Step 7: Trigger channel analysis ─────────────────────────────────
        _step(steps_log, "learn", "running", "Atualizando Channel Intelligence")
        try:
            from app.services.agents.channel_learning_agent import run_analysis as _learn
            from app.database import AsyncSessionLocal
            async with AsyncSessionLocal() as learn_db:
                await _learn(channel_id, learn_db)
            _step(steps_log, "learn", "ok", "Channel Intelligence atualizado")
        except Exception as exc:
            _step(steps_log, "learn", "error", f"Learn falhou (não crítico): {exc}")

        run.finished_at = _now()
        run.status = "completed"
        run.steps_log = list(steps_log)
        await db.commit()

        logger.info("[Pipeline] Ciclo completo | channel=%s video=%s", channel_id, video_filename)
        return {
            "status": "completed",
            "video_filename": video_filename,
            "youtube_url": run.youtube_url,
        }

    except Exception as exc:
        logger.exception("[Pipeline] Falha inesperada: %s", exc)
        _step(steps_log, "error", "error", str(exc))
        run.status = "failed"
        run.error_message = str(exc)
        run.steps_log = list(steps_log)
        run.finished_at = _now()
        await db.commit()
        return {"status": "failed", "error": str(exc)}


# ── Internal step functions ───────────────────────────────────────────────────

def _generate_script(topic: str, duration: int, style: str, language: str) -> str:
    from app.services.ai_script import generate_script
    return generate_script(topic=topic, duration=duration, style=style, language=language)


def _generate_audio(script: str, output_path: Path, voice_mode: str, language: str, voice: str):
    try:
        from app.services.audio_pipeline import generate_audio_for_video
        result = generate_audio_for_video(
            script=script, output_mp3=output_path,
            voice_mode=voice_mode, language=language, voice=voice,
        )
        return result is not None and output_path.exists()
    except Exception as exc:
        logger.error("[Pipeline] Audio error: %s", exc)
        return False


def _create_video(
    script: str, video_path: Path, audio_path: Path,
    duration: int, caption_style: str, bg_video_path: Path | None = None,
) -> bool:
    try:
        from app.services.video_editor import create_video
        create_video(
            script=script, output_path=video_path,
            duration=duration, audio_path=audio_path,
            add_music=True, caption_style=caption_style,
            bg_video_path=bg_video_path,
        )
        return video_path.exists()
    except Exception as exc:
        logger.error("[Pipeline] Video error: %s", exc)
        return False


async def _fetch_pexels_bg(topic: str, video_id: str, ts: int, duration: int = 30) -> Path | None:
    """Fetch and prepare a Pexels background video for the topic."""
    import os
    pexels_key = os.getenv("PEXELS_API_KEY", "")
    if not pexels_key:
        logger.debug("[Pipeline] PEXELS_API_KEY not set — using gradient")
        return None
    try:
        from app.services.background import prepare_video_background
        from app.services.video_editor import _find_ffmpeg
        ready_bg = _OUTPUTS_DIR / f"bg_{video_id}_{ts}.mp4"
        bg_tmp   = _OUTPUTS_DIR / f"bg_tmp_{video_id}_{ts}"
        bg_tmp.mkdir(exist_ok=True)
        ffmpeg_bin = _find_ffmpeg()

        def _call():
            return prepare_video_background(
                topic=topic, duration=duration, output_path=ready_bg,
                api_key=pexels_key, ffmpeg=ffmpeg_bin, tmp_dir=bg_tmp,
            )

        result = await asyncio.get_event_loop().run_in_executor(None, _call)
        if result and Path(result).exists():
            return Path(result)
    except Exception as exc:
        logger.warning("[Pipeline] Pexels bg failed: %s", exc)
    return None


def _save_meta(video_id: str, ts: int, user_id: str, topic: str, style: str, duration: int):
    import json
    meta_path = _OUTPUTS_DIR / f"meta_{video_id}_{ts}.json"
    try:
        meta_path.write_text(json.dumps({
            "user_id": user_id, "topic": topic,
            "style": style, "duration": duration,
            "source": "autonomous_pipeline",
        }), encoding="utf-8")
    except Exception as exc:
        logger.warning("[Pipeline] Meta save failed: %s", exc)


async def _publish_youtube(
    channel_id: str, filename: str, title: str,
    description: str, privacy: str, db: AsyncSession,
) -> dict:
    try:
        from app.services.social.channel_service import ensure_valid_token, get_channel
        from app.integrations.youtube.client import YouTubeClient

        channel = await get_channel(channel_id, db)
        if not channel:
            return {"error": "Channel not found"}

        token = await ensure_valid_token(channel, db)
        yt = YouTubeClient(token)

        video_path = str(_OUTPUTS_DIR / filename)
        desc = f"{description}\n\n🤖 Gerado automaticamente com Video AI Generator"
        result = await yt.upload_video(
            file_path=video_path, title=title[:100],
            description=desc[:5000], privacy_status=privacy,
        )
        return result
    except Exception as exc:
        logger.error("[Pipeline] YouTube publish failed: %s", exc)
        return {"error": str(exc)}


async def _get_run(run_id: str, db: AsyncSession):
    from sqlalchemy import select
    from app.models.agents.pipeline_models import PipelineRun
    r = await db.execute(select(PipelineRun).where(PipelineRun.id == run_id))
    return r.scalar_one_or_none()
