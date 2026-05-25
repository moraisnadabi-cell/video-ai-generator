"""
Hypothesis generation engine powered by Groq / Llama 3.

When real analytics data is available, hypotheses are grounded in actual
performance signals (viral scores, engagement rates, completion rates).
Falls back to template-based generation when the DB is empty or the API
is unavailable.
"""
from __future__ import annotations
import uuid
import json
import logging
import os
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

_GROQ_MODEL = "llama-3.1-8b-instant"


# ── Domain context strings for the LLM prompt ───────────────────────────────
_DOMAIN_CONTEXT = {
    "performance": "video performance metrics (views, watch time, CTR)",
    "reliability": "content publishing reliability and error rate",
    "cost":        "API cost and resource consumption per video",
    "intelligence": "AI-driven content optimization strategy",
    "engagement":  "audience engagement (likes, shares, comments, completion rate)",
    "viral":       "viral spread and platform recommendation algorithm behaviour",
}


@dataclass
class GeneratedHypothesis:
    hypothesis_id: str
    parent_id: str | None
    domain: str
    statement: str
    rationale: str
    confidence: float
    strategic_value: float
    novelty: float
    testability: float
    generation: int
    tags: list[str]
    source: str  # "llm" | "template" | "data_grounded"

    def to_dict(self) -> dict:
        return self.__dict__.copy()


# ── Real data loader ─────────────────────────────────────────────────────────

async def _load_analytics_context() -> dict | None:
    """Returns a compact stats dict from recent analytics snapshots."""
    try:
        from sqlalchemy import select, func
        from app.database import AsyncSessionLocal
        from app.models.analytics.snapshot import AnalyticsSnapshot

        async with AsyncSessionLocal() as session:
            stmt = (
                select(
                    func.avg(AnalyticsSnapshot.engagement_rate).label("avg_engagement"),
                    func.avg(AnalyticsSnapshot.completion_rate).label("avg_completion"),
                    func.avg(AnalyticsSnapshot.ctr).label("avg_ctr"),
                    func.max(AnalyticsSnapshot.engagement_rate).label("max_engagement"),
                    func.min(AnalyticsSnapshot.engagement_rate).label("min_engagement"),
                    func.count(AnalyticsSnapshot.id).label("total_snapshots"),
                )
                .where(AnalyticsSnapshot.engagement_rate > 0)
            )
            result = await session.execute(stmt)
            row = result.one()

        if not row.total_snapshots or row.total_snapshots < 5:
            return None

        return {
            "avg_engagement":   round(float(row.avg_engagement or 0), 2),
            "avg_completion":   round(float(row.avg_completion  or 0), 2),
            "avg_ctr":          round(float(row.avg_ctr         or 0), 2),
            "max_engagement":   round(float(row.max_engagement  or 0), 2),
            "min_engagement":   round(float(row.min_engagement  or 0), 2),
            "total_snapshots":  int(row.total_snapshots),
        }
    except Exception as exc:
        logger.debug("Analytics context load failed: %s", exc)
        return None


async def _load_viral_score_context() -> dict | None:
    """Returns distribution of viral scores for context."""
    try:
        from sqlalchemy import select, func
        from app.database import AsyncSessionLocal
        from app.models.intelligence.viral_score import ViralScore

        async with AsyncSessionLocal() as session:
            stmt = select(
                func.avg(ViralScore.viral_score).label("avg_score"),
                func.max(ViralScore.viral_score).label("max_score"),
                func.count(ViralScore.id).label("total"),
            )
            result = await session.execute(stmt)
            row = result.one()

        if not row.total or row.total < 3:
            return None

        return {
            "avg_viral_score": round(float(row.avg_score or 0), 2),
            "max_viral_score": round(float(row.max_score or 0), 2),
            "total_scored":    int(row.total),
        }
    except Exception as exc:
        logger.debug("Viral score context load failed: %s", exc)
        return None


# ── LLM hypothesis generation ────────────────────────────────────────────────

def _build_prompt(
    domain: str,
    context: dict,
    analytics: dict | None,
    viral: dict | None,
    count: int,
    parent_id: str | None,
    generation: int,
) -> str:
    domain_ctx = _DOMAIN_CONTEXT.get(domain, f"the {domain} domain")
    data_section = ""

    if analytics:
        data_section += f"""
Real analytics data from this platform ({analytics['total_snapshots']} snapshots):
- Avg engagement rate: {analytics['avg_engagement']}%
- Avg completion rate: {analytics['avg_completion']}%
- Avg CTR:             {analytics['avg_ctr']}%
- Engagement range:    {analytics['min_engagement']}% – {analytics['max_engagement']}%"""

    if viral:
        data_section += f"""
- Avg viral score:     {viral['avg_viral_score']}/100
- Max viral score:     {viral['max_viral_score']}/100 (best performing content)"""

    if data_section:
        data_section = "\n\nData context:" + data_section

    extra_ctx = ""
    if context:
        extra_ctx = f"\nAdditional context provided: {json.dumps(context, ensure_ascii=False)}"

    parent_note = f"\nThis hypothesis is a child of parent_id={parent_id} (generation {generation})." if parent_id else ""

    return f"""You are a research scientist analyzing a short-form video AI platform (TikTok/Reels/Shorts).
Generate exactly {count} testable research hypotheses about {domain_ctx}.{data_section}{extra_ctx}{parent_note}

Rules:
- Each hypothesis must be specific, falsifiable, and measurable.
- Format: return ONLY a JSON array with {count} objects. No markdown, no explanation.
- Each object must have these exact keys:
  "statement": string (the hypothesis, under 120 chars),
  "rationale": string (why this is worth testing, under 150 chars),
  "confidence": float (0.30–0.85, your prior probability it is true),
  "strategic_value": float (0.40–0.95, business impact if confirmed),
  "novelty": float (0.30–0.95, how non-obvious this is),
  "testability": float (0.50–0.95, how easily it can be A/B tested),
  "tags": array of 2–4 strings

Return only the JSON array. No other text."""


def _parse_llm_response(
    raw: str,
    domain: str,
    parent_id: str | None,
    generation: int,
    count: int,
) -> list[GeneratedHypothesis]:
    """Parse Groq response into GeneratedHypothesis list."""
    raw = raw.strip()
    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("Expected JSON array")

    results: list[GeneratedHypothesis] = []
    for item in data[:count]:
        results.append(
            GeneratedHypothesis(
                hypothesis_id=str(uuid.uuid4()),
                parent_id=parent_id,
                domain=domain,
                statement=str(item.get("statement", ""))[:200],
                rationale=str(item.get("rationale", ""))[:300],
                confidence=float(item.get("confidence", 0.55)),
                strategic_value=float(item.get("strategic_value", 0.60)),
                novelty=float(item.get("novelty", 0.55)),
                testability=float(item.get("testability", 0.65)),
                generation=generation,
                tags=list(item.get("tags", [domain]))[:4],
                source="llm" if not (
                    item.get("_analytics_grounded")
                ) else "data_grounded",
            )
        )
    return results


def _template_fallback(
    domain: str,
    context: dict,
    parent_id: str | None,
    generation: int,
    count: int,
) -> list[GeneratedHypothesis]:
    """Deterministic fallback when Groq is unavailable."""
    templates = [
        (
            f"Increasing {context.get('resource', 'attention')} allocation in {domain} reduces response latency by ≥15%.",
            "Resource bottlenecks are the primary latency driver in this domain.",
            0.62, 0.70, 0.50, 0.80,
        ),
        (
            f"Videos with completion_rate > 70% generate 2× more recommendations in the {domain} domain.",
            "Platform algorithm rewards completion as a proxy for quality.",
            0.71, 0.85, 0.55, 0.90,
        ),
        (
            f"A/B testing hook style in the first 3 seconds produces effect_size > 0.4 on viral score.",
            "Hook is the highest-leverage variable for early retention.",
            0.68, 0.80, 0.60, 0.85,
        ),
        (
            f"Recursive self-optimization of {domain} strategy converges within 4 generations.",
            "Meta-learning reduces exploration cost in stable environments.",
            0.50, 0.75, 0.80, 0.60,
        ),
    ]

    results: list[GeneratedHypothesis] = []
    for i in range(min(count, len(templates))):
        stmt, rat, conf, sv, nov, tst = templates[i]
        results.append(
            GeneratedHypothesis(
                hypothesis_id=str(uuid.uuid4()),
                parent_id=parent_id,
                domain=domain,
                statement=stmt,
                rationale=rat,
                confidence=max(0.30, conf - generation * 0.04),
                strategic_value=sv,
                novelty=min(0.95, nov + generation * 0.06),
                testability=max(0.40, tst - generation * 0.03),
                generation=generation,
                tags=[domain, f"gen-{generation}", "template"],
                source="template",
            )
        )
    return results


# ── Public synchronous API ───────────────────────────────────────────────────

def generate(
    domain: str,
    context: dict[str, Any],
    parent_id: str | None = None,
    generation: int = 0,
    count: int = 3,
    analytics: dict | None = None,
    viral: dict | None = None,
) -> list[GeneratedHypothesis]:
    """
    Synchronous entry point. Calls Groq when possible, falls back to templates.
    For data-grounded generation, prefer generate_async().
    """
    count = min(count, 5)
    api_key = os.getenv("GROQ_API_KEY", "")

    if not api_key:
        return _template_fallback(domain, context, parent_id, generation, count)

    try:
        from groq import Groq
        client = Groq(api_key=api_key)
        prompt = _build_prompt(domain, context, analytics, viral, count, parent_id, generation)
        response = client.chat.completions.create(
            model=_GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=1024,
        )
        raw = response.choices[0].message.content
        hypotheses = _parse_llm_response(raw, domain, parent_id, generation, count)

        # Mark as data_grounded when real analytics were used
        if analytics or viral:
            for h in hypotheses:
                h.source = "data_grounded"

        return hypotheses

    except Exception as exc:
        logger.warning("Groq hypothesis generation failed (%s) — using template fallback.", exc)
        return _template_fallback(domain, context, parent_id, generation, count)


# ── Public async API (preferred) ─────────────────────────────────────────────

async def generate_async(
    domain: str,
    context: dict[str, Any],
    parent_id: str | None = None,
    generation: int = 0,
    count: int = 3,
) -> list[GeneratedHypothesis]:
    """
    Async entry point — loads real analytics/viral data before calling Groq.
    This is the production path.
    """
    analytics = await _load_analytics_context()
    viral     = await _load_viral_score_context()
    return generate(domain, context, parent_id, generation, count, analytics, viral)
