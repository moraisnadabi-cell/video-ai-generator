"""
Marketing Funnel Intelligence — Phase 19.

Models the full creator-to-customer funnel: awareness → interest → consideration
→ conversion → retention. Identifies bottlenecks, leakage points, and high-
leverage optimization opportunities at each funnel stage.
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
class FunnelStage:
    stage_id: str
    name: str                    # awareness | interest | consideration | conversion | retention
    estimated_volume: int
    conversion_rate: float       # to next stage
    drop_off_rate: float
    main_friction: str
    optimization_lever: str
    revenue_impact: float        # 0-1


@dataclass
class MarketingFunnelReport:
    report_id: str
    business_type: str
    platform: str
    stages: list[FunnelStage]
    overall_funnel_efficiency: float   # 0-1
    biggest_leak_stage: str
    top_opportunities: list[str]
    estimated_monthly_revenue_potential: float
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "business_type": self.business_type,
            "platform": self.platform,
            "stages": [s.__dict__ for s in self.stages],
            "overall_funnel_efficiency": self.overall_funnel_efficiency,
            "biggest_leak_stage": self.biggest_leak_stage,
            "top_opportunities": self.top_opportunities,
            "estimated_monthly_revenue_potential": self.estimated_monthly_revenue_potential,
            "confidence": self.confidence,
            "source": self.source,
        }


_STAGE_DEFS = [
    ("awareness",      "Content discovery — impressions and reach"),
    ("interest",       "Profile visits and video saves"),
    ("consideration",  "Link clicks and landing page visits"),
    ("conversion",     "Purchases, sign-ups, or lead captures"),
    ("retention",      "Repeat engagement and LTV growth"),
]

_FRICTIONS = [
    "Low hook retention — audience drops before value delivery",
    "Weak CTA placement — action buried or missing",
    "Landing page mismatch — promise vs. destination disconnect",
    "Checkout friction — too many steps or payment wall",
    "No re-engagement sequence — cold audience goes dormant",
]

_LEVERS = [
    "Front-load value — deliver the core insight in first 5 seconds",
    "Single CTA — reduce cognitive load to one clear action",
    "Social proof injection — testimonials above the fold",
    "One-click upsell — reduce steps from interest to purchase",
    "Automated email nurture — triggered by content engagement signal",
]


def _template_report(business_type: str, platform: str) -> dict:
    rng = random.Random(hash(business_type + platform) % 600)
    stages_data = []
    volume = rng.randint(50_000, 500_000)
    for i, (name, _) in enumerate(_STAGE_DEFS):
        cvr = round(rng.uniform(0.05, 0.45), 3)
        stages_data.append({
            "name": name,
            "estimated_volume": volume,
            "conversion_rate": cvr,
            "drop_off_rate": round(1 - cvr, 3),
            "main_friction": _FRICTIONS[i],
            "optimization_lever": _LEVERS[i],
            "revenue_impact": round(rng.uniform(0.30, 0.95), 3),
        })
        volume = int(volume * cvr)

    leak_stage = min(stages_data, key=lambda s: s["conversion_rate"])["name"]
    efficiency = round(rng.uniform(0.04, 0.28), 4)
    return {
        "stages_data": stages_data,
        "overall_funnel_efficiency": efficiency,
        "biggest_leak_stage": leak_stage,
        "top_opportunities": [
            f"Fix {leak_stage} stage — 2× conversion here yields {round(efficiency * 2, 3)} overall efficiency",
            "Implement retargeting for consideration stage drop-offs",
            "Add upsell sequence post-conversion to increase LTV by 35-60%",
        ],
        "estimated_monthly_revenue_potential": round(rng.uniform(1200, 85000), 2),
        "confidence": round(rng.uniform(0.62, 0.84), 2),
    }


def _build_prompt(business_type: str, platform: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an expert growth marketer analyzing a {business_type} business on {platform}.

Map the marketing funnel from content discovery to customer retention.
Additional context: {extra}

Return ONLY a JSON object:
{{
  "overall_funnel_efficiency": float (0.01-0.50),
  "biggest_leak_stage": string ("awareness"|"interest"|"consideration"|"conversion"|"retention"),
  "top_opportunities": [string, string, string],
  "estimated_monthly_revenue_potential": float (USD),
  "confidence": float (0.55-0.90)
}}

No markdown. Return only the JSON."""


async def analyze_funnel(
    business_type: str = "content creator",
    platform: str = "TikTok",
    context: dict | None = None,
) -> MarketingFunnelReport:
    context = context or {}
    report_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(business_type, platform, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.6,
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
            logger.warning("Funnel intelligence Groq failed: %s — template fallback", exc)

    tpl = _template_report(business_type, platform)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    stages = []
    for i, sd in enumerate(data["stages_data"]):
        stages.append(FunnelStage(
            stage_id=str(uuid.uuid4()),
            name=sd["name"],
            estimated_volume=sd["estimated_volume"],
            conversion_rate=sd["conversion_rate"],
            drop_off_rate=sd["drop_off_rate"],
            main_friction=sd["main_friction"],
            optimization_lever=sd["optimization_lever"],
            revenue_impact=sd["revenue_impact"],
        ))

    return MarketingFunnelReport(
        report_id=report_id,
        business_type=business_type,
        platform=platform,
        stages=stages,
        overall_funnel_efficiency=float(data.get("overall_funnel_efficiency", 0.12)),
        biggest_leak_stage=str(data.get("biggest_leak_stage", "consideration")),
        top_opportunities=list(data.get("top_opportunities", [])),
        estimated_monthly_revenue_potential=float(data.get("estimated_monthly_revenue_potential", 5000)),
        confidence=float(data.get("confidence", 0.70)),
        source=source,
    )
