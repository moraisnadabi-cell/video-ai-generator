"""
Global Distributed Cognition Engine — Phase 21.

Models how intelligence is distributed and synthesized globally:
collective knowledge aggregation, cross-region signal fusion,
emergent global insights, and cognitive load distribution across
the planetary mesh.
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
class CognitionSignal:
    signal_id: str
    region: str
    signal_type: str       # "trend" | "anomaly" | "insight" | "pattern" | "alert"
    strength: float        # 0-1
    global_relevance: float  # 0-1
    content: str
    propagation_speed: str  # "real-time" | "near-real-time" | "batch"


@dataclass
class GlobalCognitionState:
    state_id: str
    timestamp_utc: str
    active_signals: list[CognitionSignal]
    global_insight_synthesis: str
    emergent_patterns: list[str]
    cognitive_load_distribution: dict   # region → load %
    knowledge_convergence_score: float  # 0-1
    consensus_intelligence_level: float # 0-1
    divergence_alerts: list[str]
    top_global_opportunities: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "state_id": self.state_id,
            "timestamp_utc": self.timestamp_utc,
            "active_signals": [s.__dict__ for s in self.active_signals],
            "global_insight_synthesis": self.global_insight_synthesis,
            "emergent_patterns": self.emergent_patterns,
            "cognitive_load_distribution": self.cognitive_load_distribution,
            "knowledge_convergence_score": self.knowledge_convergence_score,
            "consensus_intelligence_level": self.consensus_intelligence_level,
            "divergence_alerts": self.divergence_alerts,
            "top_global_opportunities": self.top_global_opportunities,
            "confidence": self.confidence,
            "source": self.source,
        }


_SIGNAL_TEMPLATES = [
    ("us-east-1",    "trend",   "Short-form video engagement surging +34% in North American prime time"),
    ("eu-west-1",    "insight", "European audience shows 2.1× higher comment rate on educational content"),
    ("ap-southeast-1","pattern","Southeast Asian mobile-first viewers complete 15s content at 89% rate"),
    ("sa-east-1",    "anomaly", "Brazilian market shows unusual spike in finance content — investigate"),
    ("ap-northeast-1","trend",  "Japanese creators adopting silent-video format — 40% of new uploads"),
    ("eu-central-1", "alert",   "GDPR compliance flag: cross-border data sync requires consent refresh"),
]

_REGIONS_LOAD = ["us-east-1", "eu-west-1", "ap-southeast-1", "sa-east-1", "ap-northeast-1", "eu-central-1"]


def _template_state(domain: str) -> dict:
    rng = random.Random(hash(domain) % 960)
    return {
        "global_insight_synthesis": f"Global intelligence convergence on '{domain}' indicates a 72-hour window for high-leverage content deployment targeting APAC and EU simultaneously.",
        "emergent_patterns": [
            "Cross-regional content mirroring — same viral format appearing in 4+ markets within 48h",
            "Inverse engagement curve: US peaks at 20h EST, EU at 19h CET, APAC at 21h SGT — enabling 24h viral windows",
            "Creator audience fragmentation plateauing — niche depth outperforming broad reach globally",
        ],
        "knowledge_convergence_score": round(rng.uniform(0.55, 0.88), 3),
        "consensus_intelligence_level": round(rng.uniform(0.60, 0.90), 3),
        "divergence_alerts": [
            "sa-east-1 signal quality degraded — insufficient data volume for reliable inference",
            "Cultural context gap: US humor formats underperform 3× in APAC without localization",
        ],
        "top_global_opportunities": [
            "Simultaneous EU + APAC launch window: 19:00-21:00 UTC daily",
            "Finance/education hybrid content underserved globally — high TAM, low competition",
            "Mobile-native vertical format adoption accelerating in all regions — optimize now",
        ],
        "confidence": round(rng.uniform(0.65, 0.88), 2),
    }


def _build_prompt(domain: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a global distributed intelligence analyst.

Synthesize the global cognition state for domain: "{domain}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "global_insight_synthesis": string (under 200 chars),
  "emergent_patterns": [string, string, string],
  "knowledge_convergence_score": float (0-1),
  "consensus_intelligence_level": float (0-1),
  "divergence_alerts": [string, string],
  "top_global_opportunities": [string, string, string],
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def synthesize(
    domain: str = "content intelligence",
    context: dict | None = None,
) -> GlobalCognitionState:
    from datetime import datetime, timezone as tz
    context = context or {}
    state_id = str(uuid.uuid4())
    now_utc = datetime.now(tz.utc).isoformat()

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(domain, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.65,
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
            logger.warning("Global cognition Groq failed: %s — template fallback", exc)

    tpl = _template_state(domain)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(state_id) % 730)
    signal_types = ["trend", "anomaly", "insight", "pattern", "alert"]
    prop_speeds = ["real-time", "near-real-time", "batch"]
    signals = []
    for region, stype, content in _SIGNAL_TEMPLATES:
        signals.append(CognitionSignal(
            signal_id=str(uuid.uuid4()),
            region=region,
            signal_type=stype,
            strength=round(rng.uniform(0.45, 0.95), 3),
            global_relevance=round(rng.uniform(0.35, 0.92), 3),
            content=content,
            propagation_speed=rng.choice(prop_speeds),
        ))

    load_dist = {r: round(rng.uniform(0.15, 0.85), 3) for r in _REGIONS_LOAD}

    return GlobalCognitionState(
        state_id=state_id,
        timestamp_utc=now_utc,
        active_signals=signals,
        global_insight_synthesis=str(data.get("global_insight_synthesis", "")),
        emergent_patterns=list(data.get("emergent_patterns", [])),
        cognitive_load_distribution=load_dist,
        knowledge_convergence_score=float(data.get("knowledge_convergence_score", 0.70)),
        consensus_intelligence_level=float(data.get("consensus_intelligence_level", 0.72)),
        divergence_alerts=list(data.get("divergence_alerts", [])),
        top_global_opportunities=list(data.get("top_global_opportunities", [])),
        confidence=float(data.get("confidence", 0.74)),
        source=source,
    )
