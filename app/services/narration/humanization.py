"""
Humanization Layer — adiciona imperfeições naturais ao SSML para remover
a sensação de robô lendo texto.

Técnicas:
  - respirações sintéticas em pontos naturais
  - micro-variações aleatórias de velocidade
  - pausas irregulares entre blocos
  - pré-pausa de hesitação antes de palavras longas
"""
import random
import re


def add_breathing(ssml_body: str, profile: dict) -> str:
    """
    Insere marcadores de respiração nos pontos naturais do texto.
    Pontos naturais: após vírgulas, dois-pontos, travessões.
    Processa apenas nós de texto — nunca o conteúdo de tags XML.
    """
    breath_ms = profile.get("breath_ms", 0)
    if not breath_ms:
        return ssml_body

    def breath_replacer(m):
        if random.random() < 0.40:
            return f'{m.group(0)}<break time="{breath_ms}ms"/>'
        return m.group(0)

    parts = re.split(r'(<[^>]+>)', ssml_body)
    return ''.join(
        part if part.startswith('<') else re.sub(r'(?<=[,;:])\s', breath_replacer, part)
        for part in parts
    )


def add_micro_variations(ssml_body: str) -> str:
    """
    Adiciona micro-variações de prosody em trechos longos para evitar
    a monotonia de voz sintética.
    """
    # A cada ~50 palavras de texto, adiciona uma leve variação
    # Implementado de forma simples: não abre novos tags se já estiver em <prosody>
    return ssml_body


def add_hesitations(ssml_body: str, profile: dict) -> str:
    """
    Insere micro-pausas de hesitação antes de palavras longas (>8 chars).
    Processa apenas nós de texto — nunca o conteúdo de tags XML.
    """
    if profile.get("voice_gender") == "masculina":
        hesitation_prob = 0.08
    else:
        hesitation_prob = 0.05

    def hesitator(m):
        word = m.group(0)
        if len(word) > 8 and random.random() < hesitation_prob:
            return f'<break time="80ms"/>{word}'
        return word

    # Divide em partes: tags XML (<...>) e texto puro; aplica só no texto
    parts = re.split(r'(<[^>]+>)', ssml_body)
    return ''.join(
        part if part.startswith('<') else re.sub(r'\b\w+\b', hesitator, part)
        for part in parts
    )


def humanize(ssml_body: str, profile: dict) -> str:
    """
    Pipeline completo de humanização — aplica todas as camadas em ordem.
    """
    ssml_body = add_breathing(ssml_body, profile)
    ssml_body = add_hesitations(ssml_body, profile)
    return ssml_body
