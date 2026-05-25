"""
Large-Scale Operational Strategy Network — Phase 20.

Maps and optimizes large-scale operational strategy across enterprise
networks: strategic initiative portfolios, resource contention resolution,
cross-unit priority alignment, and OKR cascade modeling.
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
class StrategicInitiative:
    initiative_id: str
    name: str
    priority: str          # "critical" | "high" | "medium" | "low"
    status: str            # "active" | "planning" | "blocked" | "completed"
    owner_unit: str
    resource_demand: float  # 0-1
    strategic_value: float  # 0-1
    timeline_weeks: int
    dependencies: list[str]
    risk_level: float       # 0-1


@dataclass
class OperationalStrategyNetwork:
    network_id: str
    organization: str
    initiatives: list[StrategicInitiative]
    portfolio_health: float          # 0-1
    resource_contention_score: float # 0-1 (high = bad)
    strategic_alignment_score: float # 0-1
    okr_cascade_efficiency: float    # 0-1
    critical_path: list[str]
    contention_resolution: list[str]
    priority_conflicts: list[str]
    recommended_portfolio_actions: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "network_id": self.network_id,
            "organization": self.organization,
            "initiatives": [i.__dict__ for i in self.initiatives],
            "portfolio_health": self.portfolio_health,
            "resource_contention_score": self.resource_contention_score,
            "strategic_alignment_score": self.strategic_alignment_score,
            "okr_cascade_efficiency": self.okr_cascade_efficiency,
            "critical_path": self.critical_path,
            "contention_resolution": self.contention_resolution,
            "priority_conflicts": self.priority_conflicts,
            "recommended_portfolio_actions": self.recommended_portfolio_actions,
            "confidence": self.confidence,
            "source": self.source,
        }


_INIT_TEMPLATES = [
    ("Platform Scalability Upgrade",    "critical", "Engineering",  0.80, 0.90, 12),
    ("New Market Expansion Campaign",   "high",     "Marketing",    0.60, 0.82, 8),
    ("AI Intelligence Layer V2",        "high",     "Data/AI",      0.70, 0.88, 16),
    ("Customer Retention Program",      "medium",   "Product",      0.45, 0.75, 6),
    ("Operational Cost Optimization",   "medium",   "Operations",   0.35, 0.65, 10),
    ("Partner Ecosystem Development",   "low",      "Business Dev", 0.25, 0.60, 20),
]


def _template_network(organization: str) -> dict:
    rng = random.Random(hash(organization) % 430)
    return {
        "portfolio_health": round(rng.uniform(0.48, 0.82), 3),
        "resource_contention_score": round(rng.uniform(0.25, 0.68), 3),
        "strategic_alignment_score": round(rng.uniform(0.50, 0.88), 3),
        "okr_cascade_efficiency": round(rng.uniform(0.40, 0.80), 3),
        "critical_path": ["Platform Scalability Upgrade", "AI Intelligence Layer V2", "New Market Expansion Campaign"],
        "contention_resolution": [
            "Defer 'Partner Ecosystem Development' by 6 weeks to free Engineering capacity",
            "Assign dedicated AI team to V2 — isolate from support rotation",
            "Parallelize Marketing and Product initiatives — no shared dependencies",
        ],
        "priority_conflicts": [
            "Engineering simultaneously owns two critical-path initiatives",
            "Marketing OKR contradicts retention-focus Product OKR for Q3",
        ],
        "recommended_portfolio_actions": [
            "Kill or park lowest-value initiative to reduce WIP below 5 per unit",
            "Implement weekly portfolio review with priority arbitration authority",
            "Create resource buffer (15% slack) for unplanned critical work",
        ],
        "confidence": round(rng.uniform(0.63, 0.86), 2),
    }


def _build_prompt(organization: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an enterprise portfolio and operational strategy expert.

Analyze the operational strategy network for "{organization}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "portfolio_health": float (0-1),
  "resource_contention_score": float (0-1),
  "strategic_alignment_score": float (0-1),
  "okr_cascade_efficiency": float (0-1),
  "critical_path": [string, string, string],
  "contention_resolution": [string, string, string],
  "priority_conflicts": [string, string],
  "recommended_portfolio_actions": [string, string, string],
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def map_strategy_network(
    organization: str = "Enterprise Corp",
    context: dict | None = None,
) -> OperationalStrategyNetwork:
    context = context or {}
    network_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(organization, context)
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
            logger.warning("Strategy network Groq failed: %s — template fallback", exc)

    tpl = _template_network(organization)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(network_id) % 340)
    priorities = ["critical", "high", "medium", "low"]
    statuses = ["active", "planning", "blocked"]
    initiatives = []
    for name, priority, owner, res_demand, strat_val, weeks in _INIT_TEMPLATES:
        initiatives.append(StrategicInitiative(
            initiative_id=str(uuid.uuid4()),
            name=name,
            priority=priority,
            status=rng.choice(statuses),
            owner_unit=owner,
            resource_demand=round(res_demand * rng.uniform(0.85, 1.15), 3),
            strategic_value=round(strat_val * rng.uniform(0.90, 1.10), 3),
            timeline_weeks=weeks,
            dependencies=[f"Initiative-{rng.randint(1,3)}" for _ in range(rng.randint(0, 2))],
            risk_level=round(rng.uniform(0.15, 0.70), 3),
        ))

    return OperationalStrategyNetwork(
        network_id=network_id,
        organization=organization,
        initiatives=initiatives,
        portfolio_health=float(data.get("portfolio_health", 0.62)),
        resource_contention_score=float(data.get("resource_contention_score", 0.42)),
        strategic_alignment_score=float(data.get("strategic_alignment_score", 0.68)),
        okr_cascade_efficiency=float(data.get("okr_cascade_efficiency", 0.58)),
        critical_path=list(data.get("critical_path", [])),
        contention_resolution=list(data.get("contention_resolution", [])),
        priority_conflicts=list(data.get("priority_conflicts", [])),
        recommended_portfolio_actions=list(data.get("recommended_portfolio_actions", [])),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
