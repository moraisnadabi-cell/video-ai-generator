"""
O Vídeo que Escuta (Fase 1) — a pergunta que substitui formulários:

  "Me conta em meio minuto: o que esse dia teve de especial?"

O usuário responde por ÁUDIO (gravado no navegador) ou texto. O áudio é
transcrito via Groq Whisper (mesma infra do karaokê) e o texto vira o CORAÇÃO
do roteiro — a narração gira em torno do que o autor disse, com as palavras
dele. Falha graciosa: sem transcrição, o vídeo segue como antes.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Formatos que o Groq Whisper aceita (MediaRecorder do navegador grava webm)
VOICE_NOTE_EXTS = {".webm", ".ogg", ".mp3", ".m4a", ".wav", ".mp4", ".flac"}
_MAX_NOTE_BYTES = 15 * 1024 * 1024   # nota de voz de ~30-60s é < 1 MB


def transcribe_voice_note(audio_path: Path | str) -> str:
    """Transcreve a nota de voz do usuário (PT). "" em qualquer falha."""
    audio_path = Path(audio_path)
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or not audio_path.exists():
        return ""
    if audio_path.stat().st_size > _MAX_NOTE_BYTES:
        logger.warning("[listening] nota de voz grande demais — ignorada")
        return ""
    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        with open(audio_path, "rb") as f:
            resp = client.audio.transcriptions.create(
                file=(audio_path.name, f),
                model="whisper-large-v3-turbo",
                language="pt",
                response_format="json",
            )
        text = (getattr(resp, "text", "") or "").strip()
        if text:
            logger.info(f"[listening] nota transcrita ({len(text)} chars): {text[:80]!r}")
        return text[:1200]
    except Exception as exc:
        logger.warning(f"[listening] transcrição falhou: {type(exc).__name__}: {exc}")
        return ""
