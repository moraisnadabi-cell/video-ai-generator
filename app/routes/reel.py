"""
Aba "Meu Material → Reel de Retenção" — UI no navegador para o editor de corte
de retenção a partir dos clipes do próprio usuário.

Diferente do documentário (que NARRA por cima das imagens), aqui o sistema EDITA
o que o usuário gravou: corta as pausas, formata 9:16, aplica grade e queima
legenda karaokê da fala real. Ver [[retention_cut]].

POST /reel/generate (multipart): recebe os clipes + opções, roda
`make_retention_cut` numa thread (bloqueante: ffmpeg) e devolve a URL do MP4.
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

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reel", tags=["reel"])

_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "static" / "outputs" / "reels"
_VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
_MAX_FILES = 20
_MAX_BYTES = 250 * 1024 * 1024   # 250 MB por arquivo


@router.post("/generate", summary="Edita os clipes enviados num corte de retenção vertical")
async def generate(
    files: list[UploadFile] = File(...),
    fit: str = Form("blur"),         # blur (nada cortado) | cover (full-bleed)
    grade: str = Form("warm"),       # warm | cinematic | clean | none
    captions: bool = Form(True),     # legenda karaokê da fala real
    cut_silence: bool = Form(True),  # remove pausas/tempo morto
    music: str = Form(""),           # celebracao|gratidao|institucional|documentario|"" (sem)
    current_user=Depends(get_current_user),
):
    if not files:
        raise HTTPException(400, "Envie ao menos um clipe.")
    if len(files) > _MAX_FILES:
        raise HTTPException(400, f"Máximo de {_MAX_FILES} clipes por vez.")

    fit = fit if fit in ("blur", "cover") else "blur"
    grade = grade if grade in ("warm", "cinematic", "clean", "none") else "warm"
    from app.services.documentary.music import VALID_MOODS
    music_mood = music if music in VALID_MOODS else None

    # ── Salva os clipes na ORDEM enviada (prefixo numérico preserva a ordem) ──
    job = uuid.uuid4().hex[:10]
    upload_dir = _OUTPUT_DIR / f"upload_{job}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    clip_paths: list[Path] = []
    out_path = _OUTPUT_DIR / f"reel_{job}_{int(time.time())}.mp4"
    try:
        for i, f in enumerate(files):
            ext = Path(f.filename or "").suffix.lower()
            if ext not in _VIDEO_EXTS:
                continue
            data = await f.read()
            if not data or len(data) > _MAX_BYTES:
                continue
            dst = upload_dir / f"{i:03d}{ext}"
            dst.write_bytes(data)
            clip_paths.append(dst)

        if not clip_paths:
            raise HTTPException(400, "Nenhum clipe válido (vídeos: mp4/mov/webm…).")

        logger.info(f"[reel] job={job} | {len(clip_paths)} clipes | fit={fit} "
                    f"grade={grade} cut={cut_silence} cap={captions} music={music_mood}")

        from app.services.retention_cut import make_retention_cut

        # make_retention_cut é SÍNCRONO/bloqueante (ffmpeg) → roda em thread
        result = await asyncio.to_thread(
            make_retention_cut,
            clip_paths, out_path,
            fit=fit,
            grade=grade,
            captions=captions,
            cut_silence=cut_silence,
            music_mood=music_mood,
        )
    except RuntimeError as exc:
        raise HTTPException(500, f"Falha ao editar: {exc}")
    finally:
        shutil.rmtree(upload_dir, ignore_errors=True)   # limpa os uploads; o MP4 fica fora dessa pasta

    name = Path(result["output"]).name
    return {
        "ok": True,
        "video_url": f"/static/outputs/reels/{name}",
        "duration": result["duration"],
        "segments_kept": result["segments_kept"],
        "time_removed": result["time_removed"],
        "captioned": result["captioned"],
        "music": result["music"],
    }
