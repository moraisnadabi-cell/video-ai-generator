"""
Legendas KARAOKÊ (.ass/libass) para o documentário — estilo CapCut/Reels.

Em vez do PNG estático por slot (trecho parado na tela por segundos), gera
eventos ASS palavra-a-palavra com o timing REAL do Whisper: o bloco de frase
fica na tela e a PALAVRA FALADA acende em âmbar, com um "pop" sutil na troca
de bloco. É queimada no mesmo passe único do slot (filtro `subtitles`) —
nenhum encode extra.

Fluxo: narração .mp3 → get_word_timings (Groq Whisper, word-level) →
_group_words (blocos de 3-5 palavras, contíguos) → build_slot_ass (eventos
do intervalo do slot, deslocados p/ o tempo local do slot).
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Cores ASS são &H AA BB GG RR (alpha 00 = opaco). Âmbar RGB(255,200,90) → BGR 5AC8FF.
_AMBER = r"&H5AC8FF&"
_WHITE = r"&HFFFFFF&"

_FONTS_DIR = Path(__file__).resolve().parents[2] / "static" / "fonts"

_HEADER = """\
[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Doc,Anton,66,&H00FFFFFF,&H00FFFFFF,&H00161616,&H7A000000,0,0,0,0,100,100,0.5,0,1,3,1.6,2,90,90,96,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

# Pop sutil só na ENTRADA de cada bloco (não a cada palavra, senão treme)
_POP = r"{\fad(70,0)\t(0,110,\fscx105\fscy105)\t(110,220,\fscx100\fscy100)}"


def _ts(seconds: float) -> str:
    """Timestamp ASS H:MM:SS.cc."""
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _clean(word: str) -> str:
    """Remove chars que quebrariam o parser ASS ({} viram tags)."""
    return word.replace("{", "").replace("}", "").replace("\n", " ").strip()


def _group_words(words: list, max_words: int = 5, max_chars: int = 38,
                 max_gap: float = 0.7) -> list[list]:
    """
    Agrupa WordTiming em blocos de frase legíveis (mesmas regras do
    build_phrase_blocks, mas preservando os timings POR PALAVRA do bloco).
    """
    blocks: list[list] = []
    cur: list = []
    for i, wt in enumerate(words):
        cur.append(wt)
        text = " ".join(w.word for w in cur)
        strong = wt.word.rstrip()[-1:] in ".!?:;" if wt.word.strip() else False
        gap_next = words[i + 1].start - wt.end if i + 1 < len(words) else 0.0
        if (strong and len(cur) >= 2) or len(cur) >= max_words \
                or len(text) >= max_chars or gap_next > max_gap:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


def _block_events(blocks: list[list]) -> list[dict]:
    """
    Converte blocos em eventos CONTÍGUOS (1 evento por palavra falada, sem
    buracos — a legenda nunca pisca entre palavras):
      {start, end, text, new_block}
    O texto é o bloco inteiro com a palavra ativa colorida de âmbar.
    """
    events: list[dict] = []
    for b, blk in enumerate(blocks):
        # Estende até o próximo bloco (sem piscar), mas no máx. +0.6s após a
        # última palavra — em pausa longa a legenda SAI (não fica pendurada).
        nxt = blocks[b + 1][0].start if b + 1 < len(blocks) else blk[-1].end
        block_end = min(nxt, blk[-1].end + 0.6)
        for k, wt in enumerate(blk):
            start = blk[0].start if k == 0 else blk[k].start
            end = blk[k + 1].start if k + 1 < len(blk) else block_end
            if end <= start:
                end = start + 0.05
            parts = []
            for j, w in enumerate(blk):
                word = _clean(w.word)
                if j == k:
                    parts.append(rf"{{\c{_AMBER}}}{word}{{\c{_WHITE}}}")
                else:
                    parts.append(word)
            events.append({
                "start": start, "end": end,
                "text": " ".join(parts), "new_block": k == 0,
            })
    return events


def build_slot_ass(
    words: list, t0: float, t1: float, out_path: Path, min_start: float = 0.0,
) -> Path | None:
    """
    Gera o .ass do INTERVALO [t0, t1) da narração, com tempos locais do slot
    (deslocados de -t0). `min_start` segura a legenda no começo do slot (ex.:
    enquanto o cartão de título está na tela). None se não há evento no range.
    """
    events = [e for e in _block_events(_group_words(words))
              if e["end"] > t0 and e["start"] < t1]
    lines = []
    for e in events:
        start = max(e["start"], t0) - t0
        end = min(e["end"], t1) - t0
        if min_start > 0:
            if end <= min_start:
                continue
            start = max(start, min_start)
        if end - start < 0.04:
            continue
        pop = _POP if e["new_block"] else ""
        lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Doc,,0,0,0,,{pop}{e['text']}")
    if not lines:
        return None
    out_path.write_text(_HEADER + "\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def subtitles_filter(ass_path: Path) -> str:
    """Trecho de filtro ffmpeg que queima o .ass (com escape de ':' do Windows)."""
    esc = ass_path.resolve().as_posix().replace(":", r"\:")
    fonts = _FONTS_DIR.as_posix().replace(":", r"\:")
    return f"subtitles=filename='{esc}':fontsdir='{fonts}'"
