"""
Strategic Future-State Simulator — Phase 18.

Runs multi-scenario forward simulations of strategic decisions,
modeling how content strategy choices compound over time
across growth, engagement, and monetization dimensions.
"""
from __future__ import annotations
import uuid
import json
import logging
import os
import random
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)
_GROQ_MODEL = "llama3-8b-8192"


@dataclass
class FutureStateScenario:
    scenario_id: str
    label: str           # "optimistic" | "base" | "pessimistic" | "disruptive"
    horizon_days: int
    projected_followers: int
    projected_avg_views: int
    projected_revenue_usd: float
    viral_event_probability: float
    strategy_adjustments: list[str]
    risk_factors: list[str]
    probability_weight: float   # 0-1, sum across scenarios ≈ 1


@dataclass
class FutureStateSimulation:
    simulation_id: str
    current_state: dict
    horizon_days: int
    scenarios: list[FutureStateScenario]
    recommended_scenario: str
    critical_decision_points: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "simulation_id": self.simulation_id,
            "current_state": self.current_state,
            "horizon_days": self.horizon_days,
            "scenarios": [s.__dict__ for s in self.scenarios],
            "recommended_scenario": self.recommended_scenario,
            "critical_decision_points": self.critical_decision_points,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_scenarios(current_state: dict, horizon_days: int) -> list[dict]:
    rng = random.Random(hash(str(current_state)) % 750)
    base_followers = int(current_state.get("current_followers", 10_000))
    base_views = int(current_state.get("avg_views", 5_000))

    return [
        {
            "label": "optimistic",
            "projected_followers": int(base_followers * rng.uniform(2.8, 5.0)),
            "projected_avg_views": int(base_views * rng.uniform(3.0, 6.0)),
            "projected_revenue_usd": round(rng.uniform(800, 4000), 2),
            "viral_event_probability": round(rng.uniform(0.25, 0.55), 3),
            "strategy_adjustments": ["Post 2× daily at peak hours", "Run 30-day niche consistency sprint", "Activate collaboration outreach"],
            "risk_factors": ["Platform algorithm change", "Content quality drop under volume pressure"],
            "probability_weight": 0.25,
        },
        {
            "label": "base",
            "projected_followers": int(base_followers * rng.uniform(1.4, 2.2)),
            "projected_avg_views": int(base_views * rng.uniform(1.5, 2.5)),
            "projected_revenue_usd": round(rng.uniform(250, 1200), 2),
            "viral_event_probability": round(rng.uniform(0.10, 0.25), 3),
            "strategy_adjustments": ["Maintain current cadence", "A/B test hook styles", "Optimize posting schedule"],
            "risk_factors": ["Audience fatigue", "Niche saturation increase"],
            "probability_weight": 0.50,
        },
        {
            "label": "pessimistic",
            "projected_followers": int(base_followers * rng.uniform(0.85, 1.2)),
            "projected_avg_views": int(base_views * rng.uniform(0.60, 1.0)),
            "projected_revenue_usd": round(rng.uniform(30, 200), 2),
            "viral_event_probability": round(rng.uniform(0.02, 0.10), 3),
            "strategy_adjustments": ["Pivot to adjacent niche", "Focus on quality over quantity", "Rebuild engagement foundation"],
            "risk_factors": ["Significant algorithm demotion", "Creator burnout", "Market shift"],
            "probability_weight": 0.20,
        },
        {
            "label": "disruptive",
            "projected_followers": int(base_followers * rng.uniform(8.0, 20.0)),
            "projected_avg_views": int(base_views * rng.uniform(10.0, 30.0)),
            "projected_revenue_usd": round(rng.uniform(5000, 50000), 2),
            "viral_event_probability": round(rng.uniform(0.60, 0.90), 3),
            "strategy_adjustments": ["Capitalize on viral moment immediately", "Scale production capacity fast", "Secure brand partnerships within 72h"],
            "risk_factors": ["Infrastructure not ready for scale", "Reputation management under spotlight", "Copycat saturation"],
            "probability_weight": 0.05,
        },
    ]


def _build_prompt(current_state: dict, horizon_days: int, context: dict) -> str:
    state_str = json.dumps(current_state, ensure_ascii=False)
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a strategic growth analyst for a short-form video creator.

Current creator state: {state_str}
Simulation horizon: {horizon_days} days
Additional context: {extra}

Simulate 4 scenarios: optimistic, base, pessimistic, disruptive.
Return ONLY a JSON object:
{{
  "recommended_scenario": string ("optimistic"|"base"|"pessimistic"|"disruptive"),
  "critical_decision_points": [string, string, string],
  "confidence": float (0.50-0.88)
}}

No markdown. Return only the JSON."""


async def simulate_future(
    current_state: dict,
    horizon_days: int = 90,
    context: dict | None = None,
) -> FutureStateSimulation:
    context = context or {}
    sim_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(current_state, horizon_days, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.65,
                max_tokens=400,
            )
            raw = resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            llm_data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Future state Groq failed: %s — template fallback", exc)

    scenario_dicts = _template_scenarios(current_state, horizon_days)
    scenarios = [
        FutureStateScenario(
            scenario_id=str(uuid.uuid4()),
            label=s["label"],
            horizon_days=horizon_days,
            projected_followers=s["projected_followers"],
            projected_avg_views=s["projected_avg_views"],
            projected_revenue_usd=s["projected_revenue_usd"],
            viral_event_probability=s["viral_event_probability"],
            strategy_adjustments=s["strategy_adjustments"],
            risk_factors=s["risk_factors"],
            probability_weight=s["probability_weight"],
        )
        for s in scenario_dicts
    ]

    return FutureStateSimulation(
        simulation_id=sim_id,
        current_state=current_state,
        horizon_days=horizon_days,
        scenarios=scenarios,
        recommended_scenario=str(llm_data.get("recommended_scenario", "base")),
        critical_decision_points=list(llm_data.get("critical_decision_points", [
            "Posting frequency decision at day 14",
            "Niche pivot evaluation at day 45",
            "Monetization activation threshold at 50K followers",
        ])),
        confidence=float(llm_data.get("confidence", 0.68)),
        source=source,
    )
