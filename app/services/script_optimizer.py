"""
Script Optimizer — pré-processamento de roteiro antes do TTS e das legendas.

Objetivo: elevar a naturalidade da narração sem trocar o motor de voz.
A maior parte da "voz artificial" (tropeços, ritmo mecânico, pausas erradas)
vem de TEXTO mal preparado, não do modelo. Este módulo resolve isso na origem.

Produz DOIS textos a partir do roteiro cru:

  - ``spoken``  → enviado ao TTS. Abreviações expandidas, números por extenso
                  quando ajuda a leitura, pausas naturais inseridas (reticências
                  e vírgulas), frases longas quebradas. É o que melhora a prosódia.

  - ``caption`` → usado nas legendas e no SRT. Mesma expansão (para casar com o
                  áudio), mas sem os marcadores de pausa, limpo e legível.

Sem dependências externas (apenas stdlib ``re``) — seguro para rodar no Railway.
Falha de forma graciosa: qualquer exceção retorna o texto original intacto.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Faixa recomendada de palavras por sentença para leitura natural em Shorts.
_MIN_WORDS_SENTENCE = 12
_MAX_WORDS_SENTENCE = 18

# ── Expansões: sigla/símbolo → forma falada ────────────────────────────────────
# Aplicadas com fronteira de palavra (\b) para não quebrar palavras maiores.
_ABBREVIATIONS: dict[str, str] = {
    "IA": "Inteligência Artificial",
    "I.A": "Inteligência Artificial",
    "A.I": "Inteligência Artificial",
    "AI": "Inteligência Artificial",
    "CEO": "Cê É Ó",
    "CTA": "chamada para ação",
    "SEO": "Ésse É Ó",
    "API": "A P I",
    "URL": "U R L",
    "PDF": "P D É Éfe",
    "FAQ": "perguntas frequentes",
    "DIY": "faça você mesmo",
    "ROI": "retorno sobre investimento",
    "ML": "aprendizado de máquina",
    "B2B": "empresa para empresa",
    "vc": "você",
    "vcs": "vocês",
    "pq": "porque",
    "tb": "também",
    "tbm": "também",
    "q": "que",
    "td": "tudo",
    "blz": "beleza",
    "obg": "obrigado",
    "msg": "mensagem",
    "app": "aplicativo",
    "apps": "aplicativos",
}

# ── Símbolos que viram palavra falada ──────────────────────────────────────────
# Aplicados via regex específicos para tratar o número adjacente corretamente.
_SYMBOL_WORDS = {
    "%": "por cento",
    "&": "e",
    "@": "arroba",
    "+": "mais",
    "=": "igual a",
    "º": "graus",
    "°": "graus",
}

# Emojis e símbolos decorativos que atrapalham a leitura do TTS.
# Faixas Unicode comuns de emoji + dingbats + símbolos diversos.
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"   # símbolos & pictogramas, emoticons, transporte, suplementares
    "\U00002600-\U000027BF"   # símbolos diversos + dingbats
    "\U0001F1E6-\U0001F1FF"   # bandeiras regionais
    "\U00002190-\U000021FF"   # setas
    "\U00002B00-\U00002BFF"   # setas/símbolos extras
    "\U0000FE00-\U0000FE0F"   # seletores de variação
    "\U00002022\U000025AA\U000025CF\U00002714\U00002716"  # bullets/checks soltos
    "]+",
    flags=re.UNICODE,
)

# Caracteres "tipográficos" que o TTS lê mal → normaliza para ASCII falável.
_CHAR_NORMALIZE = {
    "“": '"', "”": '"', "„": '"', "‟": '"',
    "‘": "'", "’": "'", "‚": "'",
    "–": "-", "—": "-", "―": "-",
    "…": "...",
    " ": " ",   # nbsp
    "​": "",    # zero-width space
    "•": ",", "·": ",", "‣": ",", "▪": ",", "◦": ",",
    "*": "", "#": "", "_": " ", "`": "", "~": "",
    "→": " ", "←": " ", "↑": " ", "↓": " ",
    "|": ",", "/": " ou ", "\\": " ",
}

# Conectivos onde é natural inserir uma micro-pausa em frases longas.
_PAUSE_CONNECTORS = (
    "mas", "porém", "contudo", "entretanto", "no entanto",
    "porque", "pois", "então", "portanto", "logo",
    "e ainda", "além disso", "ou seja", "isto é", "por isso",
    "agora", "depois", "antes", "enquanto", "quando",
)


@dataclass
class OptimizedScript:
    """Resultado do otimizador. ``spoken`` vai ao TTS; ``caption`` às legendas."""
    spoken: str
    caption: str
    sentences: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


# ── Etapa 1: Limpeza ───────────────────────────────────────────────────────────

def clean(text: str) -> str:
    """Remove emojis, normaliza caracteres tipográficos e colapsa repetições."""
    if not text:
        return ""

    # Normaliza aspas/travessões/bullets para ASCII falável
    for src, dst in _CHAR_NORMALIZE.items():
        text = text.replace(src, dst)

    # Remove emojis e pictogramas
    text = _EMOJI_RE.sub(" ", text)

    # Remove qualquer caractere de controle remanescente
    text = "".join(ch for ch in text if ch == "\n" or ch == "\t" or ord(ch) >= 32)

    # Colapsa pontuação repetida exagerada: "!!!" → "!", "???" → "?", "----" → ""
    text = re.sub(r"!{2,}", "!", text)
    text = re.sub(r"\?{2,}", "?", text)
    text = re.sub(r"-{2,}", " ", text)
    text = re.sub(r"\.{4,}", "...", text)   # preserva reticências, mata exageros

    # Colapsa letras repetidas para imitar fala ("muitooooo" → "muito")
    text = re.sub(r"(.)\1{2,}", r"\1\1", text)

    # Colapsa espaços em branco
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


# ── Etapa 2: Expansão ──────────────────────────────────────────────────────────

def expand(text: str) -> str:
    """Expande siglas, símbolos, moeda e porcentagem para a forma falada."""

    # Moeda: "R$ 1.500" / "R$1500,90" → "1500 reais e 90 centavos" / "1500 reais"
    def _money(m: re.Match) -> str:
        raw = m.group(1).strip()
        raw = raw.replace(".", "")           # separador de milhar
        if "," in raw:
            reais, cents = raw.split(",", 1)
            cents = cents[:2]
            if cents and int(cents) > 0:
                return f"{reais} reais e {int(cents)} centavos"
            return f"{reais} reais"
        return f"{raw} reais"

    text = re.sub(r"R\$\s*([\d.,]+)", _money, text)
    text = re.sub(r"US\$\s*([\d.,]+)", lambda m: f"{m.group(1).replace('.', '')} dólares", text)

    # Porcentagem: "50%" → "50 por cento"
    text = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", lambda m: f"{m.group(1)} por cento", text)

    # Símbolos isolados restantes
    for sym, word in _SYMBOL_WORDS.items():
        text = text.replace(sym, f" {word} ")

    # Siglas / abreviações com fronteira de palavra, preservando o restante
    for abbr, full in _ABBREVIATIONS.items():
        # (?<![\w.]) e (?![\w]) evitam casar dentro de palavras maiores
        pattern = r"(?<![\w.])" + re.escape(abbr) + r"(?![\w])"
        text = re.sub(pattern, full, text, flags=re.IGNORECASE if abbr.islower() else 0)

    # Limpa espaços duplicados criados pelas substituições
    text = re.sub(r"\s+([,.!?])", r"\1", text)   # espaço antes de pontuação
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


# ── Etapa 3: Segmentação em sentenças ──────────────────────────────────────────

def split_sentences(text: str) -> list[str]:
    """Divide em sentenças e quebra as longas (>_MAX_WORDS) em conectivos."""
    # Divide por pontuação forte mantendo o delimitador
    raw = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))
    sentences: list[str] = []

    for sent in raw:
        sent = sent.strip()
        if not sent:
            continue
        words = sent.split()
        if len(words) <= _MAX_WORDS_SENTENCE:
            sentences.append(sent)
            continue
        # Frase longa: tenta quebrar num conectivo perto do meio
        sentences.extend(_break_long(words))

    return sentences


def _break_long(words: list[str]) -> list[str]:
    """Quebra recursivamente uma frase longa em pedaços <=_MAX_WORDS."""
    if len(words) <= _MAX_WORDS_SENTENCE:
        return [" ".join(words)]

    lower = [w.lower().strip(",.!?") for w in words]
    target = len(words) // 2
    best_idx = None
    best_dist = 10**9

    # Procura um conectivo perto do meio para um corte natural
    for i in range(_MIN_WORDS_SENTENCE, min(len(words), _MAX_WORDS_SENTENCE + 1)):
        for conn in _PAUSE_CONNECTORS:
            cw = conn.split()
            if lower[i:i + len(cw)] == cw:
                dist = abs(i - target)
                if dist < best_dist:
                    best_dist, best_idx = dist, i
    if best_idx is None:
        # Sem ponto de corte natural: melhor uma frase longa do que um corte
        # no meio de uma expressão (ex.: "Inteligência. Artificial"). Mantém inteira.
        return [" ".join(words)]

    left = " ".join(words[:best_idx]).rstrip(",") + "."
    right = words[best_idx:]
    return [left] + _break_long(right)


# ── Etapa 4: Pausas naturais (apenas no texto falado) ──────────────────────────

def add_pauses(sentence: str) -> str:
    """
    Insere micro-pausas naturais numa sentença para o TTS respirar.

    - vírgula antes de conectivos longos sem pontuação
    - reticências antes da última oração curta (efeito de suspense/ênfase)
    O TTS (edge-tts / gTTS / XTTS) interpreta ',' e '...' como pausas reais.
    """
    s = sentence

    # Vírgula antes de conectivos quando ainda não há pontuação ali
    for conn in _PAUSE_CONNECTORS:
        s = re.sub(rf"\s+(?<![,;])\b({re.escape(conn)})\b", rf", \1", s, flags=re.IGNORECASE)

    # Nota: NÃO usamos reticências "..." para pausa dramática. O XTTS (modo
    # local) verbaliza "..." como "ponto ponto ponto". A vírgula já cria a
    # pausa de forma silenciosa em todos os motores (XTTS/edge/gTTS).

    # Higiene: evita vírgulas duplicadas / espaçamento errado
    s = re.sub(r",\s*,", ",", s)
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r",(?=\S)", ", ", s)
    return s.strip()


def _finalize_spoken(text: str) -> str:
    """
    Limpa o FIM do texto falado para o TTS não verbalizar o terminador.

    XTTS/edge, ao receber um último trecho curto terminado em '.' ou '...',
    às vezes lê o ponto em voz alta ("ponto"). Remove qualquer terminador
    solto no final, preservando '!' e '?' (carregam entonação, não são lidos).
    Também normaliza espaço antes de pontuação no corpo inteiro.
    """
    if not text:
        return text
    # XTTS verbaliza reticências ("ponto ponto ponto") — troca QUALQUER reticência
    # por vírgula. Pega tanto colado ("...") quanto ESPAÇADO (". . ."), que o
    # modelo costuma gerar no estilo suspense e era lido ponto a ponto.
    text = text.replace("…", ",")
    text = re.sub(r"(?:\.\s*){2,}", ", ", text)
    # Ponto solto (flutuando entre espaços) também era lido como "ponto".
    text = re.sub(r"\s+\.\s+", ", ", text)
    # XTTS lê ":" como "dois pontos" e ";" como pausa estranha — vira vírgula.
    # (Comum no estilo suspense: "Preste atenção:", "a verdade é que:".)
    text = re.sub(r"\s*[:;]\s*", ", ", text)
    # Travessão/hífen solto entre espaços vira vírgula (XTTS pode ler "traço").
    text = re.sub(r"\s+[-–—]+\s+", ", ", text)
    # Separador de milhar "1.500" → "1500" (XTTS lê "mil e quinhentos"); roda
    # 2x para milhões ("1.000.000"). Decimal "1.5" → "1,5" (padrão pt).
    text = re.sub(r"(\d)\.(\d{3})(?=\D|$)", r"\1\2", text)
    text = re.sub(r"(\d)\.(\d{3})(?=\D|$)", r"\1\2", text)
    text = re.sub(r"(\d)\.(\d)", r"\1,\2", text)
    # DEFINITIVO: todo ponto final de frase (seguido de espaço) vira vírgula.
    # O XTTS verbaliza "." como "ponto"; a vírgula dá a mesma pausa, silenciosa.
    # Mantém '!' e '?' (entonação, não são lidos). Terminador do fim é removido abaixo.
    text = re.sub(r"\.(?=\s)", ",", text)
    # Espaço antes de pontuação no corpo todo: "palavra ." → "palavra."
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    # Colapsa vírgulas duplicadas e normaliza espaçamento
    text = re.sub(r",[\s,]*", ", ", text)
    text = text.rstrip()
    # Remove terminador solto no fim (., ..., ,), mantém ! e ?
    text = re.sub(r"[.,…\s]+$", "", text).rstrip()
    return text


# ── Orquestrador ───────────────────────────────────────────────────────────────

def optimize(script: str) -> OptimizedScript:
    """
    Ponto de entrada. Recebe roteiro cru, devolve ``OptimizedScript``.

    Em qualquer erro retorna o texto original em ambos os campos (fail-safe).
    """
    original = script or ""
    try:
        cleaned = clean(original)
        expanded = expand(cleaned)
        sentences = split_sentences(expanded)
        if not sentences:
            sentences = [expanded] if expanded else []

        spoken_sentences = [add_pauses(s) for s in sentences]
        spoken = _finalize_spoken(" ".join(spoken_sentences).strip())

        # Legenda: expandido e segmentado, mas SEM os marcadores de pausa "..."
        caption = re.sub(r"\.\.\.", " ", " ".join(sentences))
        caption = re.sub(r"[ \t]+", " ", caption).strip()

        # Garante que nunca devolvemos vazio por engano
        if not spoken:
            spoken = original.strip()
        if not caption:
            caption = original.strip()

        stats = {
            "orig_chars": len(original),
            "spoken_chars": len(spoken),
            "sentences": len(sentences),
            "avg_words_sentence": round(
                sum(len(s.split()) for s in sentences) / max(len(sentences), 1), 1
            ),
        }
        logger.info(
            "[ScriptOptimizer] %d sentenças | média %.1f palavras/frase | %d→%d chars",
            stats["sentences"], stats["avg_words_sentence"],
            stats["orig_chars"], stats["spoken_chars"],
        )
        return OptimizedScript(spoken=spoken, caption=caption, sentences=sentences, stats=stats)

    except Exception as exc:  # noqa: BLE001 — fail-safe deliberado
        logger.warning("[ScriptOptimizer] falhou (%s) — usando texto original", exc)
        return OptimizedScript(spoken=original, caption=original, sentences=[original], stats={})
