"""
Serviço de download de vídeos externos via URL.
Usa yt-dlp para suportar YouTube, TikTok, Instagram e outros.
"""
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

_URL_PATTERN = re.compile(r"^https?://[^\s/$.?#].[^\s]*$")


def is_valid_url(text: str) -> bool:
    """Verifica se a string é uma URL HTTP/HTTPS válida."""
    return bool(_URL_PATTERN.match(text.strip()))


def download_video(url: str, output_dir: Path) -> Path:
    """
    Baixa um vídeo de uma URL usando yt-dlp.

    Suporta: YouTube, TikTok, Instagram, Twitter/X e +1000 sites.

    Args:
        url: URL do vídeo a ser baixado.
        output_dir: Diretório onde o vídeo será salvo.

    Returns:
        Path do arquivo de vídeo baixado.

    Raises:
        RuntimeError: Se yt-dlp não estiver instalado ou o download falhar.
    """
    try:
        import yt_dlp  # noqa: PLC0415
    except ImportError as e:
        raise RuntimeError(
            "yt-dlp não instalado. Execute: pip install yt-dlp"
        ) from e

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_template = str(output_dir / "%(title).50s.%(ext)s")

    ydl_opts = {
        "outtmpl": output_template,
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/mp4",
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
    }

    logger.info(f"Baixando vídeo: {url}")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        downloaded = Path(filename)

    # Garante que o arquivo existe (yt-dlp pode mudar a extensão)
    if not downloaded.exists():
        for f in sorted(output_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if f.is_file() and f.suffix in {".mp4", ".webm", ".mkv", ".mov"}:
                downloaded = f
                break
        else:
            raise RuntimeError("Arquivo baixado não encontrado após o download.")

    logger.info(f"Download concluído: {downloaded.name} ({downloaded.stat().st_size // 1024} KB)")
    return downloaded
