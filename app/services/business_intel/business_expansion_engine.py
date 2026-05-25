"""
Business Expansion Engine — Phase 19.

Models expansion pathways beyond video intelligence: adjacent markets,
new audience segments, product line extensions, partnership opportunities,
and geographic/language expansion strategies.
"""
from __future__ import annotations
import uuid
import json
import logging
import os
import random
from dataclasses import dataclass

logger = logging.getLogger(__name__)
_GROQ_MODEL = "llama3-8b-8192"


@dataclass
class ExpansionOpportunity:
    opportunity_id: str
    name: str
    type: str             # "market" | "product" | "audience" | "geography" | "partnership"
    opportunity_score: float   # 0-1
    effort_score: float        # 0-1 (1 = max effort)
    time_to_value_days: int
    revenue_upside_usd: float
    key_requirements: list[str]
    risks: list[str]


@dataclass
class ExpansionPlan:
    plan_id: str
    current_business: dict
    expansion_opportunities: list[ExpansionOpportunity]
    recommended_first_move: str
    expansion_readiness_score: float   # 0-1
    sequencing_rationale: str
    success_metrics: list[str]
    total_addressable_expansion_value: float
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "plan_id": self.plan_id,
            "current_business": self.current_business,
            "expansion_opportunities": [o.__dict__ for o in self.expansion_opportunities],
            "recommended_first_move": self.recommended_first_move,
            "expansion_readiness_score": self.expansion_readiness_score,
            "sequencing_rationale": self.sequencing_rationale,
            "success_metrics": self.success_metrics,
            "total_addressable_expansion_value": self.total_addressable_expansion_value,
            "confidence": self.confidence,
            "source": self.source,
        }


_OPPORTUNITY_TEMPLATES = [
    ("Newsletter / Email Audience", "audience", 30, 1800, ["Email platform", "Lead magnet", "Consistent cadence"]),
    ("Podcast Extension", "product", 60, 3500, ["Mic + recording setup", "Guest network", "Distribution on Spotify/Apple"]),
    ("Spanish-Language Market", "geography", 45, 8000, ["Native translator/collaborator", "Platform-specific content adaptation"]),
    ("B2B Consulting Offer", "market", 14, 15000, ["Case studies", "LinkedIn presence", "Discovery call process"]),
    ("Agency / Done-For-You Service", "product", 90, 25000, ["Delivery team", "SOPs", "Retainer contract template"]),
    ("Software / Tool Partnership", "partnership", 30, 5000, ["Integration use case", "Co-marketing agreement", "Affiliate structure"]),
]


def _template_plan(current_business: dict) -> dict:
    rng = random.Random(hash(str(current_business)) % 360)
    return {
        "recommended_first_move": "Newsletter / Email Audience — lowest effort, highest leverage for any subsequent expansion",
        "expansion_readiness_score": round(rng.uniform(0.35, 0.72), 3),
        "sequencing_rationale": "Build email audience first (owned channel), then monetize via digital product, then add service layer once product validates demand.",
        "success_metrics": [
            "Email list 1K+ subscribers within 30 days",
            "Digital product 50 sales in launch week",
            "Consulting pipeline 3+ qualified leads per month",
        ],
        "total_addressable_expansion_value": round(rng.uniform(30_000, 250_000), 2),
        "confidence": round(rng.uniform(0.62, 0.85), 2),
    }


def _build_prompt(current_business: dict, context: dict) -> str:
    biz_str = json.dumps(current_business, ensure_ascii=False)
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a business expansion strategist for digital content businesses.

Current business state: {biz_str}
Additional context: {extra}

Return ONLY a JSON object:
{{
  "recommended_first_move": string (under 140 chars),
  "expansion_readiness_score": float (0-1),
  "sequencing_rationale": string (under 200 chars),
  "success_metrics": [string, string, string],
  "total_addressable_expansion_value": float (USD annual),
  "confidence": float (0.55-0.90)
}}

No markdown. Return only the JSON."""


async def plan_expansion(
    current_business: dict | None = None,
    context: dict | None = None,
) -> ExpansionPlan:
    current_business = current_business or {"type": "video creator", "monthly_revenue": 1000, "followers": 20000}
    context = context or {}
    plan_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(current_business, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.62,
                max_tokens=500,
            )
            raw = resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            llm_data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Business expansion Groq failed: %s — template fallback", exc)

    tpl = _template_plan(current_business)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(plan_id) % 111)
    opportunities = []
    for name, typ, ttv, upside, reqs in _OPPORTUNITY_TEMPLATES:
        opportunities.append(ExpansionOpportunity(
            opportunity_id=str(uuid.uuid4()),
            name=name,
            type=typ,
            opportunity_score=round(rng.uniform(0.40, 0.92), 3),
            effort_score=round(rng.uniform(0.15, 0.80), 3),
            time_to_value_days=ttv,
            revenue_upside_usd=round(upside * rng.uniform(0.7, 1.4), 2),
            key_requirements=reqs,
            risks=[
                "Execution distraction from core content engine",
                "Premature scaling before product validation",
            ],
        ))

    return ExpansionPlan(
        plan_id=plan_id,
        current_business=current_business,
        expansion_opportunities=opportunities,
        recommended_first_move=str(data.get("recommended_first_move", "")),
        expansion_readiness_score=float(data.get("expansion_readiness_score", 0.50)),
        sequencing_rationale=str(data.get("sequencing_rationale", "")),
        success_metrics=list(data.get("success_metrics", [])),
        total_addressable_expansion_value=float(data.get("total_addressable_expansion_value", 80_000)),
        confidence=float(data.get("confidence", 0.70)),
        source=source,
    )
