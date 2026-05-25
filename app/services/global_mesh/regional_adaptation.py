"""
Regional Adaptation Strategies — Phase 21.

Generates region-specific content, platform, and cultural adaptation
strategies. Models how global intelligence must be localized per
market: language, cultural norms, platform behavior, regulatory context.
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

_REGION_PROFILES = {
    "north_america": {
        "platforms": ["TikTok", "YouTube Shorts", "Instagram Reels"],
        "language": "English",
        "content_pace": "fast",
        "humor_receptivity": "high",
        "regulation": "CCPA",
    },
    "europe": {
        "platforms": ["Instagram Reels", "YouTube Shorts", "TikTok"],
        "language": "Multi (EN/DE/FR/ES/IT)",
        "content_pace": "moderate",
        "humor_receptivity": "moderate",
        "regulation": "GDPR",
    },
    "latin_america": {
        "platforms": ["TikTok", "Instagram Reels", "YouTube Shorts"],
        "language": "Portuguese/Spanish",
        "content_pace": "fast",
        "humor_receptivity": "very high",
        "regulation": "LGPD (Brazil)",
    },
    "southeast_asia": {
        "platforms": ["TikTok", "YouTube Shorts"],
        "language": "Multi (EN/ID/TH/VI/MS)",
        "content_pace": "fast",
        "humor_receptivity": "high",
        "regulation": "PDPA",
    },
    "east_asia": {
        "platforms": ["YouTube Shorts", "Instagram Reels"],
        "language": "Japanese/Korean/Mandarin",
        "content_pace": "moderate",
        "humor_receptivity": "low-moderate",
        "regulation": "PIPL (China) / APPI (Japan)",
    },
}


@dataclass
class RegionalAdaptation:
    adaptation_id: str
    region: str
    content_topic: str
    localization_score: float       # 0-1 how well adapted
    platform_priority_order: list[str]
    language_strategy: str
    cultural_dos: list[str]
    cultural_donts: list[str]
    tone_adjustment: str
    format_recommendations: list[str]
    regulatory_notes: list[str]
    estimated_reach_multiplier: float  # vs no adaptation
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "adaptation_id": self.adaptation_id,
            "region": self.region,
            "content_topic": self.content_topic,
            "localization_score": self.localization_score,
            "platform_priority_order": self.platform_priority_order,
            "language_strategy": self.language_strategy,
            "cultural_dos": self.cultural_dos,
            "cultural_donts": self.cultural_donts,
            "tone_adjustment": self.tone_adjustment,
            "format_recommendations": self.format_recommendations,
            "regulatory_notes": self.regulatory_notes,
            "estimated_reach_multiplier": self.estimated_reach_multiplier,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_adaptation(region: str, topic: str) -> dict:
    rng = random.Random(hash(region + topic) % 830)
    profile = _REGION_PROFILES.get(region, _REGION_PROFILES["north_america"])
    return {
        "localization_score": round(rng.uniform(0.55, 0.90), 3),
        "platform_priority_order": profile["platforms"],
        "language_strategy": f"Primary: {profile['language']} — subtitle all content, native voiceover for top performers",
        "cultural_dos": [
            "Reference local holidays, events, and cultural moments",
            f"Match {profile['content_pace']} pacing preferred by this audience",
            "Use locally recognized creators as social proof",
        ],
        "cultural_donts": [
            "Avoid US-centric humor or references without local equivalents",
            "Do not assume purchasing power parity with Western markets",
            "Avoid religious or politically sensitive topics without deep local context",
        ],
        "tone_adjustment": f"Adapt from global neutral to {'warm and energetic' if profile['humor_receptivity'] in ['high','very high'] else 'formal and respectful'} tone",
        "format_recommendations": [
            "Vertical 9:16 native — no letterboxing",
            f"Optimal length: {rng.randint(15, 60)}s for this region",
            "Open with local language greeting in first 2 seconds",
        ],
        "regulatory_notes": [f"Comply with {profile['regulation']} — data collection must be disclosed"],
        "estimated_reach_multiplier": round(rng.uniform(1.8, 4.5), 2),
        "confidence": round(rng.uniform(0.65, 0.87), 2),
    }


def _build_prompt(region: str, topic: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    profile = _REGION_PROFILES.get(region, {})
    return f"""You are a global content localization expert.

Generate regional adaptation strategy for "{topic}" targeting the "{region}" market.
Region profile: {json.dumps(profile)}
Additional context: {extra}

Return ONLY a JSON object:
{{
  "localization_score": float (0-1),
  "language_strategy": string,
  "cultural_dos": [string, string, string],
  "cultural_donts": [string, string, string],
  "tone_adjustment": string (under 120 chars),
  "format_recommendations": [string, string, string],
  "regulatory_notes": [string],
  "estimated_reach_multiplier": float (1.0-6.0),
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def adapt_for_region(
    region: str = "north_america",
    content_topic: str = "content creation tips",
    context: dict | None = None,
) -> RegionalAdaptation:
    context = context or {}
    adaptation_id = str(uuid.uuid4())
    profile = _REGION_PROFILES.get(region, _REGION_PROFILES["north_america"])

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(region, content_topic, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.62,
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
            logger.warning("Regional adaptation Groq failed: %s — template fallback", exc)

    tpl = _template_adaptation(region, content_topic)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    return RegionalAdaptation(
        adaptation_id=adaptation_id,
        region=region,
        content_topic=content_topic,
        localization_score=float(data.get("localization_score", 0.72)),
        platform_priority_order=list(data.get("platform_priority_order", profile["platforms"])),
        language_strategy=str(data.get("language_strategy", "")),
        cultural_dos=list(data.get("cultural_dos", [])),
        cultural_donts=list(data.get("cultural_donts", [])),
        tone_adjustment=str(data.get("tone_adjustment", "")),
        format_recommendations=list(data.get("format_recommendations", [])),
        regulatory_notes=list(data.get("regulatory_notes", [])),
        estimated_reach_multiplier=float(data.get("estimated_reach_multiplier", 2.5)),
        confidence=float(data.get("confidence", 0.74)),
        source=source,
    )
