"""
Emotion Engine — analisa o texto e detecta a emoção dominante de cada frase.
Usa Groq (Llama 3.1) para compreensão contextual real, não regex.

Retorna um mapa de sentenças → parâmetros emocionais que alimentam o SSML Engine.
"""
import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent.parent.parent / ".env", override=False)
logger = logging.getLogger(__name__)

# ── Tipos de emoção suportados ────────────────────────────────────────────────
EMOTIONS = {
    "suspense":     {"rate": "-25%", "pitch": "-4Hz",  "volume": "+0dB",  "break_before": 600, "emphasis": "moderate"},
    "humor":        {"rate": "+12%", "pitch": "+6Hz",  "volume": "+2dB",  "break_before": 200, "emphasis": "none"},
    "urgency":      {"rate": "+18%", "pitch": "+8Hz",  "volume": "+4dB",  "break_before": 100, "emphasis": "strong"},
    "sadness":      {"rate": "-20%", "pitch": "-6Hz",  "volume": "-2dB",  "break_before": 400, "emphasis": "reduced"},
    "motivation":   {"rate": "+10%", "pitch": "+5Hz",  "volume": "+3dB",  "break_before": 150, "emphasis": "strong"},
    "commercial":   {"rate": "+5%",  "pitch": "+3Hz",  "volume": "+2dB",  "break_before": 200, "emphasis": "moderate"},
    "documentary":  {"rate": "-8%",  "pitch": "-2Hz",  "volume": "+0dB",  "break_before": 350, "emphasis": "reduced"},
    "irony":        {"rate": "-10%", "pitch": "+4Hz",  "volume": "+1dB",  "break_before": 300, "emphasis": "moderate"},
    "impact":       {"rate": "-15%", "pitch": "-3Hz",  "volume": "+5dB",  "break_before": 700, "emphasis": "strong"},
    "neutral":      {"rate": "+0%",  "pitch": "+0Hz",  "volume": "+0dB",  "break_before": 200, "emphasis": "none"},
    "punchline":    {"rate": "-8%",  "pitch": "+2Hz",  "volume": "+2dB",  "break_before": 750, "emphasis": "moderate"},
    "whisper":      {"rate": "-30%", "pitch": "-8Hz",  "volume": "-4dB",  "break_before": 500, "emphasis": "none"},
    "climax":       {"rate": "-20%", "pitch": "+4Hz",  "volume": "+6dB",  "break_before": 800, "emphasis": "strong"},
}


@dataclass
class SentenceEmotion:
    text: str
    emotion: str = "neutral"
    energy: float = 5.0        # 1-10
    is_punchline: bool = False
    is_hook: bool = False
    is_cta: bool = False
    key_words: list = field(default_factory=list)

    @property
    def params(self) -> dict:
        base = EMOTIONS.get(self.emotion, EMOTIONS["neutral"]).copy()
        # Ajusta intensidade pela energia (1-10 → ±50% do efeito)
        energy_factor = (self.energy - 5) / 10   # -0.5 a +0.5
        return base


def _split_sentences(text: str) -> list[str]:
    """Divide o texto em sentenças de forma inteligente."""
    sentences = re.split(r'(?<=[.!?…])\s+', text.strip())
    return [s.strip() for s in sentences if s.strip()]


def analyze_emotions(script: str, narrator_style: str = "neutral") -> list[SentenceEmotion]:
    """
    Analisa emoção de cada sentença usando Groq.
    Fallback para análise por palavras-chave se a API falhar.

    Args:
        script: Roteiro completo.
        narrator_style: Estilo do narrador para contextualizar a análise.

    Returns:
        Lista de SentenceEmotion com emoção, energia e metadados por sentença.
    """
    sentences = _split_sentences(script)
    if not sentences:
        return []

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return _fallback_analyze(sentences)

    try:
        return _groq_analyze(sentences, narrator_style, api_key)
    except Exception as e:
        logger.warning(f"Groq emotion analysis falhou, usando fallback: {e}")
        return _fallback_analyze(sentences)


def _groq_analyze(sentences: list[str], style: str, api_key: str) -> list[SentenceEmotion]:
    """Análise emocional via Groq — 1 chamada para o script inteiro."""
    from groq import Groq

    numbered = "\n".join(f"{i+1}. {s}" for i, s in enumerate(sentences))
    prompt = f"""Analise cada frase do roteiro abaixo e retorne um JSON.
Estilo do narrador: {style}

FRASES:
{numbered}

Retorne APENAS este JSON (array com um objeto por frase, na ordem):
[
  {{
    "emotion": "suspense|humor|urgency|sadness|motivation|commercial|documentary|irony|impact|neutral|punchline|whisper|climax",
    "energy": <1-10>,
    "is_punchline": <true|false>,
    "is_hook": <true|false>,
    "is_cta": <true|false>,
    "key_words": ["palavra1", "palavra2"]
  }}
]

Critérios:
- is_hook: true para a 1ª frase (abertura)
- is_cta: true para frases com ação (segue, curtiu, comenta, salva)
- is_punchline: true para desfecho de piada ou revelação dramática
- energy: 1=sussurro, 5=normal, 10=máxima intensidade"""

    client  = Groq(api_key=api_key)
    resp    = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=800, temperature=0.2,
    )
    raw   = resp.choices[0].message.content.strip()
    match = re.search(r'\[.*\]', raw, re.DOTALL)
    if not match:
        return _fallback_analyze(sentences)

    data = json.loads(match.group())
    result = []
    for i, item in enumerate(data):
        if i >= len(sentences):
            break
        se = SentenceEmotion(
            text=sentences[i],
            emotion=item.get("emotion", "neutral"),
            energy=float(item.get("energy", 5)),
            is_punchline=bool(item.get("is_punchline")),
            is_hook=bool(item.get("is_hook")),
            is_cta=bool(item.get("is_cta")),
            key_words=item.get("key_words", []),
        )
        result.append(se)

    logger.info(f"Emotion Engine: {len(result)} frases analisadas via Groq")
    return result


def _fallback_analyze(sentences: list[str]) -> list[SentenceEmotion]:
    """Análise por palavras-chave quando Groq não disponível."""
    _EMOTION_KEYWORDS = {
        "suspense":   ["segredo","escondido","mistério","ninguém sabe","cuidado","perigo"],
        "urgency":    ["agora","hoje","rápido","urgente","não perca","última chance"],
        "humor":      ["piada","engraçado","hahaha","kkk","não acredita","irônico"],
        "motivation": ["você pode","acredite","conquiste","transforme","nunca desista"],
        "impact":     ["chocante","inacreditável","surpreendente","jamais","impossível"],
        "commercial": ["oferta","desconto","compre","grátis","exclusivo","promoção"],
    }
    result = []
    for i, sent in enumerate(sentences):
        lower    = sent.lower()
        emotion  = "neutral"
        energy   = 5.0
        for emo, kws in _EMOTION_KEYWORDS.items():
            if any(k in lower for k in kws):
                emotion = emo
                energy  = 7.0
                break
        result.append(SentenceEmotion(
            text=sent, emotion=emotion, energy=energy,
            is_hook=(i == 0), is_cta=(i == len(sentences) - 1),
        ))
    return result
