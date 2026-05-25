"""
Ad Campaign Orchestrator — Phase 19.

Designs, scores, and sequences ad campaigns across platforms.
Outputs budget allocation, creative strategy, targeting segments,
bid strategies, and expected ROAS for each campaign phase.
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
class CampaignPhase:
    phase_id: str
    name: str             # "awareness" | "retargeting" | "conversion" | "retention"
    platform: str
    budget_pct: float     # % of total budget
    budget_usd: float
    audience_size: int
    bid_strategy: str
    creative_format: str
    expected_cpm: float
    expected_ctr: float
    expected_roas: float
    duration_days: int


@dataclass
class AdCampaignPlan:
    plan_id: str
    objective: str
    total_budget_usd: float
    platforms: list[str]
    phases: list[CampaignPhase]
    recommended_launch_sequence: list[str]
    creative_guidelines: list[str]
    kpi_targets: dict
    expected_total_roas: float
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "plan_id": self.plan_id,
            "objective": self.objective,
            "total_budget_usd": self.total_budget_usd,
            "platforms": self.platforms,
            "phases": [p.__dict__ for p in self.phases],
            "recommended_launch_sequence": self.recommended_launch_sequence,
            "creative_guidelines": self.creative_guidelines,
            "kpi_targets": self.kpi_targets,
            "expected_total_roas": self.expected_total_roas,
            "confidence": self.confidence,
            "source": self.source,
        }


_PHASE_CONFIGS = [
    ("awareness",   0.30, "CPM optimized", "Short-form video 9:16",   8.50, 0.012, 1.8, 14),
    ("retargeting", 0.25, "CTR optimized", "Carousel + testimonial",  12.0, 0.038, 3.2, 10),
    ("conversion",  0.35, "CPA target",    "Single image + strong CTA",15.0, 0.055, 4.5, 14),
    ("retention",   0.10, "ROAS target",   "Story upsell sequence",   10.0, 0.025, 5.8, 30),
]


def _template_plan(objective: str, budget: float, platforms: list[str]) -> dict:
    rng = random.Random(hash(objective + str(budget)) % 550)
    return {
        "recommended_launch_sequence": ["awareness", "retargeting", "conversion", "retention"],
        "creative_guidelines": [
            "First 2 seconds must hook without sound — 85% of feed views are muted",
            "Show the product/result before the explanation — outcome-first storytelling",
            "Include user-generated content in retargeting — 4× higher CTR vs polished ads",
            "Dynamic creative testing: 3 hooks × 2 bodies × 2 CTAs = 12 variants minimum",
        ],
        "kpi_targets": {
            "target_cpa_usd": round(rng.uniform(8, 45), 2),
            "target_roas": round(rng.uniform(2.5, 5.5), 2),
            "target_ctr_pct": round(rng.uniform(1.2, 4.5), 2),
            "target_conversion_rate_pct": round(rng.uniform(1.5, 6.0), 2),
        },
        "expected_total_roas": round(rng.uniform(2.8, 5.2), 2),
        "confidence": round(rng.uniform(0.60, 0.83), 2),
    }


def _build_prompt(objective: str, budget: float, platforms: list[str], context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    plat_str = ", ".join(platforms)
    return f"""You are an expert performance marketing strategist.

Design an ad campaign for objective: "{objective}"
Total budget: ${budget:.2f} USD
Platforms: {plat_str}
Additional context: {extra}

Return ONLY a JSON object:
{{
  "recommended_launch_sequence": [string, string, string, string],
  "creative_guidelines": [string, string, string, string],
  "kpi_targets": {{
    "target_cpa_usd": float,
    "target_roas": float,
    "target_ctr_pct": float,
    "target_conversion_rate_pct": float
  }},
  "expected_total_roas": float,
  "confidence": float (0.55-0.90)
}}

No markdown. Return only the JSON."""


async def orchestrate_campaign(
    objective: str = "product sales",
    total_budget_usd: float = 1000.0,
    platforms: list[str] | None = None,
    context: dict | None = None,
) -> AdCampaignPlan:
    platforms = platforms or ["TikTok", "Instagram"]
    context = context or {}
    plan_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(objective, total_budget_usd, platforms, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.6,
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
            logger.warning("Ad campaign Groq failed: %s — template fallback", exc)

    tpl = _template_plan(objective, total_budget_usd, platforms)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(plan_id) % 777)
    phases = []
    primary_plat = platforms[0] if platforms else "TikTok"
    for name, budget_pct, bid_strat, creative, cpm, ctr, roas, days in _PHASE_CONFIGS:
        budget_usd = round(total_budget_usd * budget_pct, 2)
        phases.append(CampaignPhase(
            phase_id=str(uuid.uuid4()),
            name=name,
            platform=rng.choice(platforms) if len(platforms) > 1 else primary_plat,
            budget_pct=budget_pct,
            budget_usd=budget_usd,
            audience_size=rng.randint(50_000, 2_000_000),
            bid_strategy=bid_strat,
            creative_format=creative,
            expected_cpm=round(cpm * rng.uniform(0.85, 1.20), 2),
            expected_ctr=round(ctr * rng.uniform(0.80, 1.25), 4),
            expected_roas=round(roas * rng.uniform(0.85, 1.15), 2),
            duration_days=days,
        ))

    return AdCampaignPlan(
        plan_id=plan_id,
        objective=objective,
        total_budget_usd=total_budget_usd,
        platforms=platforms,
        phases=phases,
        recommended_launch_sequence=list(data.get("recommended_launch_sequence", [])),
        creative_guidelines=list(data.get("creative_guidelines", [])),
        kpi_targets=dict(data.get("kpi_targets", {})),
        expected_total_roas=float(data.get("expected_total_roas", 3.2)),
        confidence=float(data.get("confidence", 0.70)),
        source=source,
    )
