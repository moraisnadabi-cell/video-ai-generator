"""
Rotas da API de vídeo:
  POST /video/script           — Gera apenas o roteiro via IA (sem renderizar)
  POST /video/generate         — Renderiza vídeo MP4 (aceita script pré-editado)
  POST /video/upload-logo      — Faz upload de logo para watermark
  GET  /video/download/{filename} — Baixa o vídeo gerado
  GET  /video/list             — Lista vídeos gerados
"""
import json
import logging
import os
import queue
import shutil
import threading
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from app.auth.dependencies import get_current_user, get_optional_user
from app.models.video_request import VideoRequest, VideoResponse
from app.services.ai_script import generate_script, analyze_script, generate_scripts_batch, generate_captions, improve_script
from app.services.background import prepare_video_background
from app.services.intro_outro import generate_intro, generate_outro, concat_with_intro_outro
from app.services.subtitle import save_srt
from app.services.tts import generate_audio, get_audio_duration
from app.services.video_editor import create_video, apply_logo_overlay, extract_thumbnail, export_multi_platform, create_preview

logger = logging.getLogger(__name__)
router = APIRouter()

OUTPUT_DIR   = Path(__file__).parent.parent / "static" / "outputs"
LOGOS_DIR    = Path(__file__).parent.parent / "static" / "logos"
TEMPLATES_DIR = Path(__file__).parent.parent / "templates"
_templates   = Jinja2Templates(directory=str(TEMPLATES_DIR))

ALLOWED_LOGO_TYPES  = {"image/png", "image/jpeg", "image/webp", "image/gif"}
LOGO_MAX_BYTES      = 5 * 1024 * 1024   # 5 MB
ALLOWED_MUSIC_TYPES = {"audio/mpeg", "audio/mp3", "audio/wav", "audio/ogg", "audio/x-wav"}
MUSIC_MAX_BYTES     = 20 * 1024 * 1024  # 20 MB
MUSIC_DIR           = Path(__file__).parent.parent / "static" / "music"

# ── SSE progress queues (job_id → Queue) ─────────────────────────────────────
_progress: dict[str, queue.Queue] = {}

# ── Batch queues (batch_id → Queue) ──────────────────────────────────────────
_batch_queues: dict[str, queue.Queue] = {}

# ── Semaphore: limita gerações de vídeo concorrentes ─────────────────────────
# Cada geração usa ~1 CPU core + 300–600 MB RAM com FFmpeg.
# 3 slots = seguro até ~2 GB RAM livre; ajuste via env MAX_CONCURRENT_VIDEOS.
_MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT_VIDEOS", "3"))
_video_semaphore = threading.Semaphore(_MAX_CONCURRENT)

# ── Espaço mínimo em disco antes de aceitar geração ──────────────────────────
_MIN_FREE_MB = int(os.getenv("MIN_FREE_DISK_MB", "400"))

# ── Rastreia jobs ativos para evitar duplicatas ───────────────────────────────
_active_jobs: set[str] = set()
_active_jobs_lock = threading.Lock()


def _process_batch(batch_id: str, topics: list, settings: dict) -> None:
    """Gera vídeos em sequência para cada tema e emite eventos SSE via queue."""
    q = _batch_queues.get(batch_id)
    if not q:
        return

    total = len(topics)
    q.put({"type": "queue_start", "total": total})
    results = []

    for i, topic in enumerate(topics):
        q.put({"type": "video_start", "index": i, "topic": topic, "total": total})
        try:
            video_id  = uuid.uuid4().hex[:10]
            timestamp = int(time.time())
            filename  = f"video_{video_id}_{timestamp}.mp4"
            out_path  = OUTPUT_DIR / filename

            # 1. Roteiro
            script = generate_script(
                topic=topic,
                duration=settings.get("duration", 30),
                style=settings.get("style", "viral"),
                language=settings.get("language", "pt-BR"),
            )

            # 2. Áudio TTS
            actual_dur = settings.get("duration", 30)
            audio_path = OUTPUT_DIR / f"audio_{video_id}_{timestamp}.mp3"
            final_audio = None
            try:
                generate_audio(script, audio_path,
                               language=settings.get("language", "pt-BR"),
                               voice=settings.get("voice", "feminina"),
                               speed=settings.get("speed", "normal"))
                final_audio = audio_path
                actual_dur  = get_audio_duration(final_audio)
            except Exception as e:
                logger.warning(f"[batch {i}] TTS falhou: {e}")

            # 3. Vídeo
            create_video(
                script=script,
                output_path=out_path,
                duration=int(actual_dur),
                audio_path=final_audio,
                add_music=settings.get("music", True),
                caption_style=settings.get("caption_style", "capcut"),
                music_volume=settings.get("music_volume", 0.18),
            )

            # 4. SRT
            save_srt(script=script, output_path=out_path, duration=int(actual_dur))

            # 5. Thumbnail + meta
            try:
                from app.services.video_editor import _find_ffmpeg
                extract_thumbnail(out_path, _find_ffmpeg())
            except Exception:
                pass
            try:
                meta = {"topic": topic, "style": settings.get("style","viral"),
                        "duration": settings.get("duration",30), "filename": filename,
                        "created_at": timestamp}
                (OUTPUT_DIR / f"meta_{video_id}_{timestamp}.json").write_text(
                    json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass

            if final_audio and Path(final_audio).exists():
                Path(final_audio).unlink(missing_ok=True)

            dl  = f"/video/download/{filename}"
            watch = f"/watch/{filename}"
            results.append({"topic": topic, "filename": filename, "download_url": dl})
            q.put({"type": "video_done", "index": i, "topic": topic,
                   "filename": filename, "download_url": dl, "watch_url": watch})

        except Exception as e:
            logger.exception(f"[batch {i}] Erro: {e}")
            results.append({"topic": topic, "error": str(e)})
            q.put({"type": "video_error", "index": i, "topic": topic, "msg": str(e)})

    q.put({"type": "queue_done", "total": total, "results": results})
    _batch_queues.pop(batch_id, None)


def _emit(job_id: str, step: str, msg: str, pct: int, **extra) -> None:
    """Envia um evento de progresso para o SSE stream do job."""
    if not job_id:
        return
    q = _progress.get(job_id)
    if q:
        q.put({"step": step, "msg": msg, "pct": pct, **extra})


# ── POST /video/script ────────────────────────────────────────────────────────

@router.post("/script", summary="Gerar apenas o roteiro via IA")
def generate_script_only(request: VideoRequest) -> dict:
    """
    Gera o roteiro com IA mas NÃO renderiza o vídeo.
    Ideal para o fluxo de edição: o usuário revisa/edita e depois chama /generate.
    """
    script = generate_script(
        topic=request.topic,
        duration=request.duration,
        style=request.style,
        language=request.language,
    )
    word_count = len(script.split())
    estimated_duration = round(word_count / 2.5)
    return {
        "script": script,
        "word_count": word_count,
        "estimated_duration_s": estimated_duration,
        "topic": request.topic,
    }


# ── POST /video/batch-start ───────────────────────────────────────────────────

@router.post("/batch-start", summary="Iniciar geração em fila de múltiplos vídeos")
def batch_start(body: dict) -> dict:
    """Inicia a geração em fila e retorna um batch_id para acompanhar via SSE."""
    raw_topics = body.get("topics", [])
    if isinstance(raw_topics, str):
        raw_topics = [t for t in raw_topics.splitlines() if t.strip()]
    topics = [t.strip() for t in raw_topics if str(t).strip()]

    if not topics:
        raise HTTPException(status_code=400, detail="Nenhum tema fornecido.")
    if len(topics) > 20:
        raise HTTPException(status_code=400, detail="Máximo de 20 temas por fila.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    batch_id = uuid.uuid4().hex[:12]
    q: queue.Queue = queue.Queue()
    _batch_queues[batch_id] = q

    settings = {k: v for k, v in body.items() if k != "topics"}
    thread = threading.Thread(
        target=_process_batch, args=(batch_id, topics, settings), daemon=True
    )
    thread.start()
    logger.info(f"[batch {batch_id}] Iniciado com {len(topics)} temas")
    return {"batch_id": batch_id, "total": len(topics)}


# ── GET /video/batch-stream/{batch_id} — SSE ─────────────────────────────────

@router.get("/batch-stream/{batch_id}", include_in_schema=False)
async def batch_stream(batch_id: str):
    """SSE stream de progresso do batch."""
    import asyncio

    q = _batch_queues.get(batch_id)
    if not q:
        q = queue.Queue()
        _batch_queues[batch_id] = q

    async def generator():
        loop = asyncio.get_event_loop()
        try:
            while True:
                try:
                    event = await loop.run_in_executor(None, lambda: q.get(timeout=300))
                    yield f"data: {json.dumps(event)}\n\n"
                    if event.get("type") == "queue_done":
                        break
                except queue.Empty:
                    yield "data: {\"type\":\"ping\"}\n\n"
        finally:
            _batch_queues.pop(batch_id, None)

    return StreamingResponse(generator(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})


# ── GET /video/progress/{job_id} — SSE stream ────────────────────────────────

@router.get("/progress/{job_id}", include_in_schema=False)
async def progress_stream(job_id: str):
    """
    Server-Sent Events: transmite eventos de progresso do job em tempo real.
    O cliente abre esta rota antes de chamar POST /video/generate com o mesmo job_id.
    """
    import asyncio

    q: queue.Queue = queue.Queue()
    _progress[job_id] = q

    async def generator():
        loop = asyncio.get_event_loop()
        try:
            while True:
                try:
                    event = await loop.run_in_executor(
                        None, lambda: q.get(timeout=120)
                    )
                    yield f"data: {json.dumps(event)}\n\n"
                    if event.get("step") in ("done", "error"):
                        break
                except queue.Empty:
                    yield "data: {\"step\":\"ping\"}\n\n"   # keepalive
        finally:
            _progress.pop(job_id, None)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# ── POST /video/improve-script ───────────────────────────────────────────────

@router.post("/improve-script", summary="Melhorar hook ou CTA do roteiro com IA")
def improve_script_route(body: dict) -> dict:
    """
    Recebe { script, improve_type, language?, score? } e retorna o roteiro
    com hook ou CTA reescritos pela IA.
    """
    script       = str(body.get("script", "")).strip()
    improve_type = str(body.get("improve_type", "hook"))
    language     = str(body.get("language", "pt-BR"))
    score        = float(body.get("score", 5.0))

    if not script:
        raise HTTPException(status_code=400, detail="Roteiro vazio.")
    if improve_type not in ("hook", "cta"):
        raise HTTPException(status_code=400, detail="improve_type deve ser 'hook' ou 'cta'.")

    try:
        improved = improve_script(script=script, improve_type=improve_type,
                                  language=language, score=score)
        return {"improved_script": improved, "improve_type": improve_type}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"Erro ao melhorar roteiro: {e}")
        raise HTTPException(status_code=500, detail="Falha ao melhorar roteiro.")


# ── POST /video/caption — Hashtags + Caption para redes sociais ──────────────

@router.post("/caption", summary="Gerar captions e hashtags para redes sociais")
def caption_route(body: dict) -> dict:
    """
    Recebe { script, topic, language?, style? } e retorna captions +
    hashtags otimizadas para TikTok, Instagram e YouTube.
    """
    script   = str(body.get("script", "")).strip()
    topic    = str(body.get("topic", "")).strip()
    language = str(body.get("language", "pt-BR"))
    style    = str(body.get("style", "viral"))

    if not script or not topic:
        raise HTTPException(status_code=400, detail="script e topic são obrigatórios.")

    try:
        return generate_captions(script=script, topic=topic, language=language, style=style)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"Erro ao gerar captions: {e}")
        raise HTTPException(status_code=500, detail="Falha ao gerar captions.")


# ── POST /video/upload-music ──────────────────────────────────────────────────

@router.post("/upload-music", summary="Enviar música de fundo personalizada")
async def upload_music(file: UploadFile = File(...)):
    """
    Recebe um arquivo de áudio (MP3/WAV/OGG) para usar como trilha no vídeo.
    Retorna o music_id que deve ser passado em POST /video/generate.
    """
    ct = file.content_type or ""
    if not any(t in ct for t in ("mpeg", "mp3", "wav", "ogg", "audio")):
        raise HTTPException(
            status_code=400,
            detail=f"Tipo inválido: {ct}. Use MP3, WAV ou OGG.",
        )

    data = await file.read()
    if len(data) > MUSIC_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Arquivo muito grande. Máximo: 20 MB.")

    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    ext       = Path(file.filename or "music.mp3").suffix.lower() or ".mp3"
    music_id  = uuid.uuid4().hex[:12]
    music_path = MUSIC_DIR / f"{music_id}{ext}"
    music_path.write_bytes(data)

    logger.info(f"Música salva: {music_path.name} ({len(data) // 1024} KB)")
    return {
        "music_id":    music_id,
        "filename":    music_path.name,
        "size_kb":     round(len(data) / 1024, 1),
        "preview_url": f"/static/music/{music_path.name}",
    }


# ── POST /video/scripts — 3 variações em paralelo ────────────────────────────

@router.post("/scripts", summary="Gerar 3 variações de roteiro com score viral")
def generate_variants(request: VideoRequest) -> dict:
    """
    Gera 3 roteiros diferentes em paralelo para o mesmo tema,
    analisa o potencial viral de cada um e retorna ordenados pelo score.
    """
    try:
        variants = generate_scripts_batch(
            topic=request.topic,
            duration=request.duration,
            style=request.style,
            language=request.language,
            count=3,
        )
        return {"variants": variants}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"Erro ao gerar variações: {e}")
        raise HTTPException(status_code=500, detail="Falha ao gerar variações de roteiro.")


# ── GET /video/tts-info ──────────────────────────────────────────────────────

@router.get("/tts-info", summary="Status do engine TTS ativo")
def get_tts_info() -> dict:
    """Retorna se ElevenLabs está configurado e quais vozes cada narrador usa."""
    el_active = bool(os.getenv("ELEVENLABS_API_KEY"))
    narrator_voices: dict[str, str] = {}
    if el_active:
        from app.services.tts import _EL_NARRATOR_VOICES, _EL_VOICE_DISPLAY_NAMES
        narrator_voices = {
            k: _EL_VOICE_DISPLAY_NAMES.get(v, v)
            for k, v in _EL_NARRATOR_VOICES.items()
        }
    return {
        "elevenlabs_active": el_active,
        "narrator_voices": narrator_voices,
        "engine": "elevenlabs" if el_active else "edge-tts",
    }


# ── POST /video/analyze-script ───────────────────────────────────────────────

@router.post("/analyze-script", summary="Analisar potencial viral do roteiro")
def analyze_script_route(body: dict) -> dict:
    """
    Recebe { script, duration } e retorna scores de viralidade via IA.
    """
    script   = str(body.get("script", "")).strip()
    duration = int(body.get("duration", 30))

    if not script:
        raise HTTPException(status_code=400, detail="Roteiro vazio.")
    if len(script.split()) < 5:
        raise HTTPException(status_code=400, detail="Roteiro muito curto para análise.")

    try:
        result = analyze_script(script, duration)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception(f"Erro na análise do roteiro: {type(e).__name__}: {e}")
        # Retorna scores neutros para não bloquear o fluxo do usuário
        return {
            "viral_score": 5.0,
            "hook_score": 5.0,
            "pacing_score": 5.0,
            "cta_score": 5.0,
            "summary": "Análise temporariamente indisponível. O roteiro pode ser usado normalmente.",
            "suggestions": [
                "Comece com uma pergunta ou fato surpreendente nos primeiros 3 segundos.",
                "Use frases curtas e pausas para criar ritmo dinâmico.",
                "Inclua uma CTA clara no final: curtir, salvar ou seguir.",
            ],
        }


# ── POST /video/generate ──────────────────────────────────────────────────────

@router.post(
    "/generate",
    response_model=VideoResponse,
    summary="Gerar vídeo automático",
    description=(
        "Recebe um tema, gera o roteiro com IA (Replicate/Llama 3), "
        "cria um vídeo vertical 1080x1920 com texto animado e exporta MP4."
    ),
)
def generate_video(request: VideoRequest, current_user: dict = Depends(get_current_user)) -> VideoResponse:
    """
    Pipeline completo de geração de vídeo:
      1. Gera roteiro via Replicate API
      2. Cria vídeo MP4 1080x1920 com PIL + FFmpeg
      3. Salva legenda SRT
      4. Retorna URL de download
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── Guarda de espaço em disco ─────────────────────────────────────────────
    free_mb = shutil.disk_usage(OUTPUT_DIR).free // (1024 * 1024)
    if free_mb < _MIN_FREE_MB:
        logger.error(f"Disco cheio: apenas {free_mb} MB livres (mínimo {_MIN_FREE_MB} MB)")
        raise HTTPException(
            status_code=503,
            detail=f"Servidor sem espaço em disco ({free_mb} MB livres). Tente mais tarde.",
        )

    # ── Limita concorrência ───────────────────────────────────────────────────
    if not _video_semaphore.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail=f"Servidor ocupado ({_MAX_CONCURRENT} vídeos sendo gerados). Tente novamente em alguns minutos.",
        )

    video_id = uuid.uuid4().hex[:10]
    timestamp = int(time.time())
    filename = f"video_{video_id}_{timestamp}.mp4"
    output_path = OUTPUT_DIR / filename

    jid = request.job_id   # alias curto para SSE

    # Rejeita se o mesmo job_id já está sendo processado (duplo clique / retry do cliente)
    if jid:
        with _active_jobs_lock:
            if jid in _active_jobs:
                _video_semaphore.release()
                raise HTTPException(
                    status_code=409,
                    detail="Este job já está sendo processado. Aguarde a conclusão.",
                )
            _active_jobs.add(jid)

    logger.info(f"[{video_id}] Iniciando geração | tema='{request.topic}' | dur={request.duration}s | job={jid or 'sem SSE'}")

    audio_path = OUTPUT_DIR / f"audio_{video_id}_{timestamp}.mp3"
    bg_video_path_ref: list[Path] = []   # mutável para o finally poder limpar

    try:
        # ── 1. Roteiro ────────────────────────────────────────────────────
        if request.script and request.script.strip():
            script = request.script.strip()
            _emit(jid, "script", "Roteiro recebido ✓", 8)
            logger.info(f"[{video_id}] Usando roteiro pré-editado ({len(script.split())} palavras)")
        else:
            _emit(jid, "script", "Gerando roteiro com IA...", 5)
            # Usa o script_hint da persona para enriquecer o estilo
            from app.services.tts import NARRATOR_PROFILES
            profile    = NARRATOR_PROFILES.get(request.narrator, {})
            hint       = profile.get("script_hint", "")
            eff_style  = hint if hint else request.style
            script = generate_script(
                topic=request.topic,
                duration=request.duration,
                style=eff_style,
                language=request.language,
            )
            _emit(jid, "script", "Roteiro gerado ✓", 12)

        # ── 2. Narração TTS (com Narration Engine emocional) ─────────────
        _emit(jid, "tts", "Gerando narração emocional...", 18)
        actual_duration = request.duration
        final_audio_path = None
        try:
            narrator_key = request.narrator or "apresentador"
            # Usa o Narration Engine se o narrador tiver SSML ativo
            from app.services.narration.narrator_profiles import get_profile as _gp
            from app.services.narration.narration_engine import generate_narration
            _prof = _gp(narrator_key)
            if _prof.get("use_ssml", False):
                try:
                    from app.services.video_editor import _find_ffmpeg as _ff
                    generate_narration(
                        text=script,
                        output_path=audio_path,
                        narrator_key=narrator_key,
                        language=request.language,
                        ffmpeg=_ff(),
                        enhance=True,
                    )
                except Exception as _ssml_err:
                    logger.warning(f"[{video_id}] SSML falhou ({_ssml_err}), usando generate_audio...")
                    generate_audio(script, audio_path, language=request.language,
                                   voice=request.voice, speed=request.speed,
                                   narrator=request.narrator)
            else:
                generate_audio(script, audio_path, language=request.language,
                               voice=request.voice, speed=request.speed,
                               narrator=request.narrator)
            final_audio_path = audio_path
            _emit(jid, "tts", "Narração gerada ✓", 30)
            logger.info(f"[{video_id}] Áudio: {audio_path.stat().st_size // 1024} KB")
        except Exception as e:
            _emit(jid, "tts", "Narração indisponível, prosseguindo sem áudio", 30)
            logger.warning(f"[{video_id}] TTS falhou: {e}")

        if final_audio_path and final_audio_path.exists():
            try:
                actual_duration = get_audio_duration(final_audio_path)
            except Exception:
                pass

        # ── 3. Fundo de vídeo ─────────────────────────────────────────────
        bg_video_path = None
        if request.background == "real":
            pexels_key = os.getenv("PEXELS_API_KEY", "")
            if pexels_key:
                _emit(jid, "background", "Buscando clipes reais (Pexels)...", 38)
                ready_bg = OUTPUT_DIR / f"bg_{video_id}.mp4"
                bg_tmp   = OUTPUT_DIR / f"bg_tmp_{video_id}"
                bg_tmp.mkdir(exist_ok=True)
                try:
                    from app.services.video_editor import _find_ffmpeg
                    ffmpeg_bin = _find_ffmpeg()
                    bg_video_path = prepare_video_background(
                        topic=request.topic,
                        duration=actual_duration,
                        output_path=ready_bg,
                        api_key=pexels_key,
                        ffmpeg=ffmpeg_bin,
                        tmp_dir=bg_tmp,
                    )
                    if bg_video_path:
                        bg_video_path_ref.append(Path(bg_video_path))
                    _emit(jid, "background", "Fundo real pronto ✓", 48)
                except Exception as e:
                    _emit(jid, "background", "Fundo real indisponível, usando gradiente", 48)
                    logger.warning(f"[{video_id}] Fundo real falhou: {e}")
                finally:
                    shutil.rmtree(bg_tmp, ignore_errors=True)
            else:
                _emit(jid, "background", "Usando gradiente animado (PEXELS_API_KEY ausente)", 48)
        else:
            _emit(jid, "background", "Usando gradiente animado", 38)

        # ── 4. Renderização do vídeo ──────────────────────────────────────
        _emit(jid, "render", "Renderizando frames do vídeo...", 52)
        # Resolve música personalizada
        custom_music = None
        if request.music_id:
            mf = next(MUSIC_DIR.glob(f"{request.music_id}.*"), None)
            if mf and mf.exists():
                custom_music = mf
                logger.info(f"[{video_id}] Usando música personalizada: {mf.name}")
            else:
                logger.warning(f"[{video_id}] Música '{request.music_id}' não encontrada.")

        create_video(
            script=script,
            output_path=output_path,
            duration=int(actual_duration),
            audio_path=final_audio_path,
            add_music=request.music,
            bg_video_path=bg_video_path,
            caption_style=request.caption_style,
            custom_music_path=custom_music,
            music_volume=request.music_volume,
            visual_effects=request.visual_effects or [],
        )

        if not output_path.exists() or output_path.stat().st_size < 10_000:
            raise RuntimeError("Vídeo gerado está corrompido ou vazio — FFmpeg pode ter falhado silenciosamente.")

        _emit(jid, "render", "Vídeo renderizado ✓", 72)

        # ── 5. Legenda SRT ────────────────────────────────────────────────
        _emit(jid, "subtitle", "Gerando legendas SRT...", 76)
        save_srt(script=script, output_path=output_path, duration=int(actual_duration))
        _emit(jid, "subtitle", "Legendas geradas ✓", 80)

        # ── 6. Intro + Outro ──────────────────────────────────────────────
        if request.add_intro or request.add_outro:
            _emit(jid, "intro_outro", "Adicionando intro e outro...", 84)
            from app.services.video_editor import _find_ffmpeg as _ff
            ffmpeg_bin = _ff()
            intro_path = outro_path = None
            final_path = OUTPUT_DIR / f"final_{video_id}_{timestamp}.mp4"

            if request.add_intro:
                intro_path = OUTPUT_DIR / f"intro_{video_id}.mp4"
                try:
                    generate_intro(request.channel_name, request.topic, intro_path, ffmpeg_bin, style=request.style)
                except Exception as e:
                    logger.warning(f"[{video_id}] Intro falhou: {e}")
                    intro_path = None

            if request.add_outro:
                outro_path = OUTPUT_DIR / f"outro_{video_id}.mp4"
                try:
                    generate_outro(request.cta_text, request.cta_sub, outro_path, ffmpeg_bin)
                except Exception as e:
                    logger.warning(f"[{video_id}] Outro falhou: {e}")
                    outro_path = None

            concat_with_intro_outro(intro_path, output_path, outro_path, final_path, ffmpeg_bin)
            output_path.unlink(missing_ok=True)
            final_path.rename(output_path)
            for p in [intro_path, outro_path]:
                if p and p.exists():
                    p.unlink(missing_ok=True)
            _emit(jid, "intro_outro", "Intro e outro adicionados ✓", 92)

        # ── 7. Logo / watermark ───────────────────────────────────────────
        if request.logo_id:
            logo_file = next(LOGOS_DIR.glob(f"{request.logo_id}.*"), None)
            if logo_file and logo_file.exists():
                _emit(jid, "logo", "Aplicando logo/watermark...", 95)
                logo_out = OUTPUT_DIR / f"tmp_logo_{video_id}.mp4"
                try:
                    apply_logo_overlay(
                        video_path=output_path,
                        logo_path=logo_file,
                        output_path=logo_out,
                        position=request.logo_position,
                        size=request.logo_size,
                    )
                    output_path.unlink(missing_ok=True)
                    logo_out.rename(output_path)
                    _emit(jid, "logo", "Logo aplicado ✓", 97)
                except Exception as e:
                    logger.warning(f"[{video_id}] Logo falhou: {e}")
                    logo_out.unlink(missing_ok=True)

        # ── 8. Thumbnail + metadados ──────────────────────────────────────
        try:
            from app.services.video_editor import _find_ffmpeg as _ff2
            _thumb = extract_thumbnail(output_path, _ff2())
            if _thumb:
                logger.info(f"[{video_id}] Thumbnail: {_thumb.name}")
        except Exception as e:
            logger.warning(f"[{video_id}] Thumbnail falhou: {e}")

        try:
            meta = {
                "topic":         request.topic,
                "style":         request.style,
                "duration":      request.duration,
                "voice":         request.voice,
                "language":      request.language,
                "caption_style": request.caption_style,
                "filename":      filename,
                "created_at":    timestamp,
                "user_id":       current_user.get("id", ""),
            }
            meta_path = OUTPUT_DIR / f"meta_{video_id}_{timestamp}.json"
            meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.warning(f"[{video_id}] Meta falhou: {e}")

        download_url = f"/video/download/{filename}"
        _emit(jid, "done", "Vídeo pronto! 🎉", 100, download_url=download_url)
        logger.info(f"[{video_id}] Concluído: {filename}")

        # ── 9. Auto-upload YouTube ────────────────────────────────────────
        yt_video_id = None
        yt_url      = None
        if request.youtube_channel_id:
            try:
                import asyncio as _asyncio
                from app.database import AsyncSessionLocal
                from app.services.social import channel_service as _cs
                from app.integrations.youtube.client import YouTubeClient

                async def _do_yt_upload():
                    async with AsyncSessionLocal() as _db:
                        _ch = await _cs.get_channel(request.youtube_channel_id, _db)
                        if not _ch or str(_ch.platform.value) != "youtube":
                            logger.warning(f"[{video_id}] Canal {request.youtube_channel_id} não encontrado ou não é YouTube")
                            return None, None
                        _token  = await _cs.ensure_valid_token(_ch, _db)
                        _yt     = YouTubeClient(_token)
                        _result = await _yt.upload_video(
                            file_path=str(output_path),
                            title=request.topic,
                            description=f"Vídeo gerado por IA | estilo: {request.style}",
                            privacy_status=request.youtube_privacy,
                        )
                        return _result.get("video_id"), _result.get("url")

                # Run async upload on the main event loop (avoids asyncpg loop mismatch)
                from app.main import _main_loop as _app_loop
                import time as _time
                _yt_delay = 5
                for _yt_attempt in range(3):
                    try:
                        if _app_loop and _app_loop.is_running():
                            future = _asyncio.run_coroutine_threadsafe(_do_yt_upload(), _app_loop)
                            yt_video_id, yt_url = future.result(timeout=120)
                        else:
                            yt_video_id, yt_url = _asyncio.run(_do_yt_upload())
                        break
                    except Exception as _retry_exc:
                        _is_429 = "429" in str(_retry_exc)
                        if _is_429 and _yt_attempt < 2:
                            logger.warning(f"[{video_id}] YouTube 429 — aguardando {_yt_delay}s antes de retry {_yt_attempt + 1}/2...")
                            _time.sleep(_yt_delay)
                            _yt_delay *= 3
                        else:
                            raise

                if yt_url:
                    logger.info(f"[{video_id}] YouTube upload automático: {yt_url}")
            except Exception as _yt_exc:
                logger.warning(f"[{video_id}] Auto-upload YouTube falhou: {_yt_exc}", exc_info=True)

        return VideoResponse(
            success=True,
            message="Vídeo gerado com sucesso!",
            topic=request.topic,
            filename=filename,
            download_url=download_url,
            script=script,
            youtube_video_id=yt_video_id,
            youtube_url=yt_url,
        )

    except ValueError as exc:
        logger.error(f"[{video_id}] Erro de configuração: {exc}")
        _emit(jid, "error", str(exc), 0)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except RuntimeError as exc:
        logger.error(f"[{video_id}] Erro de processamento: {exc}")
        _emit(jid, "error", str(exc), 0)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    except Exception as exc:
        logger.exception(f"[{video_id}] Erro inesperado: {exc}")
        _emit(jid, "error", "Erro interno inesperado. Verifique os logs.", 0)
        raise HTTPException(
            status_code=500,
            detail="Erro interno inesperado. Verifique os logs do servidor.",
        ) from exc

    finally:
        _video_semaphore.release()
        if jid:
            with _active_jobs_lock:
                _active_jobs.discard(jid)
        # Garante limpeza de temporários mesmo em caso de erro
        for _p in [audio_path, *bg_video_path_ref]:
            try:
                Path(_p).unlink(missing_ok=True)
            except Exception:
                pass


# ── POST /video/upload-logo ───────────────────────────────────────────────────

@router.post("/upload-logo", summary="Enviar logo para watermark")
async def upload_logo(file: UploadFile = File(...)):
    """
    Recebe uma imagem (PNG/JPG/WEBP) e salva como logo reutilizável.
    Retorna o logo_id que deve ser passado em POST /video/generate.
    """
    if file.content_type not in ALLOWED_LOGO_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de arquivo inválido: {file.content_type}. Use PNG, JPG ou WEBP.",
        )

    data = await file.read()
    if len(data) > LOGO_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Logo muito grande. Máximo: 5 MB.")

    LOGOS_DIR.mkdir(parents=True, exist_ok=True)

    ext      = Path(file.filename or "logo.png").suffix.lower() or ".png"
    logo_id  = uuid.uuid4().hex[:12]
    logo_path = LOGOS_DIR / f"{logo_id}{ext}"
    logo_path.write_bytes(data)

    logger.info(f"Logo salvo: {logo_path.name} ({len(data) // 1024} KB)")
    return {
        "logo_id":   logo_id,
        "filename":  logo_path.name,
        "size_kb":   round(len(data) / 1024, 1),
        "preview_url": f"/static/logos/{logo_path.name}",
    }


# ── POST /video/preview ───────────────────────────────────────────────────────

@router.post("/quick-preview", summary="Gerar preview rápido de 5s")
def preview_route(body: dict) -> dict:
    """
    Gera um preview de 5s em baixa resolução (540×960) a partir do roteiro.
    Retorna a URL do arquivo MP4 de preview para reprodução inline.
    """
    script   = str(body.get("script", "")).strip()
    if not script:
        raise HTTPException(status_code=400, detail="Roteiro vazio.")

    preview_id   = uuid.uuid4().hex[:8]
    preview_path = OUTPUT_DIR / f"preview_{preview_id}.mp4"

    try:
        create_preview(script=script, output_path=preview_path, preview_duration=5.0)
        return {
            "preview_url": f"/static/outputs/preview_{preview_id}.mp4",
            "duration_s": 5,
        }
    except Exception as e:
        logger.exception(f"Erro ao gerar preview: {e}")
        raise HTTPException(status_code=500, detail=f"Falha ao gerar preview: {e}")


# ── POST /video/export-platforms/{filename} ──────────────────────────────────

@router.post("/export-platforms/{filename}", summary="Exportar vídeo em múltiplos formatos")
def export_platforms(filename: str) -> dict:
    """
    Gera versões 1:1 (Instagram feed) e 16:9 (YouTube) do vídeo 9:16 original.
    Os arquivos são salvos em static/outputs/ e acessíveis via /static/outputs/.
    """
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".mp4"):
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")

    video_path = OUTPUT_DIR / filename
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Vídeo não encontrado.")

    try:
        from app.services.video_editor import _find_ffmpeg
        ffmpeg  = _find_ffmpeg()
        exports = export_multi_platform(video_path, ffmpeg)
    except Exception as e:
        logger.exception(f"Erro na exportação multi-plataforma: {e}")
        raise HTTPException(status_code=500, detail=f"Falha na exportação: {e}")

    def _url(p):
        return f"/static/outputs/{p.name}" if p and p.exists() else None

    return {
        "original": {
            "label": "TikTok / Reels",
            "ratio": "9:16",
            "resolution": "1080×1920",
            "url": f"/video/download/{filename}",
        },
        "square": {
            "label": "Instagram Feed",
            "ratio": "1:1",
            "resolution": "1080×1080",
            "url": _url(exports.get("sq")),
            "filename": exports["sq"].name if exports.get("sq") else None,
        },
        "wide": {
            "label": "YouTube",
            "ratio": "16:9",
            "resolution": "1920×1080",
            "url": _url(exports.get("wide")),
            "filename": exports["wide"].name if exports.get("wide") else None,
        },
    }


# ── GET /video/download/{filename} ───────────────────────────────────────────

@router.get(
    "/download/{filename}",
    summary="Baixar vídeo gerado",
    description="Retorna o arquivo MP4 para download direto.",
)
def download_video(filename: str) -> FileResponse:
    """Serve o arquivo MP4 para download."""
    # Proteção contra path traversal
    if (
        not filename.endswith(".mp4")
        or "/" in filename
        or "\\" in filename
        or ".." in filename
    ):
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")

    file_path = OUTPUT_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Vídeo não encontrado.")

    return FileResponse(
        path=str(file_path),
        media_type="video/mp4",
        filename=filename,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── GET /video/list ───────────────────────────────────────────────────────────

@router.get(
    "/list",
    summary="Listar vídeos gerados",
    description="Retorna a lista de todos os vídeos MP4 já gerados.",
)
def list_videos(current_user: dict | None = Depends(get_optional_user)) -> dict:
    """Lista vídeos do usuário autenticado (ou todos se não autenticado, para retrocompatibilidade)."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    uid = (current_user or {}).get("id", "")

    videos = []
    for f in sorted(
        OUTPUT_DIR.glob("video_*.mp4"),
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    ):
        stat  = f.stat()
        stem  = f.stem  # ex: video_abc123_1779999999

        # Thumbnail
        thumb_path = OUTPUT_DIR / f"thumb_{stem}.jpg"
        thumb_url  = f"/static/outputs/thumb_{stem}.jpg" if thumb_path.exists() else None

        # Gera thumbnail se ausente
        if not thumb_url:
            try:
                from app.services.video_editor import _find_ffmpeg, extract_thumbnail
                t = extract_thumbnail(f, _find_ffmpeg())
                if t:
                    thumb_url = f"/static/outputs/{t.name}"
            except Exception:
                pass

        # Metadados
        parts = stem.split("_")  # ["video", id, ts]
        meta  = {}
        if len(parts) == 3:
            meta_path = OUTPUT_DIR / f"meta_{parts[1]}_{parts[2]}.json"
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except Exception:
                    pass

        # Filter by user: skip videos that belong to another user.
        # Videos with no user_id (pre-auth) are visible to everyone.
        meta_uid = meta.get("user_id", "")
        if uid and meta_uid and meta_uid != uid:
            continue

        videos.append({
            "filename":     f.name,
            "size_mb":      round(stat.st_size / (1024 * 1024), 2),
            "download_url": f"/video/download/{f.name}",
            "created_at":   int(stat.st_mtime),
            "thumbnail_url": thumb_url,
            "topic":         meta.get("topic", ""),
            "style":         meta.get("style", ""),
            "duration":      meta.get("duration", 30),
        })

    return {"total": len(videos), "videos": videos}


# ── GET /video/stats ─────────────────────────────────────────────────────────

@router.get("/stats", summary="Métricas gerais dos vídeos gerados")
def video_stats() -> dict:
    """Computa métricas a partir dos arquivos de meta e MP4 em static/outputs/."""
    from datetime import datetime, timedelta
    import collections

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    mp4_files = list(OUTPUT_DIR.glob("video_*.mp4"))

    total_videos  = len(mp4_files)
    total_size_mb = round(sum(f.stat().st_size for f in mp4_files) / (1024 * 1024), 1)

    styles       = collections.Counter()
    caption_styles = collections.Counter()
    topics       = []
    scores       = []
    durations    = []

    for f in mp4_files:
        parts = f.stem.split("_")  # video_{id}_{ts}
        if len(parts) != 3:
            continue
        meta_path = OUTPUT_DIR / f"meta_{parts[1]}_{parts[2]}.json"
        if meta_path.exists():
            try:
                m = json.loads(meta_path.read_text(encoding="utf-8"))
                if m.get("style"):      styles[m["style"]] += 1
                if m.get("caption_style"): caption_styles[m["caption_style"]] += 1
                if m.get("topic"):      topics.append(m["topic"])
                if m.get("viral_score"): scores.append(float(m["viral_score"]))
                if m.get("duration"):   durations.append(int(m["duration"]))
            except Exception:
                pass

    # Atividade: últimos 30 dias
    today    = datetime.now().date()
    day_counts = collections.Counter()
    for f in mp4_files:
        d = datetime.fromtimestamp(f.stat().st_mtime).date()
        day_counts[d] += 1

    activity = []
    for i in range(29, -1, -1):
        day = today - timedelta(days=i)
        activity.append({"date": day.strftime("%d/%m"), "count": day_counts.get(day, 0)})

    return {
        "total_videos":    total_videos,
        "total_size_mb":   total_size_mb,
        "viral_score_avg": round(sum(scores) / len(scores), 1) if scores else None,
        "avg_duration":    round(sum(durations) / len(durations)) if durations else None,
        "most_used_style": styles.most_common(1)[0][0] if styles else None,
        "styles":          dict(styles),
        "caption_styles":  dict(caption_styles),
        "top_topics":      [t for t, _ in collections.Counter(topics).most_common(5)],
        "activity":        activity,
    }


# ── GET /video/gallery ────────────────────────────────────────────────────────

@router.get("/gallery", include_in_schema=False)
def gallery():
    """Página de galeria com todos os vídeos gerados."""
    html_path = TEMPLATES_DIR / "gallery.html"
    html = html_path.read_text(encoding="utf-8")
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store, no-cache"})


# ── DELETE /video/delete/{filename} ──────────────────────────────────────────

@router.delete("/delete/{filename}", summary="Apagar vídeo")
def delete_video(filename: str):
    """Apaga um vídeo e seus arquivos associados (.srt)."""
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")

    deleted = []
    for ext in [".mp4", ".srt"]:
        f = OUTPUT_DIR / (filename.replace(".mp4", ext))
        if f.exists():
            f.unlink()
            deleted.append(f.name)

    if not deleted:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")

    return {"deleted": deleted}
