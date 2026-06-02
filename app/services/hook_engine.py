"""
Hook Engine — Otimizador de CTR para o primeiro frame

O algoritmo do YouTube Shorts e TikTok decide em 1-2 segundos
se vai distribuir o vídeo. Este módulo:

1. Analisa o roteiro via Groq e extrai o gancho mais forte
2. Gera um "hook frame" visual otimizado para aparecer no thumbnail
3. Garante que o primeiro segmento de legenda seja o gancho

Baseado na pesquisa de mercado: vídeos com hook visual nos primeiros 2s
têm CTR 2-4x maior em Shorts/TikTok (2026).
"""
from __future__ import annotations

import json
import logging
import os
import re

logger = logging.getLogger(__name__)

_HOOK_PROMPT = """\
Você é um especialista em CTR e algoritmos do YouTube Shorts e TikTok em 2026.

Roteiro:
{script}

Tema: {topic}
Nicho: {niche}

Analise o roteiro e retorne um JSON com:
- hook_text: a frase mais impactante do roteiro para usar como gancho visual (máximo 8 palavras, MAIÚSCULAS)
- hook_type: "pergunta" | "numero" | "afirmacao_chocante" | "curiosidade" | "promessa"
- thumbnail_text: texto para o thumbnail (máximo 5 palavras, impactante)
- first_frame_emotion: emoção dominante do primeiro frame (surprised | curious | shocked | motivated | informed)
- color_grade: preset de cor ideal (warm | cinematic | dark)
- music_mood: mood da trilha sonora (energetic | calm | dramatic | inspiring | neutral)
- seo_title: título otimizado para SEO (máximo 60 chars, em português)
- hashtags: lista de 5 hashtags relevantes (sem #)

Responda SOMENTE com JSON válido, sem markdown."""


class HookEngine:
    """
    Analisa o roteiro e extrai parâmetros de produção otimizados para CTR.
    """

    def analyze(
        self,
        script: str,
        topic: str = "",
        niche: str = "geral",
    ) -> dict:
        """
        Retorna dict com hook_text, color_grade, music_mood, seo_title, hashtags, etc.
        Usa Groq; fallback heurístico se API indisponível.
        """
        api_key = os.getenv("GROQ_API_KEY")
        if api_key:
            result = self._groq_analyze(script, topic, niche, api_key)
            if result:
                logger.info(f"[HookEngine] hook='{result.get('hook_text', '')[:40]}' grade={result.get('color_grade')}")
                return result

        return self._heuristic(script, topic)

    def _groq_analyze(self, script: str, topic: str, niche: str, api_key: str) -> dict | None:
        try:
            from groq import Groq
            prompt = _HOOK_PROMPT.format(
                script=script[:1500],
                topic=topic,
                niche=niche,
            )
            client = Groq(api_key=api_key)
            resp = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=400,
                temperature=0.3,
            )
            raw = resp.choices[0].message.content.strip()
            # Extrai JSON mesmo se tiver texto extra
            m = re.search(r'\{.*\}', raw, re.DOTALL)
            if not m:
                return None
            return json.loads(m.group())
        except Exception as exc:
            logger.debug(f"[HookEngine] Groq falhou: {exc}")
            return None

    def _heuristic(self, script: str, topic: str) -> dict:
        """Extrai gancho heuristicamente sem API."""
        sentences = re.split(r'[.!?]', script)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 10]

        # Prefere frases com números ou perguntas
        hook = next(
            (s for s in sentences if any(c.isdigit() for c in s) or s.endswith("?")),
            sentences[0] if sentences else topic,
        )

        # Detecta niche → color grade
        topic_lower = topic.lower()
        if any(w in topic_lower for w in ("crime", "dark", "misterio", "assust")):
            grade, mood = "dark", "dramatic"
        elif any(w in topic_lower for w in ("dinheiro", "invest", "lucro", "renda")):
            grade, mood = "warm", "energetic"
        elif any(w in topic_lower for w in ("motiv", "sucesso", "foco")):
            grade, mood = "warm", "inspiring"
        else:
            grade, mood = "warm", "neutral"

        words = hook.upper().split()
        hook_short = " ".join(words[:8])
        thumbnail_short = " ".join(words[:5])

        return {
            "hook_text": hook_short,
            "hook_type": "afirmacao_chocante",
            "thumbnail_text": thumbnail_short,
            "first_frame_emotion": "surprised",
            "color_grade": grade,
            "music_mood": mood,
            "seo_title": f"{topic[:55]}",
            "hashtags": ["shorts", "viral", topic.split()[0].lower() if topic else "ia", "reels", "dicas"],
        }
