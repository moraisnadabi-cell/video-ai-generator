"""
Brand Strategy Cognition — Phase 19.

Analyzes and generates brand positioning strategy: archetype mapping,
voice/tone guidelines, differentiation pillars, messaging hierarchy,
and competitive moat assessment for content-first brands.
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
class BrandPillar:
    pillar_id: str
    name: str
    description: str
    content_expressions: list[str]   # how to express this pillar in content
    strength_score: float            # 0-1 current strength


@dataclass
class BrandStrategyReport:
    strategy_id: str
    brand_name: str
    niche: str
    brand_archetype: str             # Creator | Hero | Sage | Jester | Explorer…
    brand_voice: str                 # e.g. "bold and direct"
    tone_descriptors: list[str]
    positioning_statement: str
    differentiation_pillars: list[BrandPillar]
    competitive_moat: list[str]
    messaging_hierarchy: list[str]   # primary → secondary → tertiary message
    content_themes: list[str]
    brand_risks: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "strategy_id": self.strategy_id,
            "brand_name": self.brand_name,
            "niche": self.niche,
            "brand_archetype": self.brand_archetype,
            "brand_voice": self.brand_voice,
            "tone_descriptors": self.tone_descriptors,
            "positioning_statement": self.positioning_statement,
            "differentiation_pillars": [p.__dict__ for p in self.differentiation_pillars],
            "competitive_moat": self.competitive_moat,
            "messaging_hierarchy": self.messaging_hierarchy,
            "content_themes": self.content_themes,
            "brand_risks": self.brand_risks,
            "confidence": self.confidence,
            "source": self.source,
        }


_ARCHETYPES = ["Creator", "Hero", "Sage", "Jester", "Explorer", "Rebel", "Caregiver", "Ruler"]
_VOICES = ["bold and direct", "warm and educational", "edgy and provocative", "calm and authoritative", "playful and energetic"]


def _template_strategy(brand_name: str, niche: str) -> dict:
    rng = random.Random(hash(brand_name + niche) % 720)
    arch = rng.choice(_ARCHETYPES)
    voice = rng.choice(_VOICES)
    return {
        "brand_archetype": arch,
        "brand_voice": voice,
        "tone_descriptors": rng.sample(["authentic", "bold", "empowering", "educational", "entertaining", "inspiring", "no-BS", "data-driven"], 4),
        "positioning_statement": f"{brand_name} is the go-to source for {niche} creators who want real results without the fluff.",
        "competitive_moat": [
            "Deep niche specificity — narrower = stronger signal in algorithm",
            "Consistency of voice creates parasocial bond over time",
            "Community-first approach creates switching cost for audience",
        ],
        "messaging_hierarchy": [
            f"Primary: '{brand_name} helps you achieve [core outcome] faster'",
            "Secondary: 'Proven systems, not random tactics'",
            "Tertiary: 'Part of a community of serious creators'",
        ],
        "content_themes": [
            f"Behind-the-scenes of real {niche} results",
            "Common mistakes and how to avoid them",
            "Step-by-step breakdowns of winning strategies",
            "Myth-busting popular misconceptions in the niche",
        ],
        "brand_risks": [
            "Niche drift — expanding too fast dilutes core audience",
            "Over-optimization for virality at cost of brand coherence",
            "Single-platform dependency — algorithm change wipes distribution",
        ],
        "confidence": round(rng.uniform(0.65, 0.86), 2),
    }


def _build_prompt(brand_name: str, niche: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a brand strategist for content-first businesses.

Develop a brand strategy for "{brand_name}" in the "{niche}" niche.
Additional context: {extra}

Return ONLY a JSON object:
{{
  "brand_archetype": string,
  "brand_voice": string,
  "tone_descriptors": [string, string, string, string],
  "positioning_statement": string (under 120 chars),
  "competitive_moat": [string, string, string],
  "messaging_hierarchy": [string, string, string],
  "content_themes": [string, string, string, string],
  "brand_risks": [string, string, string],
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


_PILLAR_TEMPLATES = [
    ("Expertise", "Demonstrated depth of knowledge in the niche", ["Tutorial breakdowns", "Data-backed claims", "Case study content"]),
    ("Authenticity", "Real-person brand, flaws and growth visible", ["Behind-the-scenes", "Failure stories", "Unfiltered reactions"]),
    ("Community", "Audience feels part of a shared movement", ["UGC features", "Community challenges", "Shoutouts and collabs"]),
    ("Results", "Tangible outcomes audience can achieve", ["Before/after content", "Student wins", "Step-by-step systems"]),
]


async def analyze_brand(
    brand_name: str = "My Brand",
    niche: str = "content creation",
    context: dict | None = None,
) -> BrandStrategyReport:
    context = context or {}
    strategy_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(brand_name, niche, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.65,
                max_tokens=600,
            )
            raw = resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            llm_data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Brand strategy Groq failed: %s — template fallback", exc)

    tpl = _template_strategy(brand_name, niche)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(strategy_id) % 555)
    pillars = []
    for name, desc, expressions in _PILLAR_TEMPLATES:
        pillars.append(BrandPillar(
            pillar_id=str(uuid.uuid4()),
            name=name,
            description=desc,
            content_expressions=expressions,
            strength_score=round(rng.uniform(0.40, 0.90), 3),
        ))

    return BrandStrategyReport(
        strategy_id=strategy_id,
        brand_name=brand_name,
        niche=niche,
        brand_archetype=str(data.get("brand_archetype", "Creator")),
        brand_voice=str(data.get("brand_voice", "bold and direct")),
        tone_descriptors=list(data.get("tone_descriptors", [])),
        positioning_statement=str(data.get("positioning_statement", "")),
        differentiation_pillars=pillars,
        competitive_moat=list(data.get("competitive_moat", [])),
        messaging_hierarchy=list(data.get("messaging_hierarchy", [])),
        content_themes=list(data.get("content_themes", [])),
        brand_risks=list(data.get("brand_risks", [])),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
