"""
Legendas Karaokê — Timing Word-by-Word via Groq Whisper

Usa a API de transcrição da Groq (Whisper large-v3-turbo, gratuita)
para obter timestamps precisos de cada palavra do áudio gerado.

O resultado alimenta o video_editor.py para renderizar legendas no estilo
OpusClip/Captions.ai: janela de 6 palavras, palavra atual destacada em amarelo.

Fallback: se Groq não estiver disponível, distribui tempo uniformemente.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class WordTiming:
    word: str
    start: float   # segundos
    end: float     # segundos


def get_word_timings(audio_path: Path) -> list[WordTiming]:
    """
    Transcreve o áudio com Groq Whisper e retorna timing word-by-word.
    Fallback: distribui uniformemente se a API falhar.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if api_key:
        result = _groq_whisper(audio_path, api_key)
        if result:
            logger.info(f"[WhisperTiming] {len(result)} palavras com timestamp real")
            return result

    return _fallback_timing(audio_path)


def _groq_whisper(audio_path: Path, api_key: str) -> list[WordTiming] | None:
    """Chama Groq Whisper API com response_format=verbose_json para word timestamps."""
    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        with open(audio_path, "rb") as f:
            resp = client.audio.transcriptions.create(
                file=(audio_path.name, f),
                model="whisper-large-v3-turbo",
                response_format="verbose_json",
                timestamp_granularities=["word"],
                language="pt",
            )

        words_data = getattr(resp, "words", None) or []
        if not words_data:
            # Tenta extrair de segments
            segments = getattr(resp, "segments", []) or []
            for seg in segments:
                seg_words = getattr(seg, "words", []) or []
                words_data.extend(seg_words)

        if not words_data:
            logger.warning("[WhisperTiming] Groq não retornou word-level timestamps")
            return None

        timings = []
        for w in words_data:
            # A API Groq retorna cada palavra como DICT ({'word','start','end'}),
            # não como objeto. Aceita ambos os formatos.
            if isinstance(w, dict):
                word = str(w.get("word", "")).strip()
                start = float(w.get("start", 0.0))
                end = float(w.get("end", start + 0.2))
            else:
                word = str(getattr(w, "word", "")).strip()
                start = float(getattr(w, "start", 0.0))
                end = float(getattr(w, "end", start + 0.2))
            if word:
                timings.append(WordTiming(word=word, start=start, end=end))

        return timings if timings else None

    except Exception as exc:
        logger.warning(f"[WhisperTiming] Groq Whisper falhou: {exc}")
        return None


def _fallback_timing(audio_path: Path) -> list[WordTiming]:
    """
    Estima timing distribuindo uniformemente pelas palavras do nome do arquivo.
    Funciona sem API: lê duração do MP3 via ffprobe e distribui linearmente.
    """
    duration = _get_duration(audio_path)
    # Não temos o texto aqui — retorna lista vazia para sinalizar "sem timing"
    return []


def _get_duration(audio_path: Path) -> float:
    """Obtém duração do áudio via ffprobe."""
    import subprocess, json
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", str(audio_path)],
            capture_output=True, text=True, timeout=10,
        )
        data = json.loads(r.stdout)
        for s in data.get("streams", []):
            d = s.get("duration")
            if d:
                return float(d)
    except Exception:
        pass
    return 30.0


def build_phrase_blocks(
    word_timings: list[WordTiming],
    max_words: int = 5,
    max_chars: int = 42,
    max_gap: float = 0.7,
) -> list[dict]:
    """
    Agrupa palavras em BLOCOS DE FRASE legíveis (não palavras isoladas).

    Quebra um bloco quando:
      - a palavra atual termina em pontuação forte (. ! ? : ;) e o bloco tem >=2 palavras
      - atinge ``max_words`` palavras ou ``max_chars`` caracteres
      - há um silêncio (gap) > ``max_gap`` segundos antes da próxima palavra (pausa)

    Retorna lista de dicts ``{"text", "start", "end"}`` com timing real.
    Os blocos são contíguos: o fim de cada bloco encosta no início do próximo,
    para a legenda nunca sumir da tela durante uma micro-pausa.
    """
    if not word_timings:
        return []

    blocks: list[dict] = []
    cur: list[WordTiming] = []

    def _flush():
        if not cur:
            return
        text = " ".join(w.word for w in cur).strip()
        blocks.append({"text": text, "start": cur[0].start, "end": cur[-1].end})

    for i, wt in enumerate(word_timings):
        cur.append(wt)
        cur_text = " ".join(w.word for w in cur)
        ends_strong = wt.word.rstrip()[-1:] in ".!?:;" if wt.word.strip() else False
        gap_next = (
            word_timings[i + 1].start - wt.end if i + 1 < len(word_timings) else 0.0
        )

        if (
            (ends_strong and len(cur) >= 2)
            or len(cur) >= max_words
            or len(cur_text) >= max_chars
            or gap_next > max_gap
        ):
            _flush()
            cur = []
    _flush()

    # Torna os blocos contíguos (preenche os silêncios com o bloco anterior)
    for j in range(len(blocks) - 1):
        blocks[j]["end"] = blocks[j + 1]["start"]
    if blocks:
        blocks[0]["start"] = 0.0
    return blocks


def build_karaoke_segments(
    word_timings: list[WordTiming],
    window: int = 5,
) -> list[dict]:
    """
    Converte word_timings em segmentos de exibição para o video_editor.
    Cada segmento mostra uma janela de `window` palavras com a atual destacada.

    Retorna lista de dicts:
      {
        "start": float,
        "end": float,
        "words": ["palavra1", "palavra2", ...],   # janela de exibição
        "highlight_idx": int,                      # índice da palavra atual
      }
    """
    if not word_timings:
        return []

    segments = []
    for i, wt in enumerate(word_timings):
        # Janela centrada na palavra atual
        half = window // 2
        win_start = max(0, i - half)
        win_end = min(len(word_timings), win_start + window)
        win_start = max(0, win_end - window)

        window_words = [w.word for w in word_timings[win_start:win_end]]
        highlight_idx = i - win_start

        segments.append({
            "start": wt.start,
            "end": wt.end,
            "words": window_words,
            "highlight_idx": highlight_idx,
            "text": " ".join(window_words),
        })

    return segments
