"""
Retention Optimizer — estrutura viral do roteiro (hook, open loop, CTA).

Duas frentes:

1. ``retention_directives()`` — bloco de regras injetado no prompt do Groq para
   que as 3 variantes JÁ nasçam com hook nos 3s, open loop, ritmo curto e CTA
   contextual. É a frente de maior alavancagem (o usuário aprova o resultado).

2. ``enforce_structure()`` — rede de segurança DETERMINÍSTICA pós-geração: se a
   IA ignorar as regras, garante um hook forte no início e troca CTA fraco
   ("link na descrição") por um contextual ao tema. Sem API, fail-safe.

Os "pattern interrupts" visuais (a cada 2-4s) já são entregues pelo Motion
Engine (corte/movimento por cena) + blocos de legenda — ver [[motion_engine]].
"""
from __future__ import annotations

import logging
import random
import re

logger = logging.getLogger(__name__)

# ── Pools por categoria (espelham os exemplos do brief) ────────────────────────
_HOOKS = {
    "dinheiro": [
        "Você está perdendo dinheiro sem perceber.",
        "90 por cento das pessoas fazem isso errado.",
        "Ninguém te conta como o dinheiro funciona de verdade.",
        "Pare de trabalhar à toa e veja isto.",
    ],
    "ia": [
        "90 por cento das pessoas usam Inteligência Artificial da forma errada.",
        "A Inteligência Artificial já está te substituindo, e você nem viu.",
        "Você está usando Inteligência Artificial errado.",
        "Isso que a Inteligência Artificial faz vai te assustar.",
    ],
    "geral": [
        "Pare de fazer isso agora.",
        "Ninguém te conta isso.",
        "Isso vai mudar a forma como você pensa.",
        "Você está fazendo isso errado a vida toda.",
        "Preste atenção nos próximos segundos.",
    ],
}

_OPEN_LOOPS = [
    "Fica até o final, porque o melhor vem no fim.",
    "No final eu te mostro o passo mais importante.",
    "Segura aí, porque a parte que ninguém fala vem agora.",
    "E tem um detalhe no fim que muda tudo.",
]

_CTAS = {
    "dinheiro": [
        "Comenta a palavra QUERO que eu te mando o passo a passo.",
        "Salva este vídeo para aplicar quando for colocar em prática.",
        "Segue o canal para aprender a transformar isso em renda.",
    ],
    "ia": [
        "Comenta IA que eu te mando mais ferramentas como essa.",
        "Salva este vídeo para não esquecer dessas ferramentas.",
        "Segue para dominar Inteligência Artificial antes dos outros.",
    ],
    "geral": [
        "Salva este vídeo para ver de novo depois.",
        "Comenta aqui embaixo o que você achou.",
        "Segue o canal para não perder os próximos.",
        "Quer aprender os outros métodos? Segue o canal.",
    ],
}

# Categorização por palavras-chave do tema/roteiro.
_KEYWORDS = {
    "dinheiro": (
        "dinheiro", "ganhar", "renda", "lucro", "vender", "faturar", "real",
        "reais", "salário", "rico", "investir", "afiliad", "ebook", "negócio",
        "monetiz", "vendas", "comissão",
    ),
    "ia": (
        "inteligência artificial", " ia ", "chatgpt", "automatiz", "ferramenta",
        "prompt", "tecnologia", "robô", "algoritmo", "gpt",
    ),
}

# CTAs fracos que devem ser substituídos.
_WEAK_CTA_RE = re.compile(
    r"(link\s+na\s+(bio|descri\w*)|acesse?\s+o\s+link|clique?\s+no\s+link|"
    r"link\s+abaixo|na\s+descri\w+\s+abaixo)",
    re.IGNORECASE,
)

# Palavras que indicam que uma frase JÁ é um CTA.
_CTA_WORDS = (
    "segue", "siga", "salva", "salve", "comenta", "comente", "curte", "curta",
    "compartilha", "inscreva", "se inscreve", "ativa o sininho",
)

# Verbos imperativos que indicam um hook no início.
_HOOK_IMPERATIVES = (
    "pare", "para", "descubra", "veja", "saiba", "imagine", "esqueça", "esquece",
    "preste atenção", "olha", "escuta", "atenção", "cuidado", "nunca", "pense",
)


def _category(text: str) -> str:
    low = f" {text.lower()} "
    for cat, kws in _KEYWORDS.items():
        if any(k in low for k in kws):
            return cat
    return "geral"


def pick_hook(topic: str = "") -> str:
    return random.choice(_HOOKS.get(_category(topic), _HOOKS["geral"]))


def pick_open_loop() -> str:
    return random.choice(_OPEN_LOOPS)


def pick_cta(topic: str = "") -> str:
    return random.choice(_CTAS.get(_category(topic), _CTAS["geral"]))


# ── Frente 1: regras para o prompt do Groq ─────────────────────────────────────

def retention_directives(topic: str = "", style: str = "viral") -> str:
    """Bloco de regras de retenção para injetar no prompt de geração."""
    cta_ex = pick_cta(topic)
    hook_ex = pick_hook(topic)
    return (
        "\nESTRUTURA DE RETENÇÃO OBRIGATÓRIA (siga à risca):\n"
        "- HOOK (primeiros 3 segundos): a PRIMEIRA frase deve ter no máximo 8 "
        f"palavras e causar choque, curiosidade ou urgência. Ex.: \"{hook_ex}\"\n"
        "- OPEN LOOP: ainda nas 2 primeiras frases, prometa algo para o final "
        "(ex.: \"fica até o fim que o melhor vem depois\").\n"
        "- RITMO: use frases CURTAS, de 8 a 14 palavras, uma ideia por frase. "
        "Nada de frases longas e corridas.\n"
        "- PATTERN INTERRUPT: mude de ângulo a cada 2-3 frases para não cansar.\n"
        "- CTA CONTEXTUAL no final: peça uma ação específica ligada ao tema "
        f"(ex.: \"{cta_ex}\"). NUNCA use \"link na descrição\" ou \"acesse o link\".\n"
    )


# ── Frente 2: rede de segurança determinística ─────────────────────────────────

def _split_sentences(text: str) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+", text.replace("\n", " ").strip())
    return [s.strip() for s in raw if s.strip()]


def _looks_like_hook(sentence: str) -> bool:
    s = sentence.strip()
    if not s:
        return False
    words = s.split()
    low = s.lower()
    if s.endswith("?"):                      # pergunta
        return True
    if any(low.startswith(v) for v in _HOOK_IMPERATIVES):
        return True
    if re.search(r"\b\d{1,3}\b", s) and len(words) <= 14:   # número + claim curto
        return True
    if len(words) <= 8:                      # frase curta e direta
        return True
    return False


def _has_cta(sentences: list[str]) -> bool:
    tail = " ".join(sentences[-2:]).lower()
    return any(w in tail for w in _CTA_WORDS)


def enforce_structure(script: str, topic: str = "") -> str:
    """
    Garante hook forte no início e CTA contextual no fim, de forma conservadora:
    só altera quando o roteiro claramente carece da estrutura.
    """
    try:
        text = (script or "").strip()
        if not text:
            return script
        sentences = _split_sentences(text)
        if not sentences:
            return script

        changed = []

        # ── Hook: só prepende se a 1ª frase claramente NÃO é hook ──────────
        if not _looks_like_hook(sentences[0]):
            sentences.insert(0, pick_hook(topic))
            changed.append("hook")

        # ── CTA: troca CTA fraco; ou acrescenta se não houver nenhum ───────
        if _WEAK_CTA_RE.search(" ".join(sentences[-2:])):
            # Remove a(s) frase(s) finais com CTA fraco e põe um contextual
            while sentences and _WEAK_CTA_RE.search(sentences[-1]):
                sentences.pop()
            sentences.append(pick_cta(topic))
            changed.append("cta_fraco_trocado")
        elif not _has_cta(sentences):
            sentences.append(pick_cta(topic))
            changed.append("cta_adicionado")

        if not changed:
            return script

        result = " ".join(sentences).strip()
        logger.info("[RetentionOptimizer] ajustes=%s", changed)
        return result

    except Exception as exc:   # noqa: BLE001 — fail-safe
        logger.warning("[RetentionOptimizer] falhou (%s) — roteiro original", exc)
        return script
