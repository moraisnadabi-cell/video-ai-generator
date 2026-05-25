"""
Utilitários FFmpeg: verificação de instalação, conversão e manipulação de vídeo.
"""
import json
import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def check_ffmpeg() -> dict:
    """
    Verifica se FFmpeg está instalado e acessível no PATH.

    Returns:
        Dict com 'available' (bool), 'version' (str) e 'path' (str).
    """
    result = {"available": False, "version": None, "path": None}

    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        logger.warning("FFmpeg NÃO encontrado no PATH do sistema.")
        return result

    try:
        proc = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            first_line = proc.stdout.split("\n")[0]
            result.update(
                available=True,
                version=first_line,
                path=ffmpeg_path,
            )
            logger.info(f"FFmpeg disponível: {first_line}")
    except Exception as e:
        logger.warning(f"Erro ao verificar FFmpeg: {e}")

    return result


def convert_to_vertical(input_path: Path, output_path: Path) -> Path:
    """
    Converte qualquer vídeo para formato vertical 1080x1920 (TikTok/Reels).

    Mantém o aspecto original com barras pretas nas laterais se necessário.

    Args:
        input_path: Vídeo de entrada.
        output_path: Vídeo de saída vertical.

    Returns:
        Path do vídeo convertido.

    Raises:
        RuntimeError: Se a conversão falhar.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-vf", (
            "scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black"
        ),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(output_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Erro na conversão para vertical: {result.stderr[-500:]}")

    logger.info(f"Convertido para vertical: {output_path.name}")
    return output_path


def add_subtitles_ffmpeg(
    video_path: Path,
    srt_path: Path,
    output_path: Path,
) -> Path:
    """
    Adiciona legendas hardcoded ao vídeo usando o filtro 'subtitles' do FFmpeg.

    Args:
        video_path: Vídeo sem legenda.
        srt_path: Arquivo SRT de legenda.
        output_path: Vídeo de saída com legenda.

    Returns:
        Path do vídeo com legenda (ou o original se falhar).
    """
    # No Windows, o filtro subtitles precisa de barras / e dois-pontos escapados
    srt_safe = str(srt_path).replace("\\", "/").replace(":", "\\:")

    style = (
        "FontName=Arial,"
        "FontSize=26,"
        "PrimaryColour=&H00FFFFFF,"   # branco
        "OutlineColour=&H00000000,"   # preto
        "BorderStyle=3,"
        "Outline=2,"
        "Shadow=1,"
        "Alignment=2,"                # centralizado na parte inferior
        "MarginV=60"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"subtitles='{srt_safe}':force_style='{style}'",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-movflags", "+faststart",
        str(output_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.warning(f"Falha ao adicionar legendas (usando vídeo sem legenda): {result.stderr[-300:]}")
        return video_path  # retorna original sem legenda

    logger.info(f"Legendas adicionadas: {output_path.name}")
    return output_path


def get_video_info(video_path: Path) -> dict:
    """
    Retorna metadados do vídeo usando FFprobe.

    Args:
        video_path: Arquivo de vídeo.

    Returns:
        Dict com streams e formato, ou {} se falhar.
    """
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return {}

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {}
