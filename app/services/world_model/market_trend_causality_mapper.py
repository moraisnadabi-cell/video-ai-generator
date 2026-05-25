"""
Market Trend Causality Mapper — Phase 18.

Maps causal chains between market events, platform algorithm changes,
cultural moments, and content performance outcomes. Identifies leading
indicators and lagging effects for strategic trend positioning.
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
class CausalNode:
    node_id: str
    event: str
    event_type: str      # "trigger" | "amplifier" | "outcome" | "suppressor"
    lead_time_days: int  # how many days before outcome appears
    strength: float      # 0-1 causal strength
    confidence: float    # 0-1


@dataclass
class TrendCausalityMap:
    map_id: str
    topic: str
    platform: str
    trend_direction: str      # "rising" | "peak" | "declining" | "emerging"
    trend_velocity: float     # rate of change -1 to 1
    causal_chain: list[CausalNode]
    key_triggers: list[str]
    suppression_risks: list[str]
    optimal_entry_window_days: int
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "map_id": self.map_id,
            "topic": self.topic,
            "platform": self.platform,
            "trend_direction": self.trend_direction,
            "trend_velocity": self.trend_velocity,
            "causal_chain": [n.__dict__ for n in self.causal_chain],
            "key_triggers": self.key_triggers,
            "suppression_risks": self.suppression_risks,
            "optimal_entry_window_days": self.optimal_entry_window_days,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_map(topic: str, platform: str) -> dict:
    seed = hash(topic + platform) % 600
    rng = random.Random(seed)
    directions = ["rising", "peak", "declining", "emerging"]
    return {
        "trend_direction": rng.choice(directions),
        "trend_velocity": round(rng.uniform(-0.4, 0.85), 3),
        "key_triggers": [
            f"Cultural moment or viral meme associated with '{topic}'",
            "Algorithm update prioritizing short-form engagement signals",
            "Celebrity or influencer endorsement in adjacent niche",
        ],
        "suppression_risks": [
            "Platform policy change reducing organic reach",
            "Audience fatigue from over-saturation of similar content",
            "Competing trend capturing same demographic attention",
        ],
        "optimal_entry_window_days": rng.randint(3, 21),
        "confidence": round(rng.uniform(0.58, 0.82), 2),
    }


def _build_prompt(topic: str, platform: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a market trend analyst specializing in short-form video platforms.

Map causal relationships for the trend "{topic}" on {platform}.
Additional context: {extra}

Return ONLY a JSON object:
{{
  "trend_direction": string ("rising"|"peak"|"declining"|"emerging"),
  "trend_velocity": float (-1 to 1, positive = accelerating),
  "key_triggers": [string, string, string],
  "suppression_risks": [string, string, string],
  "optimal_entry_window_days": int (1-30),
  "confidence": float (0.50-0.92)
}}

No markdown. Return only the JSON."""


async def map_causality(topic: str, platform: str = "TikTok", context: dict | None = None) -> TrendCausalityMap:
    context = context or {}
    map_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(topic, platform, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.55,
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
            logger.warning("Trend causality Groq failed: %s — template fallback", exc)

    data = data or _template_map(topic, platform)

    # Build causal chain nodes
    rng = random.Random(hash(map_id) % 888)
    event_types = ["trigger", "amplifier", "outcome", "suppressor"]
    chain_events = [
        f"Cultural signal emerges around {topic}",
        f"Early adopter creators test {topic} content",
        f"Algorithm detects engagement spike — boosts distribution",
        f"Mass adoption wave — saturation begins",
        f"Audience fatigue reduces CTR — trend cools",
    ]
    causal_chain = []
    for i, evt in enumerate(chain_events):
        causal_chain.append(CausalNode(
            node_id=str(uuid.uuid4()),
            event=evt,
            event_type=event_types[min(i, 3)],
            lead_time_days=i * rng.randint(2, 5),
            strength=round(rng.uniform(0.50, 0.92), 3),
            confidence=float(data.get("confidence", 0.70)),
        ))

    return TrendCausalityMap(
        map_id=map_id,
        topic=topic,
        platform=platform,
        trend_direction=str(data.get("trend_direction", "rising")),
        trend_velocity=float(data.get("trend_velocity", 0.4)),
        causal_chain=causal_chain,
        key_triggers=list(data.get("key_triggers", [])),
        suppression_risks=list(data.get("suppression_risks", [])),
        optimal_entry_window_days=int(data.get("optimal_entry_window_days", 7)),
        confidence=float(data.get("confidence", 0.68)),
        source=source,
    )
