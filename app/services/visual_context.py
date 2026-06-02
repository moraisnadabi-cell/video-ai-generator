"""
Fase 1 — Motor de Contexto Visual (V2 Roadmap)

Pipeline:
  1. segment_script()         — quebra o roteiro em cenas semânticas (frases/cláusulas)
  2. _extract_entities_*()    — extrai keywords visuais e tipo de cena por segmento
  3. VisualContextEngine       — orquestra o pipeline e expõe analyze_script()

O resultado é uma lista de VisualScene com `pexels_query` contextual por cena,
usado pelo prepare_contextual_background() em background.py.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class VisualScene:
    text: str
    start_time: float
    end_time: float
    # Fase 1 — contexto visual
    visual_keywords: list[str] = field(default_factory=list)
    scene_type: str = "description"   # intro | action | statistic | emotion | cta | description
    mood: str = "neutral"             # energetic | calm | dramatic | inspiring | neutral
    pexels_query: str = ""
    # Fase 2 — direção visual
    transition: str = "cut"           # cut | fade | zoom_in | zoom_out
    camera_motion: str = "static"     # static | zoom_in | zoom_out | pan_left | pan_right
    emphasis: bool = False
    clip_speed: float = 1.0
    # Fase 3 — overlay inteligente
    overlay_type: str = "none"        # none | stat | cta | highlight | intro
    stat_text: str | None = None      # número/estatística extraído da cena
    # Fase 5 — biblioteca local
    cached_clip_path: str | None = None

    @property
    def duration(self) -> float:
        return max(self.end_time - self.start_time, 0.1)


# ── Segmentação semântica ──────────────────────────────────────────────────────

def segment_script(script: str, duration: float) -> list[VisualScene]:
    """
    Divide o roteiro em cenas por frases/cláusulas.
    Distribui a duração proporcionalmente ao número de palavras por cena.
    """
    raw = re.split(r'(?<=[.!?…])\s+', script.strip())
    sentences = [s.strip() for s in raw if s.strip()]

    if not sentences:
        return [VisualScene(text=script, start_time=0.0, end_time=duration)]

    word_counts = [max(len(s.split()), 1) for s in sentences]
    total_words = sum(word_counts)

    scenes: list[VisualScene] = []
    elapsed = 0.0
    for i, (sentence, wc) in enumerate(zip(sentences, word_counts)):
        scene_dur = (wc / total_words) * duration
        end = elapsed + scene_dur
        if i == len(sentences) - 1:
            end = duration
        scenes.append(VisualScene(
            text=sentence,
            start_time=round(elapsed, 3),
            end_time=round(end, 3),
        ))
        elapsed = end

    return scenes


# ── Extração via Groq ──────────────────────────────────────────────────────────

_GROQ_PROMPT_TEMPLATE = """\
Você é um diretor de vídeo por IA especializado em b-rolls para Reels e TikTok.

Tema do vídeo: {topic}

Analise cada cena abaixo e retorne dados visuais para busca no Pexels.

Cenas:
{scenes_json}

Para cada cena retorne JSON com exatamente estes campos:
- id: número da cena (int)
- visual_keywords: lista de 3-5 palavras visuais em INGLÊS (substantivos/adjetivos concretos)
- scene_type: um de [intro, action, statistic, emotion, cta, description]
- mood: um de [energetic, calm, dramatic, inspiring, neutral]
- pexels_query: query em INGLÊS de 3-4 palavras para buscar b-roll no Pexels

IMPORTANTE: pexels_query deve descrever IMAGENS CONCRETAS (ex: "laptop coffee morning routine"),
nunca conceitos abstratos (ex: "success motivation").

Responda SOMENTE com um array JSON válido, sem markdown, sem texto extra."""


def _extract_entities_groq(scenes: list[VisualScene], topic: str) -> list[VisualScene]:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        logger.warning("GROQ_API_KEY ausente — usando extração heurística")
        return _extract_entities_heuristic(scenes, topic)

    try:
        from groq import Groq

        scene_input = [{"id": i, "text": s.text} for i, s in enumerate(scenes)]
        prompt = _GROQ_PROMPT_TEMPLATE.format(
            topic=topic,
            scenes_json=json.dumps(scene_input, ensure_ascii=False, indent=2),
        )

        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1200,
            temperature=0.2,
        )
        raw = resp.choices[0].message.content.strip()

        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if not match:
            raise ValueError(f"Resposta sem JSON array: {raw[:120]}")

        results: list[dict] = json.loads(match.group())
        result_map = {int(r["id"]): r for r in results if "id" in r}

        for i, scene in enumerate(scenes):
            r = result_map.get(i, {})
            scene.visual_keywords = r.get("visual_keywords", [])
            scene.scene_type = r.get("scene_type", "description")
            scene.mood = r.get("mood", "neutral")
            raw_query = r.get("pexels_query", "")
            scene.pexels_query = raw_query if raw_query else _fallback_query(scene, topic)

        logger.info(f"[VisualContext] Groq extraiu entidades para {len(scenes)} cenas")
        return scenes

    except Exception as exc:
        logger.warning(f"[VisualContext] Groq falhou ({exc}) — usando heurística")
        return _extract_entities_heuristic(scenes, topic)


# ── Extração heurística (fallback) ────────────────────────────────────────────

def _extract_entities_heuristic(scenes: list[VisualScene], topic: str) -> list[VisualScene]:
    from app.services.background import _KEYWORD_MAP, _STOP_WORDS, _extract_search_query

    base_query = _extract_search_query(topic)

    for i, scene in enumerate(scenes):
        # Palavras relevantes da cena (sem stopwords)
        words = [
            w.strip(".,!?;:").lower()
            for w in scene.text.split()
            if len(w) > 3 and w.lower().strip(".,!?;:") not in _STOP_WORDS
        ]

        # Tenta match no mapa de keywords
        scene_query = base_query
        for keyword, query in _KEYWORD_MAP.items():
            if keyword in scene.text.lower():
                scene_query = query
                break
        else:
            if words:
                scene_query = " ".join(words[:3])

        scene.visual_keywords = words[:5]
        scene.pexels_query = scene_query

        # Tipo de cena por heurística
        text_lower = scene.text.lower()
        if i == 0:
            scene.scene_type = "intro"
        elif any(w in text_lower for w in ("clique", "assista", "siga", "inscreva", "coment")):
            scene.scene_type = "cta"
        elif any(c.isdigit() for c in scene.text) or "%" in scene.text:
            scene.scene_type = "statistic"
        else:
            scene.scene_type = "description"

        scene.mood = "energetic" if i == 0 else "neutral"

    return scenes


def _fallback_query(scene: VisualScene, topic: str) -> str:
    if scene.visual_keywords:
        return " ".join(scene.visual_keywords[:3])
    from app.services.background import _extract_search_query
    return _extract_search_query(topic)


# ── Engine principal ───────────────────────────────────────────────────────────

class VisualContextEngine:
    """
    Motor de Contexto Visual — Fase 1 do roadmap V2.

    Uso:
        engine = VisualContextEngine()
        scenes = engine.analyze_script(script, duration, topic)
        # scenes[i].pexels_query é contextual para cada cena
    """

    def analyze_script(
        self,
        script: str,
        duration: float,
        topic: str = "",
        use_ai: bool = True,
    ) -> list[VisualScene]:
        """
        Segmenta o roteiro e extrai contexto visual por cena.

        Returns:
            Lista de VisualScene ordenada por start_time.
        """
        logger.info(
            f"[VisualContext] Analisando roteiro: {len(script.split())} palavras, "
            f"{duration:.1f}s, {len(topic)} chars topic"
        )

        scenes = segment_script(script, duration)
        logger.info(f"[VisualContext] {len(scenes)} cenas semânticas detectadas")

        resolved_topic = topic or script[:100]
        if use_ai:
            scenes = _extract_entities_groq(scenes, resolved_topic)
        else:
            scenes = _extract_entities_heuristic(scenes, resolved_topic)

        for s in scenes:
            logger.debug(
                f"  [{s.scene_type}/{s.mood}] {s.start_time:.1f}–{s.end_time:.1f}s "
                f"query='{s.pexels_query}' | {s.text[:60]}"
            )

        return scenes
