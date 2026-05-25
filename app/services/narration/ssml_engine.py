"""
SSML Engine — transforma lista de SentenceEmotion em SSML completo e cinético.

Aplica:
  - prosody (rate, pitch, volume) por emoção
  - breaks (pausas naturais + dramáticas)
  - emphasis nas palavras-chave
  - micro-variações humanas
  - padrões específicos por perfil de narrador
"""
import html
import logging
import random
from typing import Optional

from app.services.narration.emotion_engine import SentenceEmotion, EMOTIONS

logger = logging.getLogger(__name__)


class SSMLEngine:
    """Gera SSML cinematográfico a partir de análise emocional."""

    def __init__(self, voice_name: str, narrator_profile: dict):
        self.voice   = voice_name
        self.profile = narrator_profile   # dict do narrator_profiles.py

    # ── API pública ────────────────────────────────────────────────────────────

    def build(self, emotions: list[SentenceEmotion]) -> str:
        """
        Constrói o SSML completo para o roteiro.
        Retorna string SSML pronta para o edge-tts.
        """
        inner = self._build_body(emotions)
        return (
            f'<speak version="1.0" '
            f'xmlns="http://www.w3.org/2001/10/synthesis" '
            f'xmlns:mstts="https://www.w3.org/2001/mstts" '
            f'xml:lang="pt-BR">'
            f'<voice name="{self.voice}">'
            f'{inner}'
            f'</voice></speak>'
        )

    # ── Internos ───────────────────────────────────────────────────────────────

    def _build_body(self, emotions: list[SentenceEmotion]) -> str:
        parts = []
        prev_emotion = "neutral"

        for i, se in enumerate(emotions):
            params    = EMOTIONS.get(se.emotion, EMOTIONS["neutral"])
            p_profile = self.profile

            # Mescla params da emoção com offset do perfil de narrador
            rate   = self._merge_rate(params["rate"],   p_profile.get("rate_offset",   "+0%"))
            pitch  = self._merge_pitch(params["pitch"],  p_profile.get("pitch_offset",  "+0Hz"))
            volume = params["volume"]

            # Pausa antes da sentença
            break_ms = self._calc_break(se, prev_emotion, p_profile)
            if break_ms > 0:
                parts.append(f'<break time="{break_ms}ms"/>')

            # Respiração sintética no hook ou após pausa longa
            if se.is_hook or break_ms > 500:
                breath_ms = p_profile.get("breath_ms", 0)
                if breath_ms:
                    parts.append(f'<break time="{breath_ms}ms"/>')

            # Abre prosody
            prosody_open = f'<prosody rate="{rate}" pitch="{pitch}" volume="{volume}">'
            parts.append(prosody_open)

            # Conteúdo da sentença com ênfases
            content = self._apply_emphasis(se)
            parts.append(content)

            parts.append('</prosody>')

            # Micro-pausa após sentença para naturalidade
            micro = p_profile.get("micro_pause_ms", 80)
            if micro and i < len(emotions) - 1:
                jitter = random.randint(-30, 30)
                parts.append(f'<break time="{max(0, micro + jitter)}ms"/>')

            prev_emotion = se.emotion

        return "".join(parts)

    def _apply_emphasis(self, se: SentenceEmotion) -> str:
        """Adiciona tags <emphasis> nas palavras-chave."""
        text = html.escape(se.text)
        if not se.key_words:
            return text
        level = EMOTIONS.get(se.emotion, {}).get("emphasis", "none")
        if level == "none":
            return text
        for kw in se.key_words:
            safe_kw = html.escape(kw)
            text = text.replace(safe_kw, f'<emphasis level="{level}">{safe_kw}</emphasis>', 1)
        return text

    def _calc_break(self, se: SentenceEmotion, prev_emotion: str, profile: dict) -> int:
        """Calcula pausa antes da sentença em ms."""
        base = EMOTIONS.get(se.emotion, EMOTIONS["neutral"])["break_before"]

        # Hook sempre tem pausa maior para criar expectativa
        if se.is_hook:
            return 0   # sem pausa antes do início

        # Punchline: pausa dramaticamente maior
        if se.is_punchline:
            return max(base, profile.get("punchline_break_ms", 700))

        # CTA: pausa média para separar
        if se.is_cta:
            return max(base, 400)

        # Mudança de emoção: pausa de transição
        if prev_emotion != se.emotion and se.emotion not in ("neutral",):
            return min(base + 200, 900)

        # Jitter para naturalidade (±15%)
        jitter = random.randint(-int(base * 0.15), int(base * 0.15))
        return max(0, base + jitter)

    @staticmethod
    def _merge_rate(emotion_rate: str, profile_offset: str) -> str:
        """Soma dois rates percentuais: '+10%' + '-5%' = '+5%'."""
        try:
            a = float(emotion_rate.replace('%', ''))
            b = float(profile_offset.replace('%', '').replace('+', ''))
            total = a + b
            return f"{total:+.0f}%"
        except Exception:
            return emotion_rate

    @staticmethod
    def _merge_pitch(emotion_pitch: str, profile_offset: str) -> str:
        """Soma dois pitches em Hz."""
        try:
            a = float(emotion_pitch.replace('Hz', ''))
            b = float(profile_offset.replace('Hz', '').replace('+', ''))
            total = a + b
            return f"{total:+.0f}Hz"
        except Exception:
            return emotion_pitch
