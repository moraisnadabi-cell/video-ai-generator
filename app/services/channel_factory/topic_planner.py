"""
Planejador de Temas — Channel Factory

Dado um NICHO e o histórico do canal, gera N temas DISTINTOS e monetizáveis para
uma série de vídeos. Evita repetir temas já produzidos (anti produção em massa)
e mira ângulos com potencial de retenção/CTR.

Núcleo do Channel Factory: produzir em série sem canibalizar o próprio canal.
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime

logger = logging.getLogger(__name__)

_PLANNER_PROMPT = """\
Você é o estrategista de conteúdo de um canal dark/faceless de sucesso no YouTube em PT-BR.
Nicho do canal: "{niche}"
O ano atual é {year}. Se citar ano nos títulos, use {year} (ou o seguinte) — NUNCA anos passados.

Gere {n} ideias de vídeo DISTINTAS entre si, cada uma com forte potencial de retenção e CTR,
adequadas para monetização (ângulo original, história específica, não clichê genérico).

{avoid_block}

Para cada ideia retorne JSON com:
- topic: o tema/título do vídeo (específico e curioso, PT-BR)
- angle: o ângulo único que diferencia esse vídeo (1 frase)
- hook_idea: a primeira frase-gancho sugerida
- est_ctr: estimativa qualitativa de CTR ("alto" | "medio")

Regras:
- Os {n} temas devem ser bem diferentes entre si (sub-tópicos variados do nicho)
- Específicos e concretos (casos, números, nomes, eventos), nunca vagos
- Evite repetir abordagens; varie formato (lista, história única, mistério, comparação)

{intent_block}
Retorne um objeto JSON com a chave "topics" contendo um array de {n} objetos.
Exemplo: {{"topics": [{{"topic": "...", "angle": "...", "hook_idea": "...", "est_ctr": "alto"}}]}}"""


def plan_series_topics(
    niche: str,
    n: int = 5,
    avoid_topics: list[str] | None = None,
    buyer_intent: bool = False,
) -> list[dict]:
    """
    Gera N temas distintos para o nicho. avoid_topics: temas já produzidos no canal.
    buyer_intent=True → mira temas de INTENÇÃO DE COMPRA (reviews, "melhores X para Y",
    "como fazer Z com a ferramenta") que convertem afiliado, não só curiosidade.
    Retorna lista de dicts: {topic, angle, hook_idea, est_ctr}.
    Fallback heurístico se a API falhar.
    """
    n = max(1, min(n, 20))
    avoid_topics = avoid_topics or []
    api_key = os.getenv("GROQ_API_KEY")

    if api_key:
        result = _groq_plan(niche, n, avoid_topics, api_key, buyer_intent)
        if result:
            # Filtra duplicatas contra o histórico (segurança extra)
            result = _dedupe_against_history(result, avoid_topics)
            logger.info(f"[TopicPlanner] {len(result)} temas gerados p/ nicho '{niche}'")
            return result[:n]

    return _fallback_plan(niche, n, avoid_topics)


_INTENT_BLOCK = """\
FOCO EM INTENÇÃO DE COMPRA (estes vídeos vendem afiliado): priorize formatos que atraem
quem está prestes a DECIDIR ou COMPRAR algo dentro do nicho. Adapte ao nicho — o "produto"
pode ser uma ferramenta, app, curso, corretora, cartão, serviço, etc:
- "as N melhores [opções do nicho] para [objetivo]"
- "[produto/serviço] vale a pena? review honesto"
- "como [resultado desejado] usando [produto/serviço] — passo a passo"
- "[opção A] vs [opção B]: qual escolher"
- "o [produto/serviço] que resolve [dor cara/demorada]"
Cada tema deve ter um produto/serviço claro por trás que dê para recomendar via link de afiliado.
Use exemplos REAIS e específicos do nicho (nomes de produtos/serviços que existem)."""


def _groq_plan(niche: str, n: int, avoid: list[str], api_key: str, buyer_intent: bool = False) -> list[dict] | None:
    try:
        from groq import Groq
        avoid_block = ""
        if avoid:
            recent = "; ".join(avoid[-15:])
            avoid_block = f"NÃO repita nem se aproxime destes temas já feitos no canal: {recent}"
        intent_block = _INTENT_BLOCK if buyer_intent else ""

        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": _PLANNER_PROMPT.format(
                niche=niche, n=n, avoid_block=avoid_block, intent_block=intent_block,
                year=datetime.now().year)}],
            max_tokens=1400, temperature=0.85,
            response_format={"type": "json_object"},   # modo JSON nativo — evita JSON quebrado
        )
        raw = resp.choices[0].message.content.strip()
        data = _parse_topics(raw)
        if not data:
            return None
        out = []
        for d in data:
            t = (d.get("topic") or "").strip()
            if t:
                out.append({
                    "topic": t[:200],
                    "angle": (d.get("angle") or "").strip()[:200],
                    "hook_idea": (d.get("hook_idea") or "").strip()[:200],
                    "est_ctr": d.get("est_ctr", "medio"),
                })
        return out or None
    except Exception as exc:
        logger.warning(f"[TopicPlanner] Groq falhou: {exc}")
        return None


def _parse_topics(raw: str) -> list[dict] | None:
    """
    Extrai a lista de temas de forma tolerante:
    aceita {"topics":[...]} (modo JSON nativo) ou um array cru [...].
    Tenta reparos simples (remove trailing commas) antes de desistir.
    """
    candidates = []
    # objeto com chave topics
    obj_m = re.search(r'\{.*\}', raw, re.DOTALL)
    if obj_m:
        candidates.append(obj_m.group())
    # array cru
    arr_m = re.search(r'\[.*\]', raw, re.DOTALL)
    if arr_m:
        candidates.append(arr_m.group())

    for cand in candidates:
        for attempt in (cand, re.sub(r',\s*([}\]])', r'\1', cand)):  # 2ª tentativa: tira trailing commas
            try:
                parsed = json.loads(attempt)
                if isinstance(parsed, dict):
                    items = parsed.get("topics") or parsed.get("ideas") or parsed.get("items")
                    if isinstance(items, list):
                        return items
                elif isinstance(parsed, list):
                    return parsed
            except Exception:
                continue
    return None


def _dedupe_against_history(topics: list[dict], avoid: list[str]) -> list[dict]:
    """Remove temas muito similares aos já produzidos (Jaccard de palavras)."""
    from app.services.monetization_guard import _jaccard
    kept = []
    for t in topics:
        if any(_jaccard(t["topic"], a) > 0.55 for a in avoid):
            continue
        # também evita duplicata interna
        if any(_jaccard(t["topic"], k["topic"]) > 0.6 for k in kept):
            continue
        kept.append(t)
    return kept


def _fallback_plan(niche: str, n: int, avoid: list[str]) -> list[dict]:
    """Sem API: gera variações simples de ângulo sobre o nicho."""
    angles = [
        "o caso mais perturbador", "o que ninguém te contou sobre",
        "a teoria mais assustadora sobre", "os segredos por trás de",
        "o mistério não resolvido de", "a verdade chocante sobre",
        "5 fatos perturbadores sobre", "o evento que mudou tudo em",
    ]
    out = []
    for i in range(n):
        a = angles[i % len(angles)]
        topic = f"{a} {niche}"
        if any(topic.lower() == x.lower() for x in avoid):
            topic = f"{a} {niche} (parte {i+1})"
        out.append({"topic": topic, "angle": a, "hook_idea": "", "est_ctr": "medio"})
    return out
