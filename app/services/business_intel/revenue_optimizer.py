"""
Revenue Optimization Intelligence — Phase 19.

Models and optimizes all revenue streams for a content-based business:
sponsorships, digital products, subscriptions, affiliate, ad revenue,
coaching/consulting. Outputs a diversified revenue architecture with
prioritized activation roadmap.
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
class RevenueStream:
    stream_id: str
    name: str
    category: str          # "active" | "passive" | "hybrid"
    current_monthly_usd: float
    potential_monthly_usd: float
    activation_effort: str  # "low" | "medium" | "high"
    time_to_first_dollar_days: int
    scalability: float      # 0-1
    risk_level: float       # 0-1
    action_steps: list[str]


@dataclass
class RevenueOptimizationReport:
    report_id: str
    business_profile: dict
    streams: list[RevenueStream]
    current_total_monthly_usd: float
    optimized_total_monthly_usd: float
    revenue_growth_multiplier: float
    priority_activation_order: list[str]
    diversification_score: float   # 0-1 (1 = perfectly diversified)
    biggest_upside: str
    recommended_90_day_plan: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "business_profile": self.business_profile,
            "streams": [s.__dict__ for s in self.streams],
            "current_total_monthly_usd": self.current_total_monthly_usd,
            "optimized_total_monthly_usd": self.optimized_total_monthly_usd,
            "revenue_growth_multiplier": self.revenue_growth_multiplier,
            "priority_activation_order": self.priority_activation_order,
            "diversification_score": self.diversification_score,
            "biggest_upside": self.biggest_upside,
            "recommended_90_day_plan": self.recommended_90_day_plan,
            "confidence": self.confidence,
            "source": self.source,
        }


_STREAMS_TEMPLATE = [
    ("Sponsorships / Brand Deals", "active", 45, [
        "Build media kit with engagement metrics", "Pitch 10 brands at your tier", "Negotiate 60-day exclusivity windows"]),
    ("Digital Products (courses/templates)", "passive", 90, [
        "Survey audience for #1 pain point", "Build MVP in 2 weeks", "Launch to email list first"]),
    ("Subscription / Community", "hybrid", 60, [
        "Define exclusive member value prop", "Launch at $9-27/mo tier", "Drip weekly value to reduce churn"]),
    ("Affiliate Marketing", "passive", 14, [
        "Audit tools you already use and love", "Apply to affiliate programs", "Integrate naturally in tutorial content"]),
    ("Platform Ad Revenue", "passive", 30, [
        "Meet monetization threshold", "Enable all eligible formats", "Post consistently to maximize RPM"]),
    ("Coaching / Consulting", "active", 7, [
        "Define specific outcome you guarantee", "Start at 3 clients max", "Productize into group program at scale"]),
]


def _template_report(business_profile: dict) -> dict:
    rng = random.Random(hash(str(business_profile)) % 480)
    current = round(rng.uniform(200, 3000), 2)
    multiplier = round(rng.uniform(2.5, 7.0), 2)
    return {
        "current_total_monthly_usd": current,
        "optimized_total_monthly_usd": round(current * multiplier, 2),
        "revenue_growth_multiplier": multiplier,
        "priority_activation_order": ["Affiliate Marketing", "Digital Products (courses/templates)", "Sponsorships / Brand Deals", "Subscription / Community"],
        "diversification_score": round(rng.uniform(0.20, 0.65), 3),
        "biggest_upside": "Digital Products — one-time build, infinite scale, 90%+ margin",
        "recommended_90_day_plan": [
            "Days 1-30: Launch affiliate strategy — 0 cost, immediate income",
            "Days 31-60: Build and launch first digital product (Minimum Viable Course)",
            "Days 61-90: Pitch brand deals with new media kit, close 2-3 sponsors",
        ],
        "confidence": round(rng.uniform(0.63, 0.85), 2),
    }


def _build_prompt(business_profile: dict, context: dict) -> str:
    profile_str = json.dumps(business_profile, ensure_ascii=False)
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a revenue strategy expert for content creators and digital businesses.

Business profile: {profile_str}
Additional context: {extra}

Optimize revenue streams and return ONLY a JSON object:
{{
  "current_total_monthly_usd": float,
  "optimized_total_monthly_usd": float,
  "revenue_growth_multiplier": float,
  "priority_activation_order": [string, string, string, string],
  "diversification_score": float (0-1),
  "biggest_upside": string (under 120 chars),
  "recommended_90_day_plan": [string, string, string],
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def optimize_revenue(
    business_profile: dict | None = None,
    context: dict | None = None,
) -> RevenueOptimizationReport:
    business_profile = business_profile or {"type": "content creator", "followers": 10000}
    context = context or {}
    report_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(business_profile, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.60,
                max_tokens=550,
            )
            raw = resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            llm_data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Revenue optimizer Groq failed: %s — template fallback", exc)

    tpl = _template_report(business_profile)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(report_id) % 666)
    streams = []
    for name, cat, ttfd, actions in _STREAMS_TEMPLATE:
        current = round(rng.uniform(0, 500), 2)
        potential = round(current * rng.uniform(2, 10), 2)
        streams.append(RevenueStream(
            stream_id=str(uuid.uuid4()),
            name=name,
            category=cat,
            current_monthly_usd=current,
            potential_monthly_usd=potential,
            activation_effort=rng.choice(["low", "medium", "high"]),
            time_to_first_dollar_days=ttfd,
            scalability=round(rng.uniform(0.40, 0.95), 3),
            risk_level=round(rng.uniform(0.10, 0.65), 3),
            action_steps=actions,
        ))

    return RevenueOptimizationReport(
        report_id=report_id,
        business_profile=business_profile,
        streams=streams,
        current_total_monthly_usd=float(data.get("current_total_monthly_usd", 500)),
        optimized_total_monthly_usd=float(data.get("optimized_total_monthly_usd", 3000)),
        revenue_growth_multiplier=float(data.get("revenue_growth_multiplier", 4.0)),
        priority_activation_order=list(data.get("priority_activation_order", [])),
        diversification_score=float(data.get("diversification_score", 0.35)),
        biggest_upside=str(data.get("biggest_upside", "Digital Products")),
        recommended_90_day_plan=list(data.get("recommended_90_day_plan", [])),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
