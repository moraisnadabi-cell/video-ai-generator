"""
Psychological Engagement Modeler — Phase 18.

Models the psychological levers that drive content engagement:
emotional resonance, cognitive hooks, dopamine triggers, social proof
signals, and FOMO mechanics. Outputs a per-content engagement blueprint.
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
class PsychologicalLever:
    lever_id: str
    name: str
    category: str         # "emotional" | "cognitive" | "social" | "behavioral"
    activation_strength: float  # 0-1
    timing_seconds: int   # when to deploy in video
    implementation: str   # concrete tip


@dataclass
class PsychologicalEngagementModel:
    model_id: str
    topic: str
    platform: str
    dominant_emotion: str
    emotional_arc: list[str]   # sequence of emotional states across content
    levers: list[PsychologicalLever]
    retention_score: float
    share_motivation_score: float
    comment_trigger_score: float
    psychological_hook: str    # the single best hook rationale
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "model_id": self.model_id,
            "topic": self.topic,
            "platform": self.platform,
            "dominant_emotion": self.dominant_emotion,
            "emotional_arc": self.emotional_arc,
            "levers": [l.__dict__ for l in self.levers],
            "retention_score": self.retention_score,
            "share_motivation_score": self.share_motivation_score,
            "comment_trigger_score": self.comment_trigger_score,
            "psychological_hook": self.psychological_hook,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_model(topic: str, platform: str) -> dict:
    rng = random.Random(hash(topic + platform) % 400)
    emotions = ["curiosity", "inspiration", "humor", "surprise", "empathy", "excitement", "nostalgia"]
    arcs = [
        ["curiosity", "tension", "relief", "inspiration"],
        ["humor", "surprise", "connection", "shareability"],
        ["empathy", "identification", "motivation", "action"],
        ["shock", "engagement", "understanding", "insight"],
    ]
    return {
        "dominant_emotion": rng.choice(emotions),
        "emotional_arc": rng.choice(arcs),
        "retention_score": round(rng.uniform(0.55, 0.88), 3),
        "share_motivation_score": round(rng.uniform(0.30, 0.75), 3),
        "comment_trigger_score": round(rng.uniform(0.25, 0.70), 3),
        "psychological_hook": f"Open loop + identity relevance — audience feels '{topic}' is about them personally.",
        "confidence": round(rng.uniform(0.62, 0.85), 2),
    }


def _build_prompt(topic: str, platform: str, content_style: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an expert in behavioral psychology and social media engagement.

Model the psychological engagement dynamics for a {content_style} video about "{topic}" on {platform}.
Additional context: {extra}

Return ONLY a JSON object:
{{
  "dominant_emotion": string,
  "emotional_arc": [string, string, string, string],
  "retention_score": float (0.40-0.95),
  "share_motivation_score": float (0.20-0.90),
  "comment_trigger_score": float (0.20-0.85),
  "psychological_hook": string (under 150 chars, the key psychological insight),
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


_LEVER_TEMPLATES = [
    ("Curiosity Gap", "cognitive", 0, "Open with an unanswered question in the first 2 seconds."),
    ("Social Proof Signal", "social", 5, "Reference community size or shared experience ('we've all been there')."),
    ("Dopamine Spike", "behavioral", 10, "Deliver an unexpected reveal or surprising fact mid-video."),
    ("Identity Resonance", "emotional", 3, "Mirror the audience's self-image — 'you are the kind of person who...'"),
    ("Pattern Interrupt", "cognitive", 7, "Break visual or audio rhythm to re-capture drifting attention."),
    ("FOMO Trigger", "behavioral", -5, "Final seconds: hint at exclusive value they'll miss if they don't follow."),
]


async def model_engagement(
    topic: str,
    platform: str = "TikTok",
    content_style: str = "educational",
    context: dict | None = None,
) -> PsychologicalEngagementModel:
    context = context or {}
    model_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(topic, platform, content_style, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.65,
                max_tokens=450,
            )
            raw = resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Psychological modeler Groq failed: %s — template fallback", exc)

    data = data or _template_model(topic, platform)

    rng = random.Random(hash(model_id) % 333)
    levers = []
    for name, cat, timing_offset, impl in _LEVER_TEMPLATES:
        duration = int(data.get("optimal_duration", 45))
        t = max(0, timing_offset if timing_offset >= 0 else duration + timing_offset)
        levers.append(PsychologicalLever(
            lever_id=str(uuid.uuid4()),
            name=name,
            category=cat,
            activation_strength=round(rng.uniform(0.50, 0.95), 3),
            timing_seconds=t,
            implementation=impl,
        ))

    return PsychologicalEngagementModel(
        model_id=model_id,
        topic=topic,
        platform=platform,
        dominant_emotion=str(data.get("dominant_emotion", "curiosity")),
        emotional_arc=list(data.get("emotional_arc", ["curiosity", "tension", "relief", "action"])),
        levers=levers,
        retention_score=float(data.get("retention_score", 0.68)),
        share_motivation_score=float(data.get("share_motivation_score", 0.45)),
        comment_trigger_score=float(data.get("comment_trigger_score", 0.40)),
        psychological_hook=str(data.get("psychological_hook", "Open loop — answer withheld until final frame.")),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
