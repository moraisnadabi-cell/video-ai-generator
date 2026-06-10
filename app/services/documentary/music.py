"""
Trilha musical do documentário — presets de humor (Fase 1 do roadmap).

Presets: celebracao · gratidao · institucional · documentario. Fonte da faixa,
em ordem: (1) pasta LOCAL curada `app/static/music/beds/{mood}/` (o fundador/
admin deposita .mp3 royalty-free — melhor qualidade e zero dependência de rede);
(2) Pixabay (search_music já existente; endpoint instável → falha graciosa);
(3) None → vídeo segue sem música (nunca bloqueia a geração).

A faixa é preparada (loop até a duração, fades) SEM volume embutido — o nível
final e o DUCKING (música abaixa quando a narração fala, sidechaincompress)
acontecem no mix do documentary_video.
"""
from __future__ import annotations

import logging
import random
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

# mood do produto → mood do pixabay_client (_MOOD_TO_MUSIC_QUERY)
MOOD_TO_PIXABAY = {
    "celebracao": "inspiring",
    "gratidao": "calm",
    "institucional": "neutral",
    "documentario": "calm",
}
VALID_MOODS = set(MOOD_TO_PIXABAY)

BEDS_DIR = Path(__file__).resolve().parents[2] / "static" / "music" / "beds"
_AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".ogg")


def _prepare_bed(src: Path, duration: float, ffmpeg: str, tmp_dir: Path) -> Path | None:
    """Loop até a duração do vídeo + fade in/out. Volume fica p/ o mix (ducking)."""
    out = tmp_dir / "doc_music.mp3"
    fade_out = max(0.0, duration - 2.0)
    r = subprocess.run([
        ffmpeg, "-y", "-stream_loop", "-1", "-i", str(src),
        "-t", f"{duration:.2f}",
        "-af", f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out:.2f}:d=2.0",
        "-c:a", "libmp3lame", "-q:a", "4", str(out),
    ], capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not out.exists() or out.stat().st_size < 1000:
        logger.warning(f"[music] preparo da trilha falhou: {r.stderr[-160:]}")
        return None
    return out


def pick_music(mood: str, duration: float, ffmpeg: str, tmp_dir: Path) -> Path | None:
    """Resolve o preset de humor numa faixa pronta p/ mixar (ou None, sem drama)."""
    mood = (mood or "").strip().lower()
    if mood not in VALID_MOODS or duration <= 0:
        return None

    # 1. Biblioteca local curada (qualidade garantida, sem rede)
    local_dir = BEDS_DIR / mood
    if local_dir.is_dir():
        tracks = [p for p in local_dir.iterdir() if p.suffix.lower() in _AUDIO_EXTS]
        if tracks:
            src = random.choice(tracks)
            logger.info(f"[music] trilha local '{mood}': {src.name}")
            return _prepare_bed(src, duration, ffmpeg, tmp_dir)

    # 2. Pixabay (instável — qualquer falha cai p/ sem música)
    try:
        from app.services.pixabay_client import get_api_key, search_music
        url = search_music(MOOD_TO_PIXABAY[mood], get_api_key(), duration)
        if url:
            import requests
            raw = tmp_dir / "doc_music_raw.mp3"
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            raw.write_bytes(resp.content)
            logger.info(f"[music] trilha pixabay '{mood}' baixada")
            return _prepare_bed(raw, duration, ffmpeg, tmp_dir)
    except Exception as exc:
        logger.info(f"[music] pixabay indisponível ({exc}) — sem música")
    return None
