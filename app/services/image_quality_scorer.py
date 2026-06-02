"""
Image Quality Scorer — nota 0-100 de qualidade técnica de um clipe/imagem.

Usado no modo "fundo real" (Pexels) para DESCARTAR clipes ruins antes de montar
o fundo. Mede de forma determinística (sem ML, sem API):

  - nitidez   (variância do Laplaciano) — borrado pontua baixo        → 40 pts
  - contraste (desvio-padrão da luminância)                            → 25 pts
  - brilho    (penaliza muito escuro / estourado)                      → 15 pts
  - resolução (altura do frame)                                        → 20 pts

"Realismo" e "relevância semântica" exigiriam um modelo tipo CLIP — fora do
escopo determinístico. A relevância já vem da busca por palavra-chave do tema.

Threshold padrão de descarte: 70 (configurável via IMAGE_SCORE_MIN).
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

logger = logging.getLogger(__name__)

# Kernel Laplaciano 3x3 para detectar bordas (proxy de nitidez/foco).
_LAPLACIAN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1)


def score_min() -> int:
    try:
        return int(os.getenv("IMAGE_SCORE_MIN", "70"))
    except ValueError:
        return 70


def image_score_enabled() -> bool:
    return os.getenv("ENABLE_IMAGE_SCORE", "1").strip().lower() not in ("0", "false", "no")


def score_image(img: Image.Image) -> int:
    """Pontua um frame PIL de 0 a 100 (qualidade técnica)."""
    gray = img.convert("L")

    # ── Nitidez: variância da resposta do Laplaciano (0-40) ───────────────────
    # Calibrado em footage Pexels real: borrado <80, nítido ~200+, marca cheia ~200.
    edges = gray.filter(_LAPLACIAN)
    sharp_var = ImageStat.Stat(edges).var[0]
    sharp_pts = max(0.0, min(40.0, (sharp_var / 200.0) * 40.0))

    # ── Contraste: desvio-padrão da luminância (0-25) ─────────────────────────
    # <15 lavado/sem graça, >60 ótimo.
    stddev = ImageStat.Stat(gray).stddev[0]
    contrast_pts = max(0.0, min(25.0, ((stddev - 15.0) / 45.0) * 25.0))

    # ── Brilho: penaliza muito escuro/estourado (0-15) ────────────────────────
    mean = ImageStat.Stat(gray).mean[0]
    # Ideal entre 70 e 190; cai linearmente fora dessa faixa
    if 70 <= mean <= 190:
        bright_pts = 15.0
    elif mean < 70:
        bright_pts = max(0.0, 15.0 * (mean / 70.0))
    else:
        bright_pts = max(0.0, 15.0 * ((255.0 - mean) / 65.0))

    # ── Resolução: altura do frame (0-20) ─────────────────────────────────────
    h = img.height
    res_pts = max(0.0, min(20.0, (h / 1080.0) * 20.0))

    total = int(round(sharp_pts + contrast_pts + bright_pts + res_pts))
    return max(0, min(100, total))


def score_image_file(path: Path) -> int:
    try:
        with Image.open(path) as im:
            return score_image(im)
    except Exception as e:   # noqa: BLE001
        logger.warning(f"[ImageScore] falha ao abrir {path}: {e}")
        return 0


def score_clip(clip_path: Path, ffmpeg: str = "ffmpeg") -> int:
    """
    Extrai um frame representativo (~1s) do clipe e pontua.
    Retorna 0 se não conseguir extrair (clipe inválido).
    """
    clip_path = Path(clip_path)
    if not clip_path.exists():
        return 0
    with tempfile.TemporaryDirectory() as td:
        frame = Path(td) / "f.png"
        r = subprocess.run(
            [ffmpeg, "-y", "-ss", "1", "-i", str(clip_path),
             "-vframes", "1", str(frame)],
            capture_output=True, text=True, timeout=30,
        )
        if r.returncode != 0 or not frame.exists():
            # tenta o primeiro frame (clipes < 1s)
            r2 = subprocess.run(
                [ffmpeg, "-y", "-i", str(clip_path),
                 "-vframes", "1", str(frame)],
                capture_output=True, text=True, timeout=30,
            )
            if r2.returncode != 0 or not frame.exists():
                return 0
        return score_image_file(frame)


def filter_clips_by_quality(
    clips: list[Path],
    ffmpeg: str = "ffmpeg",
    min_score: int | None = None,
) -> list[Path]:
    """
    Pontua cada clipe e descarta os abaixo de ``min_score``.
    Nunca devolve lista vazia se havia clipes: se TODOS reprovam, mantém o melhor
    (um fundo medíocre é melhor que cair no gradiente sem querer).
    """
    if not image_score_enabled() or not clips:
        return clips
    thresh = min_score if min_score is not None else score_min()

    scored = [(c, score_clip(c, ffmpeg)) for c in clips]
    for c, s in scored:
        logger.info(f"[ImageScore] {Path(c).name}: {s}/100")

    kept = [c for c, s in scored if s >= thresh]
    if kept:
        return kept

    # Todos reprovaram — mantém o de maior nota
    best = max(scored, key=lambda cs: cs[1])
    logger.warning(f"[ImageScore] todos < {thresh} — mantendo o melhor ({best[1]}/100)")
    return [best[0]]
