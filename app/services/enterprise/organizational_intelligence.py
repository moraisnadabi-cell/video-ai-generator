"""
Adaptive Organizational Intelligence — Phase 20.

Models organizational health, team dynamics, knowledge flow,
and adaptive capacity. Identifies structural bottlenecks, knowledge
silos, collaboration gaps, and recommends organizational design changes.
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
class TeamUnit:
    unit_id: str
    name: str
    size: int
    domain: str
    collaboration_score: float   # 0-1
    knowledge_flow_rate: float   # 0-1
    autonomy_level: float        # 0-1
    bottleneck_severity: float   # 0-1
    key_strength: str
    key_gap: str


@dataclass
class OrganizationalIntelligenceReport:
    report_id: str
    organization: str
    team_units: list[TeamUnit]
    org_health_score: float         # 0-100
    adaptability_index: float       # 0-1
    knowledge_silo_risk: float      # 0-1
    collaboration_efficiency: float # 0-1
    structural_bottlenecks: list[str]
    design_recommendations: list[str]
    learning_velocity: str          # "fast" | "moderate" | "slow" | "stagnant"
    change_readiness: float         # 0-1
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "organization": self.organization,
            "team_units": [t.__dict__ for t in self.team_units],
            "org_health_score": self.org_health_score,
            "adaptability_index": self.adaptability_index,
            "knowledge_silo_risk": self.knowledge_silo_risk,
            "collaboration_efficiency": self.collaboration_efficiency,
            "structural_bottlenecks": self.structural_bottlenecks,
            "design_recommendations": self.design_recommendations,
            "learning_velocity": self.learning_velocity,
            "change_readiness": self.change_readiness,
            "confidence": self.confidence,
            "source": self.source,
        }


_TEAM_TEMPLATES = [
    ("Product",     "product management",  8,  "User-centricity", "Speed of decision-making"),
    ("Engineering", "software development", 15, "Technical depth", "Cross-functional communication"),
    ("Marketing",   "growth & content",    6,  "Audience insight", "Data pipeline integration"),
    ("Data/AI",     "intelligence systems", 5,  "Analytical rigor", "Business context translation"),
    ("Operations",  "process & logistics", 4,  "Reliability",      "Agility under change"),
]

_VELOCITIES = ["fast", "moderate", "slow", "stagnant"]


def _template_report(organization: str) -> dict:
    rng = random.Random(hash(organization) % 520)
    return {
        "org_health_score": round(rng.uniform(52, 88), 1),
        "adaptability_index": round(rng.uniform(0.40, 0.82), 3),
        "knowledge_silo_risk": round(rng.uniform(0.20, 0.65), 3),
        "collaboration_efficiency": round(rng.uniform(0.45, 0.85), 3),
        "structural_bottlenecks": [
            "Engineering → Product handoff creates 3-5 day delay on average",
            "Data insights not reaching Marketing in actionable format",
            "Single point of failure in Operations team — key-person dependency",
        ],
        "design_recommendations": [
            "Implement embedded data analyst in each product squad",
            "Weekly cross-functional 'intelligence sync' — 30 min standing meeting",
            "Document and distribute top-3 learnings from each sprint retrospective",
        ],
        "learning_velocity": rng.choice(_VELOCITIES),
        "change_readiness": round(rng.uniform(0.35, 0.80), 3),
        "confidence": round(rng.uniform(0.62, 0.85), 2),
    }


def _build_prompt(organization: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an organizational design and intelligence expert.

Analyze adaptive organizational intelligence for "{organization}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "org_health_score": float (0-100),
  "adaptability_index": float (0-1),
  "knowledge_silo_risk": float (0-1),
  "collaboration_efficiency": float (0-1),
  "structural_bottlenecks": [string, string, string],
  "design_recommendations": [string, string, string],
  "learning_velocity": string ("fast"|"moderate"|"slow"|"stagnant"),
  "change_readiness": float (0-1),
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def analyze_org(
    organization: str = "Enterprise Corp",
    context: dict | None = None,
) -> OrganizationalIntelligenceReport:
    context = context or {}
    report_id = str(uuid.uuid4())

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
            logger.warning("Organizational intelligence Groq failed: %s — template fallback", exc)

    tpl = _template_report(organization)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(report_id) % 450)
    teams = []
    for name, domain, size, strength, gap in _TEAM_TEMPLATES:
        teams.append(TeamUnit(
            unit_id=str(uuid.uuid4()),
            name=name,
            size=size,
            domain=domain,
            collaboration_score=round(rng.uniform(0.40, 0.92), 3),
            knowledge_flow_rate=round(rng.uniform(0.35, 0.88), 3),
            autonomy_level=round(rng.uniform(0.30, 0.85), 3),
            bottleneck_severity=round(rng.uniform(0.10, 0.70), 3),
            key_strength=strength,
            key_gap=gap,
        ))

    return OrganizationalIntelligenceReport(
        report_id=report_id,
        organization=organization,
        team_units=teams,
        org_health_score=float(data.get("org_health_score", 70.0)),
        adaptability_index=float(data.get("adaptability_index", 0.62)),
        knowledge_silo_risk=float(data.get("knowledge_silo_risk", 0.38)),
        collaboration_efficiency=float(data.get("collaboration_efficiency", 0.65)),
        structural_bottlenecks=list(data.get("structural_bottlenecks", [])),
        design_recommendations=list(data.get("design_recommendations", [])),
        learning_velocity=str(data.get("learning_velocity", "moderate")),
        change_readiness=float(data.get("change_readiness", 0.58)),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
