"""
Audience Behavior Simulator — Phase 18.

Simulates how different audience segments respond to content variations,
modeling watch-time curves, drop-off points, and viral spread patterns.
Uses Groq/Llama when available; falls back to deterministic simulation.
"""
from __future__ import annotations
import uuid
import json
import logging
import os
import random
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)
_GROQ_MODEL = "llama3-8b-8192"


@dataclass
class AudienceSegment:
    segment_id: str
    name: str
    age_range: str
    engagement_affinity: float      # 0-1
    completion_rate_baseline: float # 0-1
    viral_share_probability: float  # 0-1
    peak_activity_hours: list[int]
    content_preferences: list[str]


@dataclass
class BehaviorSimulationResult:
    simulation_id: str
    content_topic: str
    platform: str
    segments: list[AudienceSegment]
    predicted_completion_rate: float
    predicted_engagement_rate: float
    predicted_viral_coefficient: float
    drop_off_seconds: list[dict]    # [{second, drop_pct}]
    optimal_content_length: int     # seconds
    best_hook_style: str
    confidence: float
    source: str
    insights: list[str]

    def to_dict(self) -> dict:
        return {
            "simulation_id": self.simulation_id,
            "content_topic": self.content_topic,
            "platform": self.platform,
            "segments": [s.__dict__ for s in self.segments],
            "predicted_completion_rate": self.predicted_completion_rate,
            "predicted_engagement_rate": self.predicted_engagement_rate,
            "predicted_viral_coefficient": self.predicted_viral_coefficient,
            "drop_off_seconds": self.drop_off_seconds,
            "optimal_content_length": self.optimal_content_length,
            "best_hook_style": self.best_hook_style,
            "confidence": self.confidence,
            "source": self.source,
            "insights": self.insights,
        }


def _default_segments(topic: str, platform: str) -> list[AudienceSegment]:
    """Generate realistic audience segments for the given context."""
    seed = hash(topic + platform) % 1000
    rng = random.Random(seed)

    base_segments = [
        ("Gen Z Core", "16-24", 0.82, 0.68, 0.31),
        ("Millennial Engaged", "25-34", 0.71, 0.74, 0.22),
        ("Casual Viewer", "18-44", 0.45, 0.51, 0.11),
        ("Power User", "18-35", 0.91, 0.83, 0.44),
    ]
    prefs_pool = ["entertainment", "education", "motivation", "humor", "lifestyle", "tech", "fitness"]

    segments = []
    for name, age, eng, comp, viral in base_segments:
        segments.append(AudienceSegment(
            segment_id=str(uuid.uuid4()),
            name=name,
            age_range=age,
            engagement_affinity=round(eng + rng.uniform(-0.05, 0.05), 3),
            completion_rate_baseline=round(comp + rng.uniform(-0.05, 0.05), 3),
            viral_share_probability=round(viral + rng.uniform(-0.03, 0.03), 3),
            peak_activity_hours=sorted(rng.sample(range(6, 24), 4)),
            content_preferences=rng.sample(prefs_pool, 3),
        ))
    return segments


def _build_prompt(topic: str, platform: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an expert in social media audience behavior simulation.

Simulate how audiences on {platform} behave when consuming content about "{topic}".
Additional context: {extra}

Return ONLY a JSON object with these exact keys:
{{
  "predicted_completion_rate": float (0.30-0.95),
  "predicted_engagement_rate": float (0.02-0.25),
  "predicted_viral_coefficient": float (0.5-3.5),
  "drop_off_seconds": [
    {{"second": int, "drop_pct": float}},
    ... (3-5 critical drop-off moments)
  ],
  "optimal_content_length": int (seconds, 15-180),
  "best_hook_style": string (e.g. "Question hook", "Shock statement", "Story teaser"),
  "confidence": float (0.55-0.90),
  "insights": [string, string, string] (3 actionable insights)
}}

No markdown, no explanation. Return only the JSON object."""


def _template_simulation(topic: str, platform: str) -> dict:
    seed = hash(topic + platform) % 500
    rng = random.Random(seed)
    duration = rng.choice([30, 45, 60, 90])
    drop_offs = sorted(rng.sample(range(3, duration - 5), min(4, duration // 10 + 1)))
    return {
        "predicted_completion_rate": round(rng.uniform(0.52, 0.78), 3),
        "predicted_engagement_rate": round(rng.uniform(0.04, 0.18), 3),
        "predicted_viral_coefficient": round(rng.uniform(0.8, 2.4), 2),
        "drop_off_seconds": [{"second": s, "drop_pct": round(rng.uniform(0.05, 0.22), 3)} for s in drop_offs],
        "optimal_content_length": duration,
        "best_hook_style": rng.choice(["Question hook", "Shock statement", "Story teaser", "Bold claim", "Curiosity gap"]),
        "confidence": round(rng.uniform(0.60, 0.82), 2),
        "insights": [
            f"Audience on {platform} for '{topic}' peaks between 18h-21h.",
            "First 3 seconds determine 60% of total watch time — invest heavily in the hook.",
            "Gen Z segment responds 2.1× better to authentic tone vs polished production.",
        ],
    }


async def simulate(topic: str, platform: str = "TikTok", context: dict | None = None) -> BehaviorSimulationResult:
    context = context or {}
    segments = _default_segments(topic, platform)
    sim_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict[str, Any] = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(topic, platform, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.6,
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
            logger.warning("Audience simulator Groq failed: %s — template fallback", exc)

    data = llm_data if llm_data else _template_simulation(topic, platform)

    return BehaviorSimulationResult(
        simulation_id=sim_id,
        content_topic=topic,
        platform=platform,
        segments=segments,
        predicted_completion_rate=float(data.get("predicted_completion_rate", 0.65)),
        predicted_engagement_rate=float(data.get("predicted_engagement_rate", 0.09)),
        predicted_viral_coefficient=float(data.get("predicted_viral_coefficient", 1.2)),
        drop_off_seconds=list(data.get("drop_off_seconds", [])),
        optimal_content_length=int(data.get("optimal_content_length", 45)),
        best_hook_style=str(data.get("best_hook_style", "Question hook")),
        confidence=float(data.get("confidence", 0.70)),
        source=source,
        insights=list(data.get("insights", [])),
    )
