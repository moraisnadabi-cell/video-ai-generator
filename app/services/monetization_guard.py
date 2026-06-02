"""
Monetization Guard — Camada de elegibilidade para o YouTube Partner Program (YPP)

Contexto: desde 2025 o YouTube penaliza "conteúdo inautêntico / produzido em massa".
Vídeos 100% IA (script → TTS → stock) sem valor humano agregado podem ser RECUSADOS
para monetização. Esta camada:

  1. assess()            — pontua a elegibilidade de um vídeo (0-100) + flags + correções
  2. check_channel_repetition() — detecta o flag nº1 (vídeos quase idênticos em sequência)

A pontuação combina um juiz Groq (qualidade/originalidade) com heurísticas determinísticas
(variedade visual, comprimento, repetição vs histórico). Tudo com fallback sem API.

Objetivo de negócio: usuário só permanece pagante se MONETIZAR. Esta é a defesa nº1 do churn.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class MonetizationReport:
    score: int                       # 0-100
    risk_level: str                  # "alto" | "medio" | "baixo"
    eligible: bool                   # score >= 70
    flags: list[str] = field(default_factory=list)          # riscos detectados
    recommendations: list[str] = field(default_factory=list) # como subir o score
    breakdown: dict = field(default_factory=dict)            # sub-scores

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "risk_level": self.risk_level,
            "eligible": self.eligible,
            "flags": self.flags,
            "recommendations": self.recommendations,
            "breakdown": self.breakdown,
        }


_JUDGE_PROMPT = """\
Você é um revisor de políticas do YouTube Partner Program (YPP) em 2026.
O YouTube REPROVA para monetização conteúdo "inautêntico/produzido em massa":
roteiros genéricos lidos por TTS sem perspectiva, opinião ou valor original.

Avalie este roteiro de vídeo curto e retorne JSON:
- originality (0-100): tem ângulo único, opinião ou abordagem original? (genérico = baixo)
- value_add (0-100): agrega análise, contexto, narrativa ou perspectiva humana? (só fatos soltos = baixo)
- specificity (0-100): traz exemplos/detalhes concretos? (vago/clichê = baixo)
- engagement_arc (0-100): tem início-meio-fim com tensão narrativa? (lista solta = baixo)
- flags: lista de problemas concretos que o YouTube penalizaria (strings curtas em PT-BR)
- fixes: lista de 2-4 correções acionáveis para tornar monetizável (strings em PT-BR)

Tema: {topic}
Roteiro:
\"\"\"{script}\"\"\"

Responda SOMENTE com JSON válido, sem markdown."""


class MonetizationGuard:
    """Avalia e protege a elegibilidade de monetização dos vídeos gerados."""

    def assess(
        self,
        script: str,
        topic: str = "",
        scenes: list | None = None,
        prior_scripts: list[str] | None = None,
    ) -> MonetizationReport:
        """
        Pontua a elegibilidade de monetização do vídeo.

        Args:
            script: texto do roteiro
            topic: tema
            scenes: list[VisualScene] — para medir variedade visual
            prior_scripts: roteiros anteriores do mesmo usuário — para detectar repetição
        """
        # ── 1. Juiz de conteúdo (Groq ou heurística) ──────────────────────────
        content = self._judge_content(script, topic)

        # ── 2. Variedade visual (determinística) ──────────────────────────────
        visual_variety = self._visual_variety_score(scenes)

        # ── 3. Originalidade vs histórico do canal ────────────────────────────
        uniqueness = self._uniqueness_score(script, prior_scripts or [])

        # ── 4. Estrutura mínima ───────────────────────────────────────────────
        structure = self._structure_score(script)

        breakdown = {
            "originalidade": content["originality"],
            "valor_agregado": content["value_add"],
            "especificidade": content["specificity"],
            "arco_narrativo": content["engagement_arc"],
            "variedade_visual": visual_variety,
            "unicidade_no_canal": uniqueness,
            "estrutura": structure,
        }

        # Pesos: valor humano e originalidade pesam mais (são o foco da política)
        score = round(
            content["originality"]   * 0.22 +
            content["value_add"]     * 0.24 +
            content["specificity"]   * 0.12 +
            content["engagement_arc"]* 0.12 +
            visual_variety           * 0.12 +
            uniqueness               * 0.13 +
            structure                * 0.05
        )

        flags = list(content.get("flags", []))
        recs = list(content.get("fixes", []))

        if visual_variety < 50:
            flags.append("Pouca variedade visual — cenas/b-roll repetitivos (sinal de produção em massa)")
            recs.append("Aumente a variedade de cenas: cada trecho com b-roll contextual diferente")
        if uniqueness < 50:
            flags.append("Roteiro muito parecido com vídeos anteriores do canal (flag nº1 do YouTube)")
            recs.append("Varie ângulo, estrutura e abertura entre vídeos — evite o mesmo molde")
        if structure < 50:
            flags.append("Estrutura fraca — sem arco claro de início-meio-fim")

        risk = "baixo" if score >= 70 else ("medio" if score >= 50 else "alto")

        return MonetizationReport(
            score=score,
            risk_level=risk,
            eligible=score >= 70,
            flags=flags[:6],
            recommendations=recs[:6],
            breakdown=breakdown,
        )

    def check_channel_repetition(self, scripts: list[str]) -> dict:
        """
        Detecta o flag nº1 de produção em massa: vídeos quase idênticos em sequência.
        Compara os roteiros entre si (similaridade de palavras).
        """
        if len(scripts) < 2:
            return {"repetition_risk": "baixo", "max_similarity": 0.0, "pairs_flagged": 0}

        flagged = 0
        max_sim = 0.0
        for i in range(len(scripts)):
            for j in range(i + 1, len(scripts)):
                sim = _jaccard(scripts[i], scripts[j])
                max_sim = max(max_sim, sim)
                if sim > 0.6:
                    flagged += 1

        risk = "alto" if max_sim > 0.6 else ("medio" if max_sim > 0.4 else "baixo")
        return {
            "repetition_risk": risk,
            "max_similarity": round(max_sim, 2),
            "pairs_flagged": flagged,
        }

    # ── Internos ──────────────────────────────────────────────────────────────

    def _judge_content(self, script: str, topic: str) -> dict:
        api_key = os.getenv("GROQ_API_KEY")
        if api_key:
            try:
                from groq import Groq
                client = Groq(api_key=api_key)
                resp = client.chat.completions.create(
                    model="llama-3.1-8b-instant",
                    messages=[{"role": "user", "content": _JUDGE_PROMPT.format(
                        topic=topic, script=script[:2000])}],
                    max_tokens=600,
                    temperature=0.2,
                )
                raw = resp.choices[0].message.content.strip()
                m = re.search(r'\{.*\}', raw, re.DOTALL)
                if m:
                    d = json.loads(m.group())
                    return {
                        "originality": int(d.get("originality", 50)),
                        "value_add": int(d.get("value_add", 50)),
                        "specificity": int(d.get("specificity", 50)),
                        "engagement_arc": int(d.get("engagement_arc", 50)),
                        "flags": d.get("flags", []),
                        "fixes": d.get("fixes", []),
                    }
            except Exception as exc:
                logger.warning(f"[MonetizationGuard] Groq juiz falhou: {exc}")

        return self._heuristic_content(script)

    def _heuristic_content(self, script: str) -> dict:
        words = script.split()
        n = len(words)
        # Sinais simples de valor/originalidade
        has_opinion = bool(re.search(r'\b(eu acho|na minha|acredito|o que ninguém|a verdade|repare|perceba)\b', script.lower()))
        has_numbers = bool(re.search(r'\d', script))
        has_narrative = bool(re.search(r'[.!?].*[.!?]', script))  # múltiplas frases
        diversity = len(set(w.lower() for w in words)) / max(n, 1)  # riqueza de vocabulário

        originality = 60 if has_opinion else 40
        value_add = 55 if (has_opinion and has_narrative) else 40
        specificity = 65 if has_numbers else 45
        engagement_arc = 60 if (n > 30 and has_narrative) else 45
        return {
            "originality": originality,
            "value_add": value_add,
            "specificity": specificity,
            "engagement_arc": engagement_arc,
            "flags": [] if value_add >= 50 else ["Roteiro genérico — adicione perspectiva/opinião própria"],
            "fixes": [] if value_add >= 50 else [
                "Inclua um ângulo ou opinião original sobre o tema",
                "Adicione um exemplo concreto ou dado específico",
            ],
            "_vocab_diversity": round(diversity, 2),
        }

    def _visual_variety_score(self, scenes: list | None) -> int:
        if not scenes:
            return 50  # neutro quando não há info
        queries = [getattr(s, "pexels_query", "") for s in scenes if getattr(s, "pexels_query", "")]
        if not queries:
            return 50
        unique_ratio = len(set(queries)) / len(queries)
        # Bonus por número absoluto de cenas distintas
        distinct = len(set(queries))
        base = unique_ratio * 70
        bonus = min(distinct * 6, 30)
        return min(round(base + bonus), 100)

    def _uniqueness_score(self, script: str, prior_scripts: list[str]) -> int:
        if not prior_scripts:
            return 80  # primeiro vídeo, sem repetição possível
        sims = [_jaccard(script, p) for p in prior_scripts[-10:]]
        max_sim = max(sims) if sims else 0.0
        # max_sim 0 → 100; 0.6+ → ~20
        return max(round((1 - max_sim) * 100), 10)

    def _structure_score(self, script: str) -> int:
        sentences = [s for s in re.split(r'[.!?]', script) if s.strip()]
        n_sent = len(sentences)
        if n_sent >= 4:
            return 80
        if n_sent >= 2:
            return 60
        return 35


# ── Helpers ─────────────────────────────────────────────────────────────────

def _jaccard(a: str, b: str) -> float:
    """Similaridade de Jaccard entre conjuntos de palavras (0-1)."""
    sa = set(w.lower().strip(".,!?;:") for w in a.split() if len(w) > 3)
    sb = set(w.lower().strip(".,!?;:") for w in b.split() if len(w) > 3)
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 0.0


_guard_singleton: MonetizationGuard | None = None


def get_monetization_guard() -> MonetizationGuard:
    global _guard_singleton
    if _guard_singleton is None:
        _guard_singleton = MonetizationGuard()
    return _guard_singleton
