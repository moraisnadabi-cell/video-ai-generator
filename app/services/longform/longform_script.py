"""
Gerador de roteiro LONGO narrado — formato canal dark monetizável (5-12 min).

Diferença crítica vs Shorts: o YouTube aprova monetização (YPP) muito mais facilmente
em long-form com narrativa real. Este gerador produz roteiro em CAPÍTULOS com:
  - gancho de abertura (primeiros 15s) que promete o payoff
  - 3-6 capítulos com desenvolvimento narrativo e tensão crescente
  - transições entre capítulos (mantêm retenção)
  - conclusão com reflexão + CTA

Gera capítulo a capítulo (evita limite de tokens e melhora coerência) e costura tudo.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_WORDS_PER_SECOND = 2.4   # narração long-form é levemente mais lenta/atmosférica


@dataclass
class Chapter:
    title: str
    text: str

    @property
    def word_count(self) -> int:
        return len(self.text.split())


@dataclass
class LongFormScript:
    topic: str
    hook: str                         # abertura (15s)
    chapters: list[Chapter] = field(default_factory=list)
    conclusion: str = ""
    title: str = ""                   # título SEO do vídeo
    description: str = ""             # descrição YouTube
    chapter_markers: list[dict] = field(default_factory=list)  # {time, title} p/ capítulos YT

    @property
    def full_text(self) -> str:
        parts = [self.hook]
        parts += [c.text for c in self.chapters]
        if self.conclusion:
            parts.append(self.conclusion)
        return "\n\n".join(p.strip() for p in parts if p.strip())

    @property
    def word_count(self) -> int:
        return len(self.full_text.split())

    @property
    def est_duration_s(self) -> float:
        return round(self.word_count / _WORDS_PER_SECOND, 1)


_OUTLINE_PROMPT = """\
Você é roteirista-chefe de um canal dark de sucesso no YouTube (estilo documentário narrado,
mistério, true crime, fatos perturbadores). Vídeos de {minutes} minutos que MONETIZAM no YPP.

Tema: "{topic}"

Crie a ESTRUTURA do vídeo em JSON:
- title: título SEO chamativo em PT-BR (máx 70 chars)
- description: descrição para o YouTube (2-3 frases, com gancho de curiosidade)
- hook: parágrafo de abertura (~{hook_words} palavras) que prende em 15s e PROMETE o que será revelado
- chapters: lista de {n_chapters} capítulos, cada um com:
    - title: título curto do capítulo (para os marcadores do YouTube)
    - focus: 1 frase do que esse capítulo desenvolve (ângulo único, não genérico)
- conclusion_focus: 1 frase do que a conclusão deve amarrar + reflexão final

Regras de retenção: cada capítulo deve terminar criando curiosidade para o próximo.
Construa tensão narrativa crescente. Original e específico — nada de clichê vazio.

Responda SOMENTE com JSON válido."""


_CHAPTER_PROMPT = """\
Você é roteirista de canal dark narrado (documentário de mistério) no YouTube.

Tema geral do vídeo: "{topic}"
Título do vídeo: "{title}"

Você está escrevendo o CAPÍTULO {idx} de {total}: "{chapter_title}"
Foco deste capítulo: {focus}

Contexto do que já foi narrado (resumo): {prev_summary}

Escreva APENAS o texto narrado deste capítulo, em PT-BR, com cerca de {words} palavras.
Regras:
- Continue a narrativa de forma fluida (não repita o que já foi dito)
- Desenvolva com detalhes concretos, dados ou exemplos específicos (dá credibilidade e valor)
- Tom atmosférico, de suspense, ritmo de documentário
- Termine criando curiosidade para o próximo capítulo (cliffhanger sutil)
- NÃO use títulos, marcadores ou formatação — só o texto narrado corrido
- NÃO escreva "Capítulo X" nem o título; comece direto na narração"""


def generate_longform_script(
    topic: str,
    minutes: int = 6,
    language: str = "pt-BR",
) -> LongFormScript:
    """
    Gera um roteiro longo em capítulos. minutes: 3-12.
    Retorna LongFormScript com hook, capítulos, conclusão e metadados SEO.
    """
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY necessário para roteiro longo")

    minutes = max(3, min(minutes, 12))
    total_words = int(minutes * 60 * _WORDS_PER_SECOND)
    n_chapters = max(3, min(minutes // 1, 6))   # ~1 capítulo por minuto, teto 6
    hook_words = 45
    conclusion_words = 60
    chapter_words = max((total_words - hook_words - conclusion_words) // n_chapters, 80)

    from groq import Groq
    client = Groq(api_key=api_key)

    # ── 1. Outline ────────────────────────────────────────────────────────────
    outline = _gen_outline(client, topic, minutes, n_chapters, hook_words)

    script = LongFormScript(
        topic=topic,
        hook=outline.get("hook", "").strip(),
        title=outline.get("title", topic)[:100],
        description=outline.get("description", ""),
    )

    chapters_meta = outline.get("chapters", [])[:n_chapters]
    if not chapters_meta:
        # fallback: capítulos genéricos
        chapters_meta = [{"title": f"Parte {i+1}", "focus": topic} for i in range(n_chapters)]

    # ── 2. Capítulo a capítulo ────────────────────────────────────────────────
    prev_summary = script.hook[:300]
    for i, cm in enumerate(chapters_meta, 1):
        ch_text = _gen_chapter(
            client, topic, script.title, i, len(chapters_meta),
            cm.get("title", f"Parte {i}"), cm.get("focus", topic),
            prev_summary, chapter_words,
        )
        chapter = Chapter(title=cm.get("title", f"Parte {i}"), text=ch_text)
        script.chapters.append(chapter)
        prev_summary = ch_text[-300:]
        logger.info(f"[LongForm] Capítulo {i}/{len(chapters_meta)} '{chapter.title}': {chapter.word_count} palavras")

    # ── 3. Conclusão ──────────────────────────────────────────────────────────
    script.conclusion = _gen_conclusion(
        client, topic, script.title,
        outline.get("conclusion_focus", "amarre a história e deixe uma reflexão"),
        prev_summary, conclusion_words,
    )

    # ── 4. Marcadores de capítulo (timestamps p/ descrição YT) ───────────────
    script.chapter_markers = _compute_chapter_markers(script)

    logger.info(f"[LongForm] Roteiro pronto: {script.word_count} palavras (~{script.est_duration_s}s)")
    return script


# ── Geração por etapa ───────────────────────────────────────────────────────

def _gen_outline(client, topic, minutes, n_chapters, hook_words) -> dict:
    try:
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": _OUTLINE_PROMPT.format(
                topic=topic, minutes=minutes, n_chapters=n_chapters, hook_words=hook_words)}],
            max_tokens=900, temperature=0.8,
        )
        raw = resp.choices[0].message.content.strip()
        m = re.search(r'\{.*\}', raw, re.DOTALL)
        return json.loads(m.group()) if m else {}
    except Exception as exc:
        logger.warning(f"[LongForm] Outline falhou: {exc}")
        return {}


def _gen_chapter(client, topic, title, idx, total, ch_title, focus, prev_summary, words) -> str:
    try:
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": _CHAPTER_PROMPT.format(
                topic=topic, title=title, idx=idx, total=total,
                chapter_title=ch_title, focus=focus,
                prev_summary=prev_summary, words=words)}],
            max_tokens=max(400, words * 6), temperature=0.85, top_p=0.9,
        )
        return resp.choices[0].message.content.strip()
    except Exception as exc:
        logger.warning(f"[LongForm] Capítulo {idx} falhou: {exc}")
        return ""


def _gen_conclusion(client, topic, title, focus, prev_summary, words) -> str:
    prompt = (
        f"Você é roteirista de canal dark narrado. Tema: \"{topic}\". Título: \"{title}\".\n"
        f"Escreva a CONCLUSÃO do vídeo (~{words} palavras), em PT-BR.\n"
        f"Foco: {focus}\nContexto anterior: {prev_summary}\n"
        "Amarre a narrativa, deixe uma reflexão que gera comentários, e termine com uma CTA "
        "natural (inscrever-se / comentar a opinião). Só o texto narrado, sem formatação."
    )
    try:
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max(300, words * 6), temperature=0.8,
        )
        return resp.choices[0].message.content.strip()
    except Exception as exc:
        logger.warning(f"[LongForm] Conclusão falhou: {exc}")
        return ""


def _compute_chapter_markers(script: LongFormScript) -> list[dict]:
    """Calcula timestamps aproximados de cada capítulo para a descrição do YouTube."""
    markers = [{"time": "00:00", "title": "Introdução"}]
    elapsed = len(script.hook.split()) / _WORDS_PER_SECOND
    for ch in script.chapters:
        mm = int(elapsed // 60)
        ss = int(elapsed % 60)
        markers.append({"time": f"{mm:02d}:{ss:02d}", "title": ch.title})
        elapsed += ch.word_count / _WORDS_PER_SECOND
    return markers
