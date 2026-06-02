"""
Cliente Pixabay — Fase de Qualidade V2

Fornece vídeos e música gratuitamente como segunda fonte de b-roll,
complementando o Pexels.

API gratuita: https://pixabay.com/api/docs/
- Vídeos: HD/4K, sem atribuição obrigatória, uso comercial livre
- Música: CC0, sem strikes no YouTube/TikTok
- Limite: sem rate limit documentado (generoso para uso razoável)

Registre-se em: https://pixabay.com/accounts/register/
Chave de API: https://pixabay.com/api/docs/ (gratuita após cadastro)
"""
from __future__ import annotations

import logging
import os
import random
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

_VIDEO_API = "https://pixabay.com/api/videos/"
_MUSIC_API = "https://pixabay.com/api/"

# Mapeamento de mood → categoria de música no Pixabay
_MOOD_TO_MUSIC_CATEGORY = {
    "energetic":  "hip-hop",
    "calm":       "ambient",
    "dramatic":   "cinematic",
    "inspiring":  "pop",
    "neutral":    "background",
}

# Mapeamento de mood → gêneros musicais para busca
_MOOD_TO_MUSIC_QUERY = {
    "energetic":  ["upbeat hip hop", "energetic background music", "trap beat"],
    "calm":       ["calm ambient", "soft background music", "lo-fi chill"],
    "dramatic":   ["cinematic dramatic", "epic background", "tension music"],
    "inspiring":  ["inspiring uplifting", "motivational music", "positive pop"],
    "neutral":    ["background music", "corporate ambient", "smooth background"],
}


# ── Vídeos ────────────────────────────────────────────────────────────────────

def search_videos(
    query: str,
    api_key: str,
    n: int = 4,
    min_duration: int = 6,
) -> list[str]:
    """
    Busca URLs de vídeo no Pixabay para a query.
    Retorna lista de URLs de download direto (HD, portrait prefere se disponível).
    """
    if not api_key:
        return []

    try:
        r = requests.get(
            _VIDEO_API,
            params={
                "key": api_key,
                "q": query,
                "video_type": "all",
                "per_page": min(n * 3, 20),
                "min_duration": min_duration,
                "safesearch": "true",
                "order": "popular",
            },
            timeout=10,
        )
        if r.status_code != 200:
            logger.warning(f"[Pixabay] Vídeos: status {r.status_code}")
            return []

        hits = r.json().get("hits", [])
        urls: list[str] = []

        for hit in hits:
            videos = hit.get("videos", {})
            # Prefere medium (720p) ou large (1080p)
            url = (
                videos.get("medium", {}).get("url")
                or videos.get("large", {}).get("url")
                or videos.get("small", {}).get("url")
            )
            if url:
                urls.append(url)
            if len(urls) >= n:
                break

        logger.debug(f"[Pixabay] {len(urls)} vídeos para '{query}'")
        return urls

    except Exception as exc:
        logger.warning(f"[Pixabay] Busca de vídeos falhou: {exc}")
        return []


# ── Música ────────────────────────────────────────────────────────────────────

def search_music(
    mood: str = "neutral",
    api_key: str = "",
    duration_hint: float = 30.0,
) -> str | None:
    """
    Busca uma faixa de música no Pixabay Audio compatível com o mood.
    Retorna URL de download direto ou None.

    O Pixabay não tem endpoint /api/audio/ público ainda —
    usamos /api/?media_type=music para sons gerais (disponível na API).
    """
    if not api_key:
        return None

    queries = _MOOD_TO_MUSIC_QUERY.get(mood, _MOOD_TO_MUSIC_QUERY["neutral"])
    query = random.choice(queries)

    try:
        # Endpoint de áudio do Pixabay (disponível via media_type=music em algumas versões)
        r = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": api_key,
                "q": query,
                "media_type": "music",
                "per_page": 10,
                "order": "popular",
            },
            timeout=10,
        )
        if r.status_code != 200:
            return None

        hits = r.json().get("hits", [])
        if not hits:
            return None

        # Escolhe uma faixa aleatória dos top hits
        hit = random.choice(hits[:5])
        audio_url = hit.get("audio", {}).get("url") or hit.get("largeImageURL")
        if audio_url and (audio_url.endswith(".mp3") or "audio" in audio_url):
            logger.info(f"[Pixabay] Música '{query}' encontrada: {audio_url[:60]}...")
            return audio_url

        return None

    except Exception as exc:
        logger.debug(f"[Pixabay] Busca de música falhou: {exc}")
        return None


def download_music(
    url: str,
    output_path: Path,
    duration: float,
    ffmpeg: str,
) -> Path | None:
    """
    Baixa e corta a faixa para a duração do vídeo.
    Aplica fade in (0.3s) e fade out (1.5s).
    """
    import subprocess

    raw_path = output_path.with_suffix(".raw.mp3")
    try:
        r = requests.get(url, timeout=30, stream=True)
        r.raise_for_status()
        raw_path.write_bytes(r.content)
    except Exception as exc:
        logger.warning(f"[Pixabay] Download de música falhou: {exc}")
        return None

    fade_out_start = max(0, duration - 1.5)
    cmd = [
        ffmpeg, "-y",
        "-i", str(raw_path),
        "-t", f"{duration:.2f}",
        "-af", (
            f"afade=t=in:st=0:d=0.3,"
            f"afade=t=out:st={fade_out_start:.2f}:d=1.5,"
            f"volume=0.18"
        ),
        "-c:a", "aac", "-b:a", "128k",
        str(output_path),
    ]
    r2 = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    raw_path.unlink(missing_ok=True)

    if r2.returncode == 0 and output_path.exists():
        logger.info(f"[Pixabay] Música processada: {output_path.name}")
        return output_path
    return None


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_api_key() -> str:
    return os.getenv("PIXABAY_API_KEY", "")
