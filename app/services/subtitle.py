"""
Serviço de geração de legendas no formato SRT.
Converte o roteiro em arquivo de legenda com timestamps automaticamente.
"""
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


def _seconds_to_srt_time(seconds: float) -> str:
    """Converte segundos (float) para o formato SRT: HH:MM:SS,mmm."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def generate_srt(script: str, duration: int = 30) -> str:
    """
    Gera o conteúdo de um arquivo SRT de legendas a partir do roteiro.

    Divide o texto em frases por pontuação e distribui o tempo uniformemente.

    Args:
        script: Texto completo do roteiro.
        duration: Duração total do vídeo em segundos.

    Returns:
        String com o conteúdo SRT completo.
    """
    sentences = re.split(r"(?<=[.!?,;:])\s+", script.strip())
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        sentences = [script.strip()]

    time_per = duration / len(sentences)
    blocks = []

    for i, sentence in enumerate(sentences):
        start = _seconds_to_srt_time(i * time_per)
        end = _seconds_to_srt_time((i + 1) * time_per)
        blocks.append(f"{i + 1}\n{start} --> {end}\n{sentence}\n")

    srt_content = "\n".join(blocks)
    logger.debug(f"SRT gerado: {len(blocks)} entradas")
    return srt_content


def save_srt(script: str, output_path: Path, duration: int = 30) -> Path:
    """
    Salva o arquivo SRT no disco.

    O arquivo é salvo no mesmo local do vídeo, com extensão .srt.

    Args:
        script: Texto do roteiro.
        output_path: Caminho do arquivo de vídeo (usado como base do nome).
        duration: Duração total em segundos.

    Returns:
        Path do arquivo SRT salvo.
    """
    srt_content = generate_srt(script, duration)
    srt_path = Path(output_path).with_suffix(".srt")
    srt_path.write_text(srt_content, encoding="utf-8")
    logger.info(f"Legenda salva: {srt_path.name}")
    return srt_path
