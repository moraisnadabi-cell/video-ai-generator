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
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth.dependencies import get_current_user, get_optional_user
from app.services.usage_limiter import require_video_quota, refund_video_usage_sync
from app.models.video_request import (
    VideoRequest, VideoResponse,
    ImproveScriptRequest, CaptionRequest, AnalyzeScriptRequest, BatchStartRequest,
)
from app.services.ai_script import generate_script, analyze_script, generate_scripts_batch, generate_captions, improve_script
from app.services.background import prepare_video_background
from app.services.intro_outro import generate_intro, generate_outro, concat_with_intro_outro
from app.services.subtitle import save_srt
from app.services.tts import generate_audio, get_audio_duration
from app.services.video_editor import create_video, apply_logo_overlay, apply_brand_watermark, extract_thumbnail, export_multi_platform, create_preview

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

# Mapeamento canônico content-type → extensão segura.
# Nunca usa o filename do cliente para derivar extensão — evita path traversal
# e injeção de extensões executáveis (.php, .py, etc.).
_LOGO_CT_EXT: dict[str, str] = {
    "image/png":  ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif":  ".gif",
}
_MUSIC_CT_EXT: dict[str, str] = {
    "audio/mpeg":  ".mp3",
    "audio/mp3":   ".mp3",
    "audio/wav":   ".wav",
    "audio/x-wav": ".wav",
    "audio/ogg":   ".ogg",
}


def _safe_upload_path(dest_dir: Path, file_id: str, content_type: str,
                       ct_map: dict[str, str], fallback_ext: str) -> Path:
    """
    Constrói um caminho de upload seguro garantindo que:
      1. A extensão vem do content-type validado (nunca do filename do cliente).
      2. O caminho final está dentro de dest_dir (proteção contra path traversal).
    """
    ext = ct_map.get(content_type, fallback_ext)
    candidate = (dest_dir / f"{file_id}{ext}").resolve()
    if not str(candidate).startswith(str(dest_dir.resolve())):
        raise HTTPException(status_code=400, detail="Caminho de upload inválido.")
    return candidate


# ── Magic bytes — assinaturas de formato real ─────────────────────────────────
# Valida o conteúdo do arquivo independente do Content-Type header (controlado
# pelo cliente). Impede que um arquivo .php seja salvo com Content-Type: image/png.
#
# Referências:
#   PNG  : RFC 2083           — 89 50 4E 47 0D 0A 1A 0A
#   JPEG : JFIF/Exif          — FF D8 FF
#   WEBP : Google WebP spec   — RIFF????WEBP
#   GIF  : GIF87a / GIF89a    — 47 49 46 38 {37,39} 61
#   MP3  : ID3v2 or MPEG sync — 49 44 33 | FF FB/F3/F2/FA/E0..
#   WAV  : RIFF-WAVE          — RIFF????WAVE
#   OGG  : Ogg bitstream      — 4F 67 67 53

def _check_magic_bytes(data: bytes, content_type: str) -> bool:
    """Retorna True se os magic bytes do arquivo batem com o content_type declarado."""
    if len(data) < 12:
        return False

    if content_type == "image/png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"

    if content_type == "image/jpeg":
        return data[:3] == b"\xff\xd8\xff"

    if content_type == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"

    if content_type == "image/gif":
        return data[:6] in (b"GIF87a", b"GIF89a")

    if content_type in ("audio/mpeg", "audio/mp3"):
        # ID3 tag (MP3 com metadados) ou sync word MPEG direto
        if data[:3] == b"ID3":
            return True
        # sync byte 0xFF + bits de layer/bitrate/sampling compatíveis com MPEG 1/2/2.5 Layer I/II/III
        return data[0] == 0xFF and (data[1] & 0xE0) == 0xE0

    if content_type in ("audio/wav", "audio/x-wav"):
        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"

    if content_type == "audio/ogg":
        return data[:4] == b"OggS"

    # Tipo desconhecido: deixa passar (evita falso positivo em formatos novos)
    return True

# Arquivo de narração fallback (raiz do projeto): usado quando todo TTS falha.
# Para ativar: coloque um fallback_narration.mp3 na raiz do projeto.
_PROJECT_ROOT   = Path(__file__).parent.parent.parent
FALLBACK_AUDIO  = _PROJECT_ROOT / os.getenv("FALLBACK_AUDIO_NAME", "fallback_narration.mp3")


def _apply_fallback_audio(src: Path, dst: Path, target_duration: int) -> None:
    """Copia o fallback_narration.mp3 para dst, estendendo com loop se for mais curto que target_duration."""
    import subprocess as _sp
    from app.services.video_editor import _find_ffmpeg as _ff
    src_dur = get_audio_duration(src)
    if src_dur >= target_duration - 1:
        shutil.copy2(src, dst)
        return
    # Arquivo mais curto que o vídeo: loopa até cobrir a duração necessária
    ffmpeg = _ff()
    r = _sp.run([
        ffmpeg, "-y",
        "-stream_loop", "-1",
        "-i", str(src),
        "-t", str(target_duration + 2),
        "-c:a", "aac", "-b:a", "128k",
        "-ar", "44100", "-ac", "2",
        str(dst),
    ], capture_output=True, text=True, timeout=60)
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size < 1000:
        shutil.copy2(src, dst)  # fallback do fallback: usa curto mesmo


# ── SSE progress queues (job_id → Queue) ─────────────────────────────────────
_progress: dict[str, queue.Queue] = {}

# ── Resultado final por job (job_id → dict) ──────────────────────────────────
# Guarda o resultado de cada job ('done' com download_url, ou 'error' com msg)
# para que a UI possa CONSULTAR (polling) mesmo se o SSE/fetch cair na geração
# longa (ex.: narração XTTS de minutos). Limitado a ~200 entradas (FIFO).
_job_results: dict[str, dict] = {}

def _store_result(job_id: str, result: dict) -> None:
    if not job_id:
        return
    _job_results[job_id] = result
    if len(_job_results) > 200:
        # remove a entrada mais antiga (ordem de inserção do dict)
        try:
            del _job_results[next(iter(_job_results))]
        except StopIteration:
            pass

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
                               speed=settings.get("speed", "normal"),
                               target_duration=int(settings.get("duration", 30)))
                final_audio = audio_path
                actual_dur  = get_audio_duration(final_audio)
            except Exception as e:
                logger.warning(f"[batch {i}] TTS falhou: {e}")
                if FALLBACK_AUDIO.exists():
                    try:
                        _apply_fallback_audio(FALLBACK_AUDIO, audio_path, int(actual_dur))
                        final_audio = audio_path
                        logger.info(f"[batch {i}] Usando fallback de áudio: {FALLBACK_AUDIO.name}")
                    except Exception:
                        pass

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
    # Guarda o resultado final para consulta via polling (resiliente a queda de conexão)
    if step in ("done", "error"):
        _store_result(job_id, {"step": step, "msg": msg, **extra})
    q = _progress.get(job_id)
    if q:
        q.put({"step": step, "msg": msg, "pct": pct, **extra})


@router.get("/result/{job_id}", summary="Consulta o resultado final de um job")
def get_job_result(job_id: str) -> dict:
    """
    Fallback de polling: a UI consulta isto quando o SSE/fetch cai durante uma
    geração longa. Retorna {step: 'done'|'error'|'pending', ...} — 'done' inclui
    download_url. O backend SEMPRE grava o resultado ao terminar, então mesmo se
    as conexões caírem a UI acha o vídeo pronto.
    """
    res = _job_results.get(job_id)
    if res:
        return res
    return {"step": "pending"}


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
def batch_start(body: BatchStartRequest) -> dict:
    """Inicia a geração em fila e retorna um batch_id para acompanhar via SSE."""
    topics = body.topics  # já validados e sanitizados pelo modelo

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    batch_id = uuid.uuid4().hex[:12]
    q: queue.Queue = queue.Queue()
    _batch_queues[batch_id] = q

    settings = body.model_dump(exclude={"topics"})
    thread = threading.Thread(
        target=_process_batch, args=(batch_id, topics, settings), daemon=True
    )
    thread.start()
    logger.info("[batch %s] Iniciado com %d temas", batch_id, len(topics))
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
                    event = await loop.run_in_executor(None, lambda: q.get(timeout=15))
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
                    # timeout curto (15s) → ping frequente mantém a conexão viva
                    # durante etapas longas (ex.: narração XTTS de 2-5min). Proxies
                    # (Railway) derrubam conexões ociosas em ~30-60s — pings de 15s
                    # evitam isso. Sem eles o SSE cai e a UI mostra "erro" indevido.
                    event = await loop.run_in_executor(
                        None, lambda: q.get(timeout=15)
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
def improve_script_route(body: ImproveScriptRequest) -> dict:
    """
    Recebe { script, improve_type, language?, score? } e retorna o roteiro
    com hook ou CTA reescritos pela IA.
    """
    script       = body.script.strip()
    improve_type = body.improve_type
    language     = body.language
    score        = body.score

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
def caption_route(body: CaptionRequest) -> dict:
    """
    Recebe { script, topic, language?, style? } e retorna captions +
    hashtags otimizadas para TikTok, Instagram e YouTube.
    """
    script   = body.script.strip()
    topic    = body.topic.strip()
    language = body.language
    style    = body.style

    try:
        return generate_captions(script=script, topic=topic, language=language, style=style)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        # Captions/hashtags são acessórios — o vídeo já está pronto. Em vez de
        # falhar (500), devolve um fallback básico derivado do tema para a UI
        # sempre ter algo utilizável.
        logger.warning(f"Captions via IA falharam, usando fallback: {e}")
        import re as _re
        words = [w.lower() for w in _re.findall(r"[A-Za-zÀ-ÿ0-9]+", topic) if len(w) > 2][:5]
        base_tags = words + ["viral", "fyp", "shorts"]
        caption_txt = topic.strip()[:150]
        return {
            "tiktok":    {"caption": caption_txt, "hashtags": (["fyp", "viral", "foryou"] + words)[:10]},
            "instagram": {"caption": caption_txt, "hashtags": (["reels", "explorepage"] + words)[:15]},
            "youtube":   {"caption": caption_txt, "hashtags": (["Shorts", "YouTubeShorts"] + words)[:8]},
            "fallback":  True,
        }


# ── POST /video/upload-music ──────────────────────────────────────────────────

@router.post("/upload-music", summary="Enviar música de fundo personalizada")
async def upload_music(file: UploadFile = File(...)):
    """
    Recebe um arquivo de áudio (MP3/WAV/OGG) para usar como trilha no vídeo.
    Retorna o music_id que deve ser passado em POST /video/generate.
    """
    ct = file.content_type or ""
    if ct not in ALLOWED_MUSIC_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo inválido: {ct}. Use MP3, WAV ou OGG.",
        )

    data = await file.read()
    if len(data) > MUSIC_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Arquivo muito grande. Máximo: 20 MB.")

    # Valida magic bytes — o Content-Type header é controlado pelo cliente
    # e pode estar mentindo. A assinatura do arquivo é a prova real do formato.
    if not _check_magic_bytes(data, ct):
        logger.warning("upload_music: magic bytes não batem com content_type=%r | size=%d", ct, len(data))
        raise HTTPException(status_code=400, detail="Conteúdo do arquivo não corresponde ao tipo declarado.")

    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    music_id   = uuid.uuid4().hex[:12]
    music_path = _safe_upload_path(MUSIC_DIR, music_id, ct, _MUSIC_CT_EXT, ".mp3")
    music_path.write_bytes(data)

    logger.info("Música salva: %s (%d KB)", music_path.name, len(data) // 1024)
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


# ── GET /video/test-voice ────────────────────────────────────────────────────

@router.get("/test-voice", summary="Testa pipeline XTTS de ponta a ponta")
def test_voice_pipeline() -> dict:
    """Chama o HF Space, converte WAV→MP3 e retorna diagnóstico completo."""
    import time as _time
    from pathlib import Path as _Path
    result: dict = {}
    try:
        from app.services.tts import gerar_narracao_hf_space, get_audio_duration
        from app.services.video_editor import _find_ffmpeg as _ff
        import subprocess as _sp

        script = "Voce consegue ganhar mais dinheiro em 30 dias seguindo este metodo simples."
        wav = OUTPUT_DIR / "test_voice_diag.wav"
        mp3 = OUTPUT_DIR / "test_voice_diag.mp3"

        result["script_chars"] = len(script)
        result["space_url"] = os.getenv("HF_SPACE_URL", "NAO_CONFIGURADO")

        t0 = _time.time()
        gerar_narracao_hf_space(script, wav, language="pt")
        result["wav_kb"] = wav.stat().st_size // 1024
        result["hf_elapsed_s"] = round(_time.time() - t0, 1)

        ffmpeg = _ff()
        r = _sp.run([ffmpeg, "-y", "-i", str(wav),
                     "-ar", "44100", "-ac", "2", "-b:a", "192k", str(mp3)],
                    capture_output=True, text=True, timeout=60)
        wav.unlink(missing_ok=True)
        result["ffmpeg_ok"] = r.returncode == 0
        if mp3.exists():
            result["mp3_kb"] = mp3.stat().st_size // 1024
            result["mp3_duration_s"] = round(get_audio_duration(mp3), 1)
            result["listen_url"] = f"/static/outputs/test_voice_diag.mp3"
        result["status"] = "OK"
    except Exception as e:
        result["status"] = "FALHOU"
        result["error"] = str(e)
    return result


# ── POST /video/analyze-script ───────────────────────────────────────────────

@router.post("/analyze-script", summary="Analisar potencial viral do roteiro")
def analyze_script_route(body: AnalyzeScriptRequest) -> dict:
    """
    Recebe { script, duration } e retorna scores de viralidade via IA.
    """
    script   = body.script.strip()
    duration = body.duration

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
def generate_video(request: VideoRequest, current_user: dict = Depends(require_video_quota)) -> VideoResponse:
    """
    Pipeline completo de geração de vídeo:
      1. Gera roteiro via Replicate API
      2. Cria vídeo MP4 1080x1920 com PIL + FFmpeg
      3. Salva legenda SRT
      4. Retorna URL de download
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # O crédito já foi debitado na ADMISSÃO (require_video_quota). Qualquer saída
    # SEM produzir vídeo precisa estornar — senão o pagante perde crédito à toa.
    _uid_for_refund = current_user.get("id", "") if current_user else ""

    # ── Guarda de espaço em disco ─────────────────────────────────────────────
    free_mb = shutil.disk_usage(OUTPUT_DIR).free // (1024 * 1024)
    if free_mb < _MIN_FREE_MB:
        logger.error(f"Disco cheio: apenas {free_mb} MB livres (mínimo {_MIN_FREE_MB} MB)")
        refund_video_usage_sync(_uid_for_refund)
        raise HTTPException(
            status_code=503,
            detail=f"Servidor sem espaço em disco ({free_mb} MB livres). Tente mais tarde.",
        )

    # ── Limita concorrência ───────────────────────────────────────────────────
    if not _video_semaphore.acquire(blocking=False):
        refund_video_usage_sync(_uid_for_refund)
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
                refund_video_usage_sync(_uid_for_refund)
                raise HTTPException(
                    status_code=409,
                    detail="Este job já está sendo processado. Aguarde a conclusão.",
                )
            _active_jobs.add(jid)

    logger.info(f"[{video_id}] Iniciando geração | tema='{request.topic}' | dur={request.duration}s | job={jid or 'sem SSE'}")

    audio_path = OUTPUT_DIR / f"audio_{video_id}_{timestamp}.mp3"
    bg_video_path_ref: list[Path] = []   # mutável para o finally poder limpar
    _succeeded = False                    # controla estorno de crédito no finally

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

        # ── 1b. Otimização do roteiro ─────────────────────────────────────
        # Limpa, expande siglas/símbolos, insere pausas naturais e segmenta
        # frases longas. `spoken` melhora a prosódia do TTS; `caption` mantém
        # legendas/SRT legíveis e alinhadas ao áudio. Fail-safe: em erro
        # retorna o texto original.
        from app.services.script_optimizer import optimize as _optimize_script
        _opt = _optimize_script(script)
        tts_script = _opt.spoken or script
        caption_script = _opt.caption or script
        logger.info(f"[{video_id}] Roteiro otimizado: {_opt.stats}")

        # ── 2. Narração TTS ───────────────────────────────────────────────
        from app.services.audio_pipeline import generate_audio_for_video, resolve_voice_mode
        from app.services.video_editor import _find_ffmpeg as _find_ff

        _effective_mode = resolve_voice_mode(getattr(request, "voice_mode", "api"))
        _emit(
            jid, "tts",
            "Gerando narração com voz clonada..." if _effective_mode == "local" else "Gerando narração emocional...",
            18,
        )
        actual_duration = request.duration
        final_audio_path = None
        try:
            _result = generate_audio_for_video(
                script=tts_script,
                output_mp3=audio_path,
                voice_mode=_effective_mode,
                language=request.language,
                voice=request.voice,
                speed=request.speed,
                narrator=request.narrator or "apresentador",
                target_duration=request.duration,
                ffmpeg=_find_ff(),
            )
            if _result and _result.exists() and _result.stat().st_size > 1000:
                final_audio_path = _result
                _emit(jid, "tts", "Narração gerada ✓", 30)
                logger.info(f"[{video_id}] Áudio ({_effective_mode}): {_result.stat().st_size // 1024} KB")
            else:
                raise RuntimeError(f"generate_audio_for_video retornou sem arquivo válido (mode={_effective_mode})")
        except Exception as e:
            import traceback as _tb
            _err_log = Path(__file__).parent.parent.parent / "xtts_error.log"
            with open(_err_log, "a", encoding="utf-8") as _f:
                _f.write(f"\n=== {video_id} | voice_mode={getattr(request,'voice_mode','?')} ===\n")
                _f.write(f"{type(e).__name__}: {e}\n")
                _f.write(_tb.format_exc())
            logger.warning(f"[{video_id}] TTS falhou ({type(e).__name__}): {e}")
            if FALLBACK_AUDIO.exists():
                try:
                    _apply_fallback_audio(FALLBACK_AUDIO, audio_path, request.duration)
                    final_audio_path = audio_path
                    logger.info(f"[{video_id}] Fallback: {FALLBACK_AUDIO.name} → {audio_path.stat().st_size // 1024} KB")
                    _emit(jid, "tts", "Usando narração de fallback ✓", 30)
                except Exception as fe:
                    logger.warning(f"[{video_id}] Fallback de áudio falhou: {fe}")
                    _emit(jid, "tts", "Narração indisponível, prosseguindo sem áudio", 30)
            else:
                _emit(jid, "tts", "Narração indisponível, prosseguindo sem áudio", 30)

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
            script=caption_script,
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
        srt_path = output_path.with_suffix(".srt")
        save_srt(script=caption_script, output_path=output_path, duration=int(actual_duration))
        _emit(jid, "subtitle", "Legendas geradas ✓", 80)

        # ── 5b. QA automático (score de qualidade — não bloqueia) ─────────
        try:
            from app.services.video_quality_validator import validate_video
            _qa = validate_video(output_path, srt_path=srt_path, expected_duration=actual_duration)
            logger.info(f"[{video_id}] {_qa.summary()} | meta={_qa.meta}")
            if not _qa.passed:
                logger.warning(f"[{video_id}] QA abaixo do ideal: {_qa.issues}")
        except Exception as _qe:
            logger.warning(f"[{video_id}] QA validator falhou: {_qe}")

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

        # ── 7b. Marca d'água da plataforma (plano Free) ───────────────────
        # O plano define watermark=True para Free e False para Criadores. Default
        # True por segurança: se o plano não puder ser resolvido, marca mesmo.
        _plan = current_user.get("plan", {}) if current_user else {}
        if _plan.get("watermark", True):
            _emit(jid, "watermark", "Aplicando marca d'água...", 98)
            wm_out = OUTPUT_DIR / f"tmp_wm_{video_id}.mp4"
            try:
                apply_brand_watermark(video_path=output_path, output_path=wm_out)
                output_path.unlink(missing_ok=True)
                wm_out.rename(output_path)
                logger.info(f"[{video_id}] Marca d'água aplicada (plano Free)")
            except Exception as e:
                logger.warning(f"[{video_id}] Marca d'água falhou: {e}")
                wm_out.unlink(missing_ok=True)

        # ── 8. Thumbnail + metadados ──────────────────────────────────────
        _thumb = None
        try:
            from app.services.video_editor import _find_ffmpeg as _ff2
            _thumb = extract_thumbnail(output_path, _ff2())
            if _thumb:
                logger.info(f"[{video_id}] Thumbnail: {_thumb.name}")
        except Exception as e:
            logger.warning(f"[{video_id}] Thumbnail falhou: {e}")

        _uid = current_user.get("id", "") if current_user else ""

        # Tamanho do arquivo (capturado ANTES de qualquer remoção local p/ R2)
        size_mb = None
        try:
            size_mb = round(output_path.stat().st_size / (1024 * 1024), 2)
        except Exception:
            pass

        # ── Upload para Cloudflare R2 (se configurado) ───────────────────
        r2_url = None
        thumb_url = f"/static/outputs/thumb_{output_path.stem}.jpg" if _thumb else None
        try:
            from app.services.cloud_storage import (
                upload_video as _r2_upload, upload_thumbnail as _r2_thumb, r2_enabled,
            )
            if r2_enabled():
                r2_url = _r2_upload(output_path, _uid)
                if r2_url:
                    logger.info(f"[{video_id}] R2: {r2_url}")
                if _thumb:
                    _turl = _r2_thumb(_thumb, _uid)
                    if _turl:
                        thumb_url = _turl
                        _thumb.unlink(missing_ok=True)  # thumb já está no R2
                # libera o MP4 local só se não for usado no upload do YouTube
                if r2_url and not request.youtube_channel_id:
                    output_path.unlink(missing_ok=True)
        except Exception as e:
            logger.warning(f"[{video_id}] R2 upload falhou (usando local): {e}")

        meta = {}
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
                "user_id":       _uid,
                "r2_url":        r2_url or "",
                "thumb_url":     thumb_url or "",
                "size_mb":       size_mb,
            }
            meta_path = OUTPUT_DIR / f"meta_{video_id}_{timestamp}.json"
            meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.warning(f"[{video_id}] Meta falhou: {e}")

        # Persiste no banco (fonte da verdade da listagem; sobrevive a redeploys)
        try:
            from app.services.video_store import record_meta_sync
            record_meta_sync(meta)
        except Exception as e:
            logger.warning(f"[{video_id}] Registro no DB falhou: {e}")

        download_url = r2_url or f"/video/download/{filename}"
        _emit(jid, "done", "Vídeo pronto! 🎉", 100, download_url=download_url)
        logger.info(f"[{video_id}] Concluído: {filename}")

        # ── 9. Auto-upload YouTube ────────────────────────────────────────
        # Recurso EXCLUSIVO de planos com auto_publish (Criadores). Admin sempre pode.
        # Free pode até mandar um youtube_channel_id (UI antiga/cliente próprio), mas
        # aqui é ignorado — a publicação automática não acontece.
        yt_video_id = None
        yt_url      = None
        _yt_plan = current_user.get("plan") if current_user else None
        _yt_is_admin = (current_user.get("role") == "admin") if current_user else False
        _yt_can_publish = _yt_is_admin or bool(_yt_plan and _yt_plan.get("auto_publish"))
        if request.youtube_channel_id and not _yt_can_publish:
            logger.info(f"[{video_id}] Auto-publish YouTube ignorado — plano sem auto_publish")
        if request.youtube_channel_id and _yt_can_publish:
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
                        # Descrição rica com link do produto/afiliado no topo (mais cliques)
                        from app.services.youtube_publish import build_short_metadata
                        _aff = (
                            {"link": request.affiliate_link, "pitch": request.affiliate_pitch}
                            if getattr(request, "affiliate_link", "") else None
                        )
                        _meta = build_short_metadata(request.topic, "", affiliate=_aff)
                        _result = await _yt.upload_video(
                            file_path=str(output_path),
                            title=_meta["title"],
                            description=_meta["description"],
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

        _succeeded = True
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
        # Estorna o crédito se a geração falhou sem entregar vídeo (não pune o pagante)
        if not _succeeded:
            refund_video_usage_sync(_uid_for_refund)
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
    ct = file.content_type or ""
    if ct not in ALLOWED_LOGO_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de arquivo inválido: {ct}. Use PNG, JPG ou WEBP.",
        )

    data = await file.read()
    if len(data) > LOGO_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Logo muito grande. Máximo: 5 MB.")

    # Valida magic bytes — prova definitiva do formato real do arquivo
    if not _check_magic_bytes(data, ct):
        logger.warning("upload_logo: magic bytes não batem com content_type=%r | size=%d", ct, len(data))
        raise HTTPException(status_code=400, detail="Conteúdo do arquivo não corresponde ao tipo declarado.")

    LOGOS_DIR.mkdir(parents=True, exist_ok=True)

    logo_id   = uuid.uuid4().hex[:12]
    logo_path = _safe_upload_path(LOGOS_DIR, logo_id, ct, _LOGO_CT_EXT, ".png")
    logo_path.write_bytes(data)

    logger.info("Logo salvo: %s (%d KB)", logo_path.name, len(data) // 1024)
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
        logger.exception("Erro ao gerar preview: %s", e)
        raise HTTPException(status_code=500, detail="Falha ao gerar preview. Tente novamente.")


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
        logger.exception("Erro na exportação multi-plataforma: %s", e)
        raise HTTPException(status_code=500, detail="Falha na exportação. Tente novamente.")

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

async def _stream_remote_as_attachment(url: str, filename: str):
    """
    Transmite um arquivo remoto (R2) de volta com Content-Disposition: attachment,
    FORÇANDO o download. Um 302 pro R2 (cross-origin) faz o navegador só ABRIR o
    vídeo — o atributo download/header se perde no redirect. Streaming resolve.
    Em caso de falha, cai no redirect (melhor abrir que nada).
    """
    import httpx
    try:
        client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=300.0), follow_redirects=True)
        resp = await client.send(client.build_request("GET", url), stream=True)
        if resp.status_code != 200:
            await resp.aclose()
            await client.aclose()
            return RedirectResponse(url=url, status_code=302)

        async def _gen():
            try:
                async for chunk in resp.aiter_bytes(65536):
                    yield chunk
            finally:
                await resp.aclose()
                await client.aclose()

        return StreamingResponse(
            _gen(),
            media_type="video/mp4",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception:
        return RedirectResponse(url=url, status_code=302)


@router.get(
    "/download/{filename}",
    summary="Baixar vídeo gerado",
    description="Retorna o arquivo MP4 para download direto.",
)
async def download_video(filename: str):
    """Serve o MP4 forçando download. Se houver no R2, transmite com attachment; senão serve local."""
    if not filename.endswith(".mp4") or "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")

    # 1) Banco: se houver r2_url, transmite com attachment (força download)
    try:
        from app.database import get_db_ctx
        from app.services.video_store import get_video
        async with get_db_ctx() as db:
            v = await get_video(filename, db)
        if v and v.r2_url:
            return await _stream_remote_as_attachment(v.r2_url, filename)
    except Exception:
        pass

    # 2) Fallback: r2_url no meta JSON local (compatibilidade)
    stem = filename.replace(".mp4", "")
    parts = stem.replace("video_", "", 1).rsplit("_", 1)
    if len(parts) == 2:
        meta_path = next(OUTPUT_DIR.glob(f"meta_{parts[0]}_{parts[1]}.json"), None)
        if meta_path and meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if r2_url := meta.get("r2_url"):
                    return await _stream_remote_as_attachment(r2_url, filename)
            except Exception:
                pass

    file_path = (OUTPUT_DIR / filename).resolve()
    if not str(file_path).startswith(str(OUTPUT_DIR.resolve())):
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")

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
async def list_videos(current_user: dict = Depends(get_current_user)) -> dict:
    """Lista apenas os vídeos do usuário autenticado, a partir do banco (persistente)."""
    from app.database import get_db_ctx
    from app.services.video_store import list_for_user
    uid = current_user.get("id", "")
    async with get_db_ctx() as db:
        videos = await list_for_user(uid, db)
    return {"total": len(videos), "videos": videos}


# ── GET /video/stats ─────────────────────────────────────────────────────────

@router.get("/stats", summary="Métricas gerais dos vídeos gerados")
async def video_stats(current_user: dict = Depends(get_current_user)) -> dict:
    """Métricas dos vídeos do usuário autenticado, a partir do banco (persistente)."""
    from datetime import datetime, timedelta
    import collections
    from app.database import get_db_ctx
    from app.services.video_store import rows_for_user

    uid = current_user.get("id", "")
    async with get_db_ctx() as db:
        rows = await rows_for_user(uid, db)

    total_videos  = len(rows)
    total_size_mb = round(sum((r.size_mb or 0) for r in rows), 1)

    styles       = collections.Counter()
    caption_styles = collections.Counter()
    topics       = []
    scores       = []
    durations    = []
    day_counts   = collections.Counter()

    for r in rows:
        if r.style:         styles[r.style] += 1
        if r.caption_style: caption_styles[r.caption_style] += 1
        if r.topic:         topics.append(r.topic)
        if r.viral_score is not None: scores.append(float(r.viral_score))
        if r.duration:      durations.append(int(r.duration))
        if r.created_at:    day_counts[r.created_at.date()] += 1

    today    = datetime.utcnow().date()
    activity = []
    for i in range(29, -1, -1):
        day = today - timedelta(days=i)
        activity.append({"date": day.strftime("%d/%m"), "count": day_counts.get(day, 0)})

    # Política de retenção: com R2 os vídeos persistem; sem R2 o disco local é
    # limpo após VIDEO_MAX_AGE_DAYS — o usuário precisa saber para baixar a tempo.
    persistent = False
    try:
        from app.services.cloud_storage import r2_enabled
        persistent = r2_enabled()
    except Exception:
        persistent = False
    retention_days = int(os.getenv("VIDEO_MAX_AGE_DAYS", "7"))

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
        "storage": {
            "persistent":     persistent,
            "retention_days": None if persistent else retention_days,
        },
    }


# ── GET /video/gallery ────────────────────────────────────────────────────────

@router.get("/gallery", include_in_schema=False)
async def gallery(request: Request):
    """Página de galeria com os vídeos do usuário. Requer login."""
    from app.auth.dependencies import get_optional_user
    if await get_optional_user(request, None, None) is None:
        return RedirectResponse(url="/auth/login?next=/video/gallery", status_code=302)
    response = _templates.TemplateResponse(request, "gallery.html")
    response.headers["Cache-Control"] = "no-store, no-cache"
    return response


# ── DELETE /video/delete/{filename} ──────────────────────────────────────────

@router.delete("/delete/{filename}", summary="Apagar vídeo")
async def delete_video(filename: str, current_user: dict = Depends(get_current_user)):
    """Apaga um vídeo: registro no DB + arquivo no R2 + cópias locais. Só o dono."""
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")

    uid = current_user.get("id", "")
    from app.database import get_db_ctx
    from app.services.video_store import delete_for_user

    async with get_db_ctx() as db:
        status = await delete_for_user(filename, uid, db)
    if status == "forbidden":
        raise HTTPException(status_code=403, detail="Sem permissão para apagar este vídeo.")

    stem = filename[:-4] if filename.endswith(".mp4") else filename

    # Remove do R2 (mp4 + thumbnail), se configurado
    try:
        from app.services.cloud_storage import delete_video as _r2_del
        _r2_del(filename, uid)
        _r2_del(f"thumb_{stem}.jpg", uid)
    except Exception:
        pass

    # Remove cópias locais (se existirem)
    deleted = []
    for name in (filename, filename.replace(".mp4", ".srt")):
        f = OUTPUT_DIR / name
        if f.exists():
            f.unlink()
            deleted.append(f.name)
    for f in OUTPUT_DIR.glob(f"meta_*_{stem.split('_')[-1]}.json"):
        f.unlink()
    for f in OUTPUT_DIR.glob(f"thumb_{stem}.*"):
        f.unlink()

    if status == "not_found" and not deleted:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado.")

    return {"deleted": deleted or [filename]}
