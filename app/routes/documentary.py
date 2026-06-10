"""
Aba "Meu Material → Documentário" — UI no navegador para o gerador de documentário
de vida cotidiana a partir das fotos/vídeos do próprio usuário.

POST /documentary/generate (multipart): recebe os arquivos + tema/fatos/opções, roda
`generate_documentary` numa thread (é bloqueante: TTS via HF Space + render) e devolve
a URL do MP4 pronto (servido por /static).
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.auth.dependencies import get_current_user
from app.auth.rbac import require_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documentary", tags=["documentary"])

_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "static" / "outputs" / "documentaries"
_MEDIA_EXTS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif",
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
}
_MAX_FILES = 30
_MAX_BYTES = 250 * 1024 * 1024   # 250 MB por arquivo
_SESSION_TTL_S = 2 * 3600        # sessão de análise expira em 2h
_METRICS_FILE = _OUTPUT_DIR / "metrics.jsonl"


def _log_metric(**kw) -> None:
    """Métrica de produto (aprovação/correção/ignorado) — 1 linha JSON por evento."""
    import json
    import time as _t
    try:
        _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with open(_METRICS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(_t.time()), **kw}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _sweep_sessions() -> None:
    """Remove sessões de análise antigas (uploads órfãos comem disco)."""
    import time as _t
    now = _t.time()
    for d in _OUTPUT_DIR.glob("session_*"):
        try:
            if d.is_dir() and now - d.stat().st_mtime > _SESSION_TTL_S:
                shutil.rmtree(d, ignore_errors=True)
        except Exception:
            pass


async def _save_media(files: list[UploadFile], dest: Path) -> list[Path]:
    """Salva as mídias na ORDEM enviada (prefixo numérico)."""
    dest.mkdir(parents=True, exist_ok=True)
    out: list[Path] = []
    for i, f in enumerate(files):
        ext = Path(f.filename or "").suffix.lower()
        if ext not in _MEDIA_EXTS:
            continue
        data = await f.read()
        if not data or len(data) > _MAX_BYTES:
            continue
        dst = dest / f"{i:03d}{ext}"
        dst.write_bytes(data)
        out.append(dst)
    return out


@router.post("/analyze", summary="Passo 1: analisa as mídias e devolve 'o que eu entendi'")
async def analyze(
    files: list[UploadFile] = File(...),
    theme: str = Form(...),
    facts: str = Form(""),
    special: str = Form(""),
    special_audio: UploadFile | None = File(None),
    current_user=Depends(get_current_user),
):
    """
    Tela "O que eu entendi": roda percepção (visão) + perfil do evento + transcrição
    da nota de voz UMA vez, guarda tudo numa sessão e devolve a hipótese para o
    usuário confirmar/corrigir/ignorar — só então /generate-from renderiza.
    """
    import json

    theme = (theme or "").strip()
    if not theme:
        raise HTTPException(400, "Informe um tema.")
    if not files or len(files) > _MAX_FILES:
        raise HTTPException(400, f"Envie de 1 a {_MAX_FILES} arquivos.")

    _sweep_sessions()
    job = uuid.uuid4().hex[:10]
    session = _OUTPUT_DIR / f"session_{job}"
    clip_paths = await _save_media(files, session)
    if not clip_paths:
        shutil.rmtree(session, ignore_errors=True)
        raise HTTPException(400, "Nenhum arquivo válido (fotos: jpg/png… vídeos: mp4/mov…).")

    # nota de voz (opcional)
    special = (special or "").strip()
    note_path = None
    if special_audio is not None and special_audio.filename:
        from app.services.documentary.listening import VOICE_NOTE_EXTS
        ext = Path(special_audio.filename).suffix.lower() or ".webm"
        if ext in VOICE_NOTE_EXTS:
            data = await special_audio.read()
            if data and len(data) <= 15 * 1024 * 1024:
                note_path = session / f"special{ext}"
                note_path.write_bytes(data)

    def _run_analysis():
        from app.services.documentary.event_profile import build_event_profile
        from app.services.documentary.listening import transcribe_voice_note
        from app.services.documentary.vision import perceive_clips
        from app.services.video_editor import _find_ffmpeg

        ffmpeg = _find_ffmpeg()
        perceptions = perceive_clips(clip_paths, ffmpeg)
        sp = special or (transcribe_voice_note(note_path) if note_path else "")
        profile = None
        try:
            profile = build_event_profile(perceptions, clip_paths, theme, facts=facts)
        except Exception as exc:
            logger.warning(f"[doc-ui] perfil falhou: {exc}")
        return perceptions, profile, sp

    perceptions, profile, special_text = await asyncio.to_thread(_run_analysis)

    analysis = {
        "theme": theme,
        "facts": facts,
        "special": special_text,
        "perceptions": perceptions,
        "event": profile.as_dict() if profile else None,
    }
    (session / "analysis.json").write_text(
        json.dumps(analysis, ensure_ascii=False), encoding="utf-8")

    logger.info(f"[doc-ui] análise job={job} | {len(clip_paths)} mídias | "
                f"evento={analysis['event'] and analysis['event'].get('event_name')!r}")
    return {
        "ok": True,
        "job": job,
        "event": analysis["event"],
        "special": special_text,
        "media_count": len(clip_paths),
        "descriptions": [p["desc"] for p in perceptions if p],
    }


@router.post("/generate-from", summary="Passo 2: gera o documentário da sessão analisada")
async def generate_from(
    job: str = Form(...),
    action: str = Form("confirm"),       # confirm | correct | ignore
    event_name: str = Form(""),
    organization: str = Form(""),
    location: str = Form(""),
    event_type: str = Form(""),
    voice_mode: str = Form("local"),
    pace: float = Form(0.90),
    seconds: int = Form(45),
    music: str = Form(""),
    current_user=Depends(get_current_user),
):
    import json

    job = "".join(c for c in (job or "") if c.isalnum())[:16]
    session = _OUTPUT_DIR / f"session_{job}"
    meta_file = session / "analysis.json"
    if not session.is_dir() or not meta_file.exists():
        raise HTTPException(410, "Sessão expirou — envie as mídias de novo.")
    analysis = json.loads(meta_file.read_text(encoding="utf-8"))
    clip_paths = sorted(p for p in session.iterdir()
                        if p.suffix.lower() in _MEDIA_EXTS)
    if not clip_paths:
        raise HTTPException(410, "Sessão sem mídias — envie de novo.")

    voice_mode = voice_mode if voice_mode in ("local", "api") else "local"
    pace = max(0.7, min(float(pace), 1.0))
    seconds = max(15, min(int(seconds), 180))
    from app.services.documentary.music import VALID_MOODS
    music = music if music in VALID_MOODS else ""
    action = action if action in ("confirm", "correct", "ignore") else "confirm"

    saved = analysis.get("event") or {}
    if action == "ignore":
        event_override: dict = {}
    else:
        event_override = {
            "event_name": (event_name or "").strip()[:120],
            "organization": (organization or "").strip()[:120],
            "location": (location or "").strip()[:80],
            "event_type": (event_type or "").strip().lower()[:20],
            "date_str": saved.get("date_str", ""),
            "time_of_day": saved.get("time_of_day", ""),
        }

    corrected = [k for k in ("event_name", "organization", "location", "event_type")
                 if action != "ignore" and event_override.get(k, "") != (saved.get(k) or "")]
    _log_metric(kind="event_review", user=str(getattr(current_user, "id", "") or ""),
                job=job, action=("correct" if corrected else action),
                had_event=bool(saved), corrected_fields=corrected)

    from app.services.documentary.documentary_video import generate_documentary

    try:
        result = await asyncio.to_thread(
            generate_documentary,
            theme=analysis["theme"],
            clip_paths=clip_paths,
            out_dir=_OUTPUT_DIR,
            target_seconds=seconds,
            facts=analysis.get("facts", ""),
            special=analysis.get("special", ""),
            pace=pace,
            voice_mode=voice_mode,
            music_mood=music,
            event_override=event_override,
            perceptions_override=analysis.get("perceptions"),
        )
    finally:
        shutil.rmtree(session, ignore_errors=True)

    if not result:
        _log_metric(kind="generation", job=job, ok=False)
        raise HTTPException(500, "Falha ao gerar o documentário. Veja os logs do servidor.")
    _log_metric(kind="generation", job=job, ok=True)

    name = Path(result["video_path"]).name
    return {
        "ok": True,
        "title": result.get("title", analysis["theme"]),
        "narration": result.get("narration", ""),
        "video_url": f"/static/outputs/documentaries/{name}",
    }


@router.post("/feedback", summary="Feedback do usuário sobre o vídeo gerado (👍/👎)")
async def feedback(
    job: str = Form(""),
    vote: str = Form(...),          # up | down
    comment: str = Form(""),
    current_user=Depends(get_current_user),
):
    vote = vote if vote in ("up", "down") else "down"
    _log_metric(kind="feedback", user=str(getattr(current_user, "id", "") or ""),
                job="".join(c for c in (job or "") if c.isalnum())[:16],
                vote=vote, comment=(comment or "").strip()[:300])
    return {"ok": True}


@router.get("/metrics", summary="Resumo das métricas da Fase 1 (admin)")
async def metrics_summary(current_user=Depends(require_admin)):
    """
    Agrega metrics.jsonl: taxa de aprovação do entendimento (confirm vs correct
    vs ignore), campos mais corrigidos, sucesso de geração e feedback 👍/👎.
    """
    import json
    from collections import Counter

    reviews, gens, feedbacks = Counter(), Counter(), Counter()
    corrected = Counter()
    if _METRICS_FILE.exists():
        for line in _METRICS_FILE.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            k = e.get("kind")
            if k == "event_review":
                reviews[e.get("action", "?")] += 1
                for f in e.get("corrected_fields", []):
                    corrected[f] += 1
            elif k == "generation":
                gens["ok" if e.get("ok") else "fail"] += 1
            elif k == "feedback":
                feedbacks[e.get("vote", "?")] += 1

    total_rev = sum(reviews.values()) or 1
    total_fb = sum(feedbacks.values()) or 1
    return {
        "reviews": dict(reviews),
        "taxa_confirmacao": round(reviews.get("confirm", 0) / total_rev, 2),
        "taxa_correcao": round(reviews.get("correct", 0) / total_rev, 2),
        "taxa_ignorado": round(reviews.get("ignore", 0) / total_rev, 2),
        "campos_mais_corrigidos": corrected.most_common(5),
        "geracoes": dict(gens),
        "feedback": dict(feedbacks),
        "aprovacao_usuario": round(feedbacks.get("up", 0) / total_fb, 2),
    }


@router.post("/generate", summary="Gera um documentário a partir das fotos/vídeos enviados")
async def generate(
    files: list[UploadFile] = File(...),
    theme: str = Form(...),
    facts: str = Form(""),
    special: str = Form(""),                          # "o que foi especial" (texto)
    special_audio: UploadFile | None = File(None),    # ou nota de voz (webm/ogg/mp3…)
    voice_mode: str = Form("local"),     # "local" = voz clonada XTTS; "api" = edge-tts (rápida)
    pace: float = Form(0.90),
    seconds: int = Form(45),
    music: str = Form(""),               # preset: celebracao|gratidao|institucional|documentario|"" (sem)
    current_user=Depends(get_current_user),
):
    theme = (theme or "").strip()
    if not theme:
        raise HTTPException(400, "Informe um tema.")
    if not files:
        raise HTTPException(400, "Envie ao menos uma foto ou vídeo.")
    if len(files) > _MAX_FILES:
        raise HTTPException(400, f"Máximo de {_MAX_FILES} arquivos por vez.")

    voice_mode = voice_mode if voice_mode in ("local", "api") else "local"
    pace = max(0.7, min(float(pace), 1.0))
    seconds = max(15, min(int(seconds), 180))
    from app.services.documentary.music import VALID_MOODS
    music = music if music in VALID_MOODS else ""

    # ── Salva os arquivos na ORDEM enviada (prefixo numérico preserva a ordem) ──
    job = uuid.uuid4().hex[:10]
    upload_dir = _OUTPUT_DIR / f"upload_{job}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    clip_paths: list[Path] = []
    try:
        for i, f in enumerate(files):
            ext = Path(f.filename or "").suffix.lower()
            if ext not in _MEDIA_EXTS:
                continue
            data = await f.read()
            if not data or len(data) > _MAX_BYTES:
                continue
            dst = upload_dir / f"{i:03d}{ext}"
            dst.write_bytes(data)
            clip_paths.append(dst)

        if not clip_paths:
            raise HTTPException(400, "Nenhum arquivo válido (fotos: jpg/png… vídeos: mp4/mov…).")

        # Nota de voz "o que foi especial" (opcional)
        note_path = None
        if special_audio is not None and special_audio.filename:
            from app.services.documentary.listening import VOICE_NOTE_EXTS
            ext = Path(special_audio.filename).suffix.lower() or ".webm"
            if ext in VOICE_NOTE_EXTS:
                note_data = await special_audio.read()
                if note_data and len(note_data) <= 15 * 1024 * 1024:
                    note_path = upload_dir / f"special{ext}"
                    note_path.write_bytes(note_data)

        logger.info(f"[doc-ui] job={job} | {len(clip_paths)} arquivos | tema={theme!r} | voz={voice_mode}")

        # generate_documentary é SÍNCRONO/bloqueante (HF Space + ffmpeg) → roda em thread
        from app.services.documentary.documentary_video import generate_documentary

        result = await asyncio.to_thread(
            generate_documentary,
            theme=theme,
            clip_paths=clip_paths,
            out_dir=_OUTPUT_DIR,
            target_seconds=seconds,
            facts=facts,
            special=special,
            special_audio=note_path,
            pace=pace,
            voice_mode=voice_mode,
            music_mood=music,
        )
    finally:
        shutil.rmtree(upload_dir, ignore_errors=True)   # limpa os uploads; o MP4 fica fora dessa pasta

    if not result:
        raise HTTPException(500, "Falha ao gerar o documentário. Veja os logs do servidor.")

    name = Path(result["video_path"]).name
    return {
        "ok": True,
        "title": result.get("title", theme),
        "narration": result.get("narration", ""),
        "video_url": f"/static/outputs/documentaries/{name}",
    }
