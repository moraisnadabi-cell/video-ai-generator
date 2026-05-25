"""
Prompt Optimizer.

Dynamically modifies AI generation prompts by injecting adaptive directives
derived from the channel's learning history.  All functions are pure — no DB access.

Injection points in the existing ai_script.py prompts:
  • HOOK DIRECTIVE      — injected into the "Comece com..." rule section
  • PACING DIRECTIVE    — injected after tone/style rules
  • CTA DIRECTIVE       — replaces or augments the CTA rule
  • STRUCTURE NOTE      — added after the rules block, before "ROTEIRO:"

Version tracking: a short hash of the active directives is included so
consumers can detect when the prompt profile changes.
"""
from __future__ import annotations
import hashlib
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Hook directives ───────────────────────────────────────────────────────────

_HOOK_DIRECTIVES: Dict[str, str] = {
    "curiosity": (
        "GANCHO OBRIGATÓRIO: Abra com uma lacuna de curiosidade — revele algo surpreendente "
        "e deixe a resposta completa para o meio do vídeo. Crie tensão imediata."
    ),
    "question": (
        "GANCHO OBRIGATÓRIO: Comece com uma pergunta direta e provocativa que o espectador "
        "seja forçado a responder mentalmente. A resposta deve aparecer ao longo do vídeo."
    ),
    "urgency": (
        "GANCHO OBRIGATÓRIO: Use linguagem de urgência imediata nas primeiras 2 frases — "
        "o espectador precisa assistir AGORA ou vai perder algo importante."
    ),
    "emotional": (
        "GANCHO OBRIGATÓRIO: Abra com uma afirmação emocional poderosa ou micro-história "
        "de 1-2 frases que crie conexão imediata. Nada de introduções — vai direto à emoção."
    ),
    "story": (
        "GANCHO OBRIGATÓRIO: Inicie no meio da ação — 'Eu estava prestes a...' ou "
        "'Naquele momento eu percebi...' — sem contexto, sem apresentação, puro storytelling."
    ),
    "number": (
        "GANCHO OBRIGATÓRIO: Comece com um número específico e impactante: "
        "'X coisas que você não sabia sobre...' ou 'Em X segundos você vai entender...' — "
        "números criam expectativa e reduzem abandono."
    ),
    "educational": (
        "GANCHO OBRIGATÓRIO: Abra com um fato contraintuitivo ou dado surpreendente "
        "que desafie o conhecimento do espectador imediatamente."
    ),
    "challenge": (
        "GANCHO OBRIGATÓRIO: Crie antecipação com um desafio ou experimento: "
        "o espectador quer ver o resultado. Inicie com a provocação, não com a explicação."
    ),
}

# ── Pacing directives ─────────────────────────────────────────────────────────

_PACING_DIRECTIVES: Dict[str, str] = {
    "fast": (
        "RITMO OBRIGATÓRIO: Frases CURTAS — máximo 10 palavras cada. "
        "Alta energia, sem pausas desnecessárias. Cada frase entrega valor ou impacto imediato."
    ),
    "medium": (
        "RITMO: Alterne entre frases curtas (impacto) e médias (contexto). "
        "Ritmo natural de fala — nem muito denso nem vazio."
    ),
    "slow": (
        "RITMO: Use frases médias com momentos de respiração narrativa. "
        "Construa o argumento progressivamente — sem pressa, mas sem divagação."
    ),
}

# ── CTA directives ────────────────────────────────────────────────────────────

_CTA_DIRECTIVES: Dict[str, str] = {
    "early":     "POSIÇÃO DO CTA: Insira o call-to-action aos 60–65% do roteiro — antes da seção final.",
    "mid":       "POSIÇÃO DO CTA: Insira o call-to-action aos 70–75% do roteiro — no pico de engajamento.",
    "late":      "POSIÇÃO DO CTA: Insira o call-to-action aos 80–85% do roteiro — perto do final.",
    "very_late": "POSIÇÃO DO CTA: Insira o call-to-action nas últimas 2–3 frases do roteiro.",
}

_CTA_WORDING_DIRECTIVES: Dict[str, str] = {
    "reveal-teaser":  "CTA estilo REVELAÇÃO: 'Segue para descobrir a continuação' ou 'Ativa o sino para não perder o próximo.'",
    "action-now":     "CTA estilo URGÊNCIA: 'Comenta AGORA com uma palavra' ou 'Salva antes que suma.'",
    "community":      "CTA estilo COMUNIDADE: 'Compartilha com quem precisa ouvir isso' ou 'Marca alguém que precisa ver.'",
    "opinion":        "CTA estilo OPINIÃO: 'Comenta o que você acha' ou 'Você concorda? Me conta nos comentários.'",
    "empathy":        "CTA estilo EMPATIA: 'Salva para quando precisar' ou 'Manda para quem está passando por isso.'",
    "value":          "CTA estilo VALOR: 'Salva essa dica' ou 'Bookmark para usar depois.'",
    "list-save":      "CTA estilo LISTA: 'Salva essa lista completa' ou 'Print antes de rolar o feed.'",
    "participation":  "CTA estilo PARTICIPAÇÃO: 'Tenta aí e me conta o resultado' ou 'Aceita o desafio?'",
    "generic":        "CTA clara e direta pedindo seguir o canal ou curtir o vídeo.",
}

# ── Emotional intensity directives ────────────────────────────────────────────

_INTENSITY_DIRECTIVES: Dict[str, str] = {
    "high":   "INTENSIDADE EMOCIONAL: Use linguagem forte, palavras de impacto, adjetivos poderosos. Cada frase deve criar reação.",
    "medium": "INTENSIDADE EMOCIONAL: Tom envolvente mas equilibrado — informativo com momentos de emoção.",
    "low":    "INTENSIDADE EMOCIONAL: Tom calmo e informativo — fatos e valor, sem hipérbole.",
}


# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class OptimizedPrompt:
    base_prompt:      str
    adaptive_suffix:  str           # the injected adaptive block
    full_prompt:      str           # base_prompt + adaptive_suffix
    modifiers_applied: List[str]    # which directives were injected
    version_hash:     str           # short hash for change detection

    def to_dict(self) -> Dict[str, Any]:
        return {
            "modifiers_applied": self.modifiers_applied,
            "version_hash":      self.version_hash,
        }


# ── Core optimizer ────────────────────────────────────────────────────────────

def optimize(
    base_prompt: str,
    hook_style: str,
    hook_confidence: float,
    pacing_style: str,
    cta_timing_label: str,
    cta_wording_style: str,
    emotional_intensity: str,
    extra_context: Optional[str] = None,
) -> OptimizedPrompt:
    """
    Inject adaptive directives into an existing generation prompt.

    The injection is added as a structured block appended to the rules
    section, just before the "ROTEIRO:" label.  This preserves compatibility
    with all existing style branches in ai_script.py.

    hook_confidence: only inject hook directive if confidence >= 0.40
    """
    directives: List[str] = []
    applied: List[str] = []

    # Hook directive (gated by confidence)
    if hook_confidence >= 0.40 and hook_style in _HOOK_DIRECTIVES:
        directives.append(_HOOK_DIRECTIVES[hook_style])
        applied.append(f"hook:{hook_style}(conf={hook_confidence:.2f})")

    # Pacing directive
    if pacing_style in _PACING_DIRECTIVES:
        directives.append(_PACING_DIRECTIVES[pacing_style])
        applied.append(f"pacing:{pacing_style}")

    # CTA position + wording
    if cta_timing_label in _CTA_DIRECTIVES:
        directives.append(_CTA_DIRECTIVES[cta_timing_label])
        applied.append(f"cta_timing:{cta_timing_label}")
    if cta_wording_style in _CTA_WORDING_DIRECTIVES:
        directives.append(_CTA_WORDING_DIRECTIVES[cta_wording_style])
        applied.append(f"cta_wording:{cta_wording_style}")

    # Emotional intensity
    if emotional_intensity in _INTENSITY_DIRECTIVES:
        directives.append(_INTENSITY_DIRECTIVES[emotional_intensity])
        applied.append(f"intensity:{emotional_intensity}")

    if extra_context:
        directives.append(f"CONTEXTO DO CANAL: {extra_context}")
        applied.append("extra_context")

    if not directives:
        return OptimizedPrompt(
            base_prompt=base_prompt,
            adaptive_suffix="",
            full_prompt=base_prompt,
            modifiers_applied=[],
            version_hash="baseline",
        )

    suffix_lines = [
        "\n--- OTIMIZAÇÃO ADAPTATIVA (baseada em dados históricos do canal) ---",
    ] + directives + ["---"]
    suffix = "\n".join(suffix_lines)

    # Inject before the final "ROTEIRO" label if it exists, else append
    injection_markers = ["ROTEIRO ENGRAÇADO:", "ROTEIRO CASUAL:", "ROTEIRO ÉPICO:",
                         "ROTEIRO SOMBRIO:", "ROTEIRO:"]
    full_prompt = base_prompt
    for marker in injection_markers:
        if marker in full_prompt:
            full_prompt = full_prompt.replace(marker, suffix + "\n\n" + marker, 1)
            break
    else:
        full_prompt = base_prompt + "\n" + suffix

    version_hash = hashlib.md5(suffix.encode()).hexdigest()[:8]

    logger.info(
        "[PromptOptimizer] applied=%d modifiers hash=%s",
        len(applied), version_hash,
    )

    return OptimizedPrompt(
        base_prompt=base_prompt,
        adaptive_suffix=suffix,
        full_prompt=full_prompt,
        modifiers_applied=applied,
        version_hash=version_hash,
    )
