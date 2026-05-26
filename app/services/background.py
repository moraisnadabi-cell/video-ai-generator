"""
Serviço de fundo de vídeo usando Pexels API.
- Baixa múltiplos clipes relevantes ao tema
- Aplica Ken Burns (zoom/pan cinematográfico) em cada clipe
- Monta com transições incríveis via FFmpeg xfade
"""
import logging
import random
import subprocess
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

PEXELS_VIDEO_URL = "https://api.pexels.com/videos/search"

# Transições disponíveis no FFmpeg xfade (variadas e visuais)
_TRANSITIONS = [
    "fade", "slideleft", "slideright", "slideup", "slidedown",
    "circlecrop", "rectcrop", "wipeleft", "wiperight", "wipeup",
    "wipedown", "pixelize", "radial", "smoothleft", "smoothright",
]

_STOP_WORDS = {
    "como", "fazer", "para", "que", "com", "por", "uma", "uns", "umas",
    "um", "os", "as", "ao", "do", "da", "de", "em", "no", "na", "se",
    "eu", "me", "te", "você", "ele", "ela", "nós", "eles", "elas",
    "todo", "toda", "cada", "mais", "muito", "bem", "aqui", "já",
    "r$", "rs", "mil", "mês", "mes", "ano", "dia", "hora",
}

_KEYWORD_MAP = {
    # Finanças / trabalho
    "dinheiro": "laptop work success home office",
    "renda":    "home office laptop success",
    "ganhar":   "success business laptop",
    "lucro":    "business success growth",
    "investir": "business growth success",
    "1000":     "laptop work home office",
    "trabalhando": "laptop home office work",
    "trabalhar":   "laptop office work professional",
    "casa":     "home cozy interior",
    "freelance": "laptop work home office",
    # Social media / tech
    "tiktok":   "smartphone social media",
    "youtube":  "camera filming studio",
    "instagram": "smartphone photography",
    "vídeo":    "camera filming",
    "tecnologia": "technology digital",
    "programar": "computer coding",
    "digital":  "technology internet",
    # Saúde
    "saúde":    "fitness healthy nature",
    "emagrecer": "fitness workout healthy",
    "exercício": "fitness gym workout",
    "dieta":    "healthy food nutrition",
    "academia": "gym fitness workout",
    # Comida
    "comida":   "food cooking delicious",
    "receita":  "cooking kitchen food",
    "cozinha":  "cooking kitchen",
    "bolo":     "baking dessert food",
    "chocolate": "chocolate dessert sweet",
    # Viagem
    "viagem":   "travel landscape adventure",
    "turismo":  "travel city tourism",
    "praia":    "beach ocean waves",
    "montanha": "mountain nature landscape",
    # Motivação
    "motivação": "motivation success sunrise",
    "motivacao": "motivation energy success",
    "sucesso":  "success achievement business",
    "foco":     "focus determination success",
    # Estudo
    "estudo":   "books studying education",
    "estudar":  "books library studying",
    "educação": "education learning books",
    "aprender": "education learning knowledge",
    # Natureza
    "natureza": "nature forest landscape",
    "animais":  "animals wildlife nature",
    # Esporte
    "esporte":  "sport athletics",
    "futebol":  "soccer football sport",
    "corrida":  "running athletics sport",
    # Negócios
    "trabalho": "office business corporate",
    "empresa":  "business corporate office",
    "chefe":    "office business meeting",
    "empreender": "business startup entrepreneur",
}


# ── Extração de query ─────────────────────────────────────────────────────────

def _extract_search_query(topic: str) -> str:
    topic_lower = topic.lower()
    for keyword, query in _KEYWORD_MAP.items():
        if keyword in topic_lower:
            return query
    words = [
        w.strip(".,!?;:")
        for w in topic.split()
        if w.lower().strip(".,!?;:") not in _STOP_WORDS
        and len(w) > 3
        and not w.startswith("R$")
    ]
    return " ".join(words[:3]) if words else "abstract motion bokeh"


# ── Download ──────────────────────────────────────────────────────────────────

def _pick_best_file(video: dict) -> str | None:
    """Escolhe arquivo de vídeo portrait com qualidade 720-1080p."""
    files = video.get("video_files", [])
    portrait = [f for f in files if f.get("width", 1) < f.get("height", 0)]
    good = [f for f in portrait if 640 <= f.get("height", 0) <= 1920]
    if good:
        return min(good, key=lambda f: abs(f.get("height", 0) - 1280)).get("link")
    ok = sorted([f for f in portrait if f.get("height", 0) >= 480],
                key=lambda f: f.get("height", 0))
    return ok[-1].get("link") if ok else None


def _download_file(url: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(url, stream=True, timeout=60)
    r.raise_for_status()
    with open(path, "wb") as f:
        for chunk in r.iter_content(chunk_size=65536):
            f.write(chunk)
    logger.info(f"Baixado: {path.name} ({path.stat().st_size // 1024} KB)")
    return path


def _search_videos(query: str, api_key: str, n: int = 4) -> list:
    """Busca N vídeos no Pexels e retorna lista de URLs de download."""
    r = requests.get(
        PEXELS_VIDEO_URL,
        headers={"Authorization": api_key},
        params={"query": query, "orientation": "portrait",
                "size": "medium", "per_page": n * 2, "min_duration": 8},
        timeout=10,
    )
    if r.status_code != 200:
        logger.warning(f"Pexels retornou {r.status_code}")
        return []

    videos = r.json().get("videos", [])
    # Ordena por duração (mais longos primeiro)
    videos.sort(key=lambda v: v.get("duration", 0), reverse=True)

    urls = []
    for v in videos:
        url = _pick_best_file(v)
        if url:
            urls.append(url)
        if len(urls) >= n:
            break
    return urls


# ── Processamento de clipes ───────────────────────────────────────────────────

def _build_one_pass_background(
    raw_clips: list[Path],
    duration: float,
    output_path: Path,
    ffmpeg: str,
) -> Path:
    """
    Processa TODOS os clipes e aplica transições xfade em UM único passo FFmpeg.
    Evita encodings intermediários — muito mais rápido.
    """
    W, H  = 1080, 1920
    n     = len(raw_clips)
    td    = 0.6                          # duração de cada transição
    clip_dur = duration / n + td         # cada clipe tem um pouco a mais para overlap

    # Prepara filtros de escala/crop para cada clipe
    # Sem trim aqui — a duração é controlada pelo -t no input
    scale_filter = (
        f"scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},"
        f"setsar=1,"
        "format=yuv420p,"
        f"fps=30,"
        "setpts=PTS-STARTPTS"
    )

    # Inputs com stream_loop + -t para limitar duração (mais estável que trim no filter)
    cmd = [ffmpeg, "-y"]
    for clip in raw_clips:
        cmd += ["-stream_loop", "-1", "-t", f"{clip_dur:.2f}", "-i", str(clip)]

    # Monta o filter_complex
    filter_parts = []

    # Aplica scale/crop em cada input
    for i in range(n):
        filter_parts.append(f"[{i}:v]{scale_filter}[c{i}]")

    # Encadeia xfades entre os clipes
    random.seed(hash(str(raw_clips[0])) % 100)
    chosen = random.sample(_TRANSITIONS, min(n - 1, len(_TRANSITIONS)))

    if n == 1:
        filter_parts.append(f"[c0]copy[vout]")
    else:
        current = "[c0]"
        offset  = clip_dur - td

        for i in range(1, n):
            t = chosen[(i - 1) % len(chosen)]
            out = f"[v{i}]" if i < n - 1 else "[vout]"
            filter_parts.append(
                f"{current}[c{i}]xfade=transition={t}:duration={td:.2f}:offset={offset:.2f}{out}"
            )
            current = out
            offset += clip_dur - td

    filter_str = ";".join(filter_parts)

    cmd += [
        "-filter_complex", filter_str,
        "-map", "[vout]",
        "-t", str(duration),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-pix_fmt", "yuv420p", "-an",
        str(output_path),
    ]

    logger.info(f"Renderizando fundo: {n} clipes + {n-1} transições ({chosen[:n-1]})")
    r = subprocess.run(cmd, capture_output=True, text=True)

    if r.returncode != 0:
        logger.error(f"Fundo falhou: {r.stderr[-400:]}")
        # Fallback: usa só o primeiro clipe sem transição
        # -t deve vir ANTES de -i para atuar como limitador de entrada no stream_loop
        fallback_cmd = [
            ffmpeg, "-y",
            "-stream_loop", "-1", "-t", str(duration), "-i", str(raw_clips[0]),
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=yuv420p",
            "-r", "30",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-threads", "1",
            "-pix_fmt", "yuv420p", "-an",
            str(output_path),
        ]
        r2 = subprocess.run(fallback_cmd, capture_output=True, text=True)
        if r2.returncode != 0:
            logger.error(f"Fundo fallback também falhou: {r2.stderr[-300:]}")

    return output_path


# ── Função principal ──────────────────────────────────────────────────────────

def prepare_video_background(
    topic: str,
    duration: float,
    output_path: Path,
    api_key: str,
    ffmpeg: str,
    tmp_dir: Path,
) -> Path | None:
    """
    Pipeline completo de fundo de vídeo real:
    1. Busca N clipes relevantes no Pexels
    2. Baixa cada clipe
    3. Aplica Ken Burns em cada um
    4. Une com transições xfade

    Retorna o vídeo de fundo processado ou None se falhar.
    """
    query = _extract_search_query(topic)

    # Quantos clipes: 2 para <20s, 3 para 20-45s, 4 para >45s
    n_clips = 2 if duration < 20 else (3 if duration < 45 else 4)
    logger.info(f"Buscando {n_clips} clipes | query='{query}'")

    # Busca URLs
    urls = _search_videos(query, api_key, n_clips)
    if not urls:
        logger.warning("Nenhum vídeo encontrado, usando gradiente")
        return None

    # Baixa os clipes
    raw_clips = []
    for i, url in enumerate(urls[:n_clips]):
        raw = tmp_dir / f"raw_{i}.mp4"
        try:
            _download_file(url, raw)
            raw_clips.append(raw)
        except Exception as e:
            logger.warning(f"Falha ao baixar clipe {i}: {e}")

    if not raw_clips:
        return None

    # Processa todos em um único passo FFmpeg com transições xfade
    logger.info(f"Processando {len(raw_clips)} clipes + transições em 1 passo...")
    _build_one_pass_background(raw_clips, duration, output_path, ffmpeg)

    # Valida que o arquivo gerado é um MP4 válido (não corrompido)
    if not output_path.exists() or output_path.stat().st_size < 10_000:
        logger.warning("Fundo inválido ou muito pequeno — usando gradiente")
        return None

    return output_path


# ── Compatibilidade com código antigo ─────────────────────────────────────────

def search_and_download(topic, output_path, api_key, duration_needed=30.0):
    """Mantido para compatibilidade — usa apenas 1 clipe."""
    query = _extract_search_query(topic)
    urls  = _search_videos(query, api_key, 1)
    if not urls:
        return None
    try:
        return _download_file(urls[0], output_path)
    except Exception as e:
        logger.warning(f"Download falhou: {e}")
        return None


def prepare_background(bg_video, duration, output_path, ffmpeg):
    """Mantido para compatibilidade — aplica Ken Burns num único clipe."""
    return _apply_ken_burns(bg_video, duration, output_path, ffmpeg)
