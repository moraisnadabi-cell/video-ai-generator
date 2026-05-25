"""
Creator Ecosystem Modeler — Phase 18.

Models the competitive and collaborative dynamics of the creator ecosystem:
niche saturation, creator growth trajectories, collaboration opportunities,
and competitive threat assessment.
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
class CreatorProfile:
    creator_id: str
    archetype: str           # "rising star" | "established" | "niche expert" | "viral machine"
    estimated_followers: int
    growth_rate_monthly: float  # percent
    niche_overlap: float        # 0-1 with target niche
    threat_level: float         # 0-1
    collaboration_score: float  # 0-1


@dataclass
class EcosystemModelResult:
    model_id: str
    niche: str
    platform: str
    saturation_score: float       # 0-1 (1 = fully saturated)
    opportunity_score: float      # 0-1
    total_active_creators: int
    competitor_profiles: list[CreatorProfile]
    growth_trajectory: str        # "explosive" | "steady" | "plateau" | "declining"
    best_differentiation_angles: list[str]
    collaboration_opportunities: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "model_id": self.model_id,
            "niche": self.niche,
            "platform": self.platform,
            "saturation_score": self.saturation_score,
            "opportunity_score": self.opportunity_score,
            "total_active_creators": self.total_active_creators,
            "competitor_profiles": [p.__dict__ for p in self.competitor_profiles],
            "growth_trajectory": self.growth_trajectory,
            "best_differentiation_angles": self.best_differentiation_angles,
            "collaboration_opportunities": self.collaboration_opportunities,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_ecosystem(niche: str, platform: str) -> dict:
    seed = hash(niche + platform) % 700
    rng = random.Random(seed)
    trajectories = ["explosive", "steady", "plateau", "declining"]
    sat = round(rng.uniform(0.30, 0.85), 3)
    return {
        "saturation_score": sat,
        "opportunity_score": round(1.0 - sat + rng.uniform(-0.1, 0.1), 3),
        "total_active_creators": rng.randint(1200, 48000),
        "growth_trajectory": rng.choice(trajectories),
        "best_differentiation_angles": [
            f"Ultra-specific sub-niche within {niche}",
            "Behind-the-scenes authentic storytelling",
            "Educational + entertainment hybrid format",
        ],
        "collaboration_opportunities": [
            f"Cross-promotion with adjacent '{niche}' micro-creators (<100K followers)",
            "Duet/stitch strategy with trending competitor content",
            "Brand deal bundling with 3-5 niche complementary creators",
        ],
        "confidence": round(rng.uniform(0.62, 0.84), 2),
    }


def _build_prompt(niche: str, platform: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an expert in creator economy dynamics on {platform}.

Model the creator ecosystem for the niche: "{niche}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "saturation_score": float (0-1),
  "opportunity_score": float (0-1),
  "total_active_creators": int,
  "growth_trajectory": string ("explosive"|"steady"|"plateau"|"declining"),
  "best_differentiation_angles": [string, string, string],
  "collaboration_opportunities": [string, string, string],
  "confidence": float (0.55-0.90)
}}

No markdown. Return only the JSON."""


async def model_ecosystem(niche: str, platform: str = "TikTok", context: dict | None = None) -> EcosystemModelResult:
    context = context or {}
    model_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(niche, platform, context)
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
            data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Creator ecosystem Groq failed: %s — template fallback", exc)

    data = data or _template_ecosystem(niche, platform)

    # Generate synthetic competitor profiles
    rng = random.Random(hash(niche) % 999)
    archetypes = ["rising star", "established", "niche expert", "viral machine"]
    competitors = []
    for i in range(4):
        competitors.append(CreatorProfile(
            creator_id=str(uuid.uuid4()),
            archetype=archetypes[i % len(archetypes)],
            estimated_followers=rng.randint(5_000, 500_000),
            growth_rate_monthly=round(rng.uniform(1.5, 18.0), 2),
            niche_overlap=round(rng.uniform(0.40, 0.95), 3),
            threat_level=round(rng.uniform(0.20, 0.85), 3),
            collaboration_score=round(rng.uniform(0.25, 0.80), 3),
        ))

    return EcosystemModelResult(
        model_id=model_id,
        niche=niche,
        platform=platform,
        saturation_score=float(data.get("saturation_score", 0.55)),
        opportunity_score=float(data.get("opportunity_score", 0.50)),
        total_active_creators=int(data.get("total_active_creators", 5000)),
        competitor_profiles=competitors,
        growth_trajectory=str(data.get("growth_trajectory", "steady")),
        best_differentiation_angles=list(data.get("best_differentiation_angles", [])),
        collaboration_opportunities=list(data.get("collaboration_opportunities", [])),
        confidence=float(data.get("confidence", 0.70)),
        source=source,
    )
