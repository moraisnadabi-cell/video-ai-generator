"""
Distributed Executive Decision Simulator — Phase 20.

Simulates how distributed executive teams make complex strategic decisions
under uncertainty: consensus modeling, dissent analysis, decision velocity,
groupthink risk, and optimal decision architecture for enterprise scale.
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
class ExecutiveVoice:
    voice_id: str
    role: str              # "CEO" | "CTO" | "CFO" | "CMO" | "COO" | "CPO"
    decision_bias: str     # "risk-seeking" | "risk-averse" | "data-driven" | "intuition-led"
    consensus_weight: float  # 0-1, influence in group decision
    dissent_probability: float  # 0-1
    key_concern: str


@dataclass
class DecisionSimulation:
    simulation_id: str
    decision_topic: str
    decision_type: str      # "strategic" | "operational" | "investment" | "crisis"
    executive_voices: list[ExecutiveVoice]
    consensus_score: float      # 0-1 (1 = full consensus)
    groupthink_risk: float      # 0-1
    decision_velocity_days: int
    recommended_decision: str
    dissenting_perspectives: list[str]
    key_blind_spots: list[str]
    optimal_decision_process: str
    expected_outcome_quality: float  # 0-1
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "simulation_id": self.simulation_id,
            "decision_topic": self.decision_topic,
            "decision_type": self.decision_type,
            "executive_voices": [v.__dict__ for v in self.executive_voices],
            "consensus_score": self.consensus_score,
            "groupthink_risk": self.groupthink_risk,
            "decision_velocity_days": self.decision_velocity_days,
            "recommended_decision": self.recommended_decision,
            "dissenting_perspectives": self.dissenting_perspectives,
            "key_blind_spots": self.key_blind_spots,
            "optimal_decision_process": self.optimal_decision_process,
            "expected_outcome_quality": self.expected_outcome_quality,
            "confidence": self.confidence,
            "source": self.source,
        }


_EXEC_TEMPLATES = [
    ("CEO", "intuition-led",  0.30, 0.15, "Long-term strategic alignment"),
    ("CTO", "data-driven",    0.20, 0.25, "Technical feasibility and scalability"),
    ("CFO", "risk-averse",    0.25, 0.35, "ROI timeline and capital exposure"),
    ("CMO", "risk-seeking",   0.15, 0.20, "Market positioning and brand impact"),
    ("COO", "data-driven",    0.10, 0.18, "Operational complexity and execution risk"),
]


def _template_simulation(decision_topic: str, decision_type: str) -> dict:
    rng = random.Random(hash(decision_topic + decision_type) % 740)
    return {
        "consensus_score": round(rng.uniform(0.45, 0.88), 3),
        "groupthink_risk": round(rng.uniform(0.12, 0.55), 3),
        "decision_velocity_days": rng.randint(3, 45),
        "recommended_decision": f"Proceed with {decision_topic} via phased implementation — validate at 30-day checkpoint before full commitment.",
        "dissenting_perspectives": [
            "CFO flags capital lock-in risk without sufficient market validation",
            "CTO concerned about technical debt acceleration under compressed timeline",
        ],
        "key_blind_spots": [
            "Competitor response speed not modeled in base scenario",
            "Regulatory landscape changes in adjacent markets",
            "Talent availability for execution at projected pace",
        ],
        "optimal_decision_process": "Two-round structured deliberation: data presentation → silent reflection → voiced dissent → consensus vote",
        "expected_outcome_quality": round(rng.uniform(0.55, 0.88), 3),
        "confidence": round(rng.uniform(0.62, 0.85), 2),
    }


def _build_prompt(decision_topic: str, decision_type: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an executive decision dynamics expert.

Simulate a distributed executive team making a {decision_type} decision about: "{decision_topic}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "consensus_score": float (0-1),
  "groupthink_risk": float (0-1),
  "decision_velocity_days": int,
  "recommended_decision": string (under 160 chars),
  "dissenting_perspectives": [string, string],
  "key_blind_spots": [string, string, string],
  "optimal_decision_process": string (under 160 chars),
  "expected_outcome_quality": float (0-1),
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def simulate_decision(
    decision_topic: str = "Market expansion strategy",
    decision_type: str = "strategic",
    context: dict | None = None,
) -> DecisionSimulation:
    context = context or {}
    sim_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(decision_topic, decision_type, context)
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
            logger.warning("Executive decision simulator Groq failed: %s — template fallback", exc)

    tpl = _template_simulation(decision_topic, decision_type)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(sim_id) % 630)
    voices = []
    for role, bias, weight, dissent, concern in _EXEC_TEMPLATES:
        voices.append(ExecutiveVoice(
            voice_id=str(uuid.uuid4()),
            role=role,
            decision_bias=bias,
            consensus_weight=round(weight * rng.uniform(0.85, 1.20), 3),
            dissent_probability=round(dissent * rng.uniform(0.80, 1.25), 3),
            key_concern=concern,
        ))

    return DecisionSimulation(
        simulation_id=sim_id,
        decision_topic=decision_topic,
        decision_type=decision_type,
        executive_voices=voices,
        consensus_score=float(data.get("consensus_score", 0.68)),
        groupthink_risk=float(data.get("groupthink_risk", 0.28)),
        decision_velocity_days=int(data.get("decision_velocity_days", 14)),
        recommended_decision=str(data.get("recommended_decision", "")),
        dissenting_perspectives=list(data.get("dissenting_perspectives", [])),
        key_blind_spots=list(data.get("key_blind_spots", [])),
        optimal_decision_process=str(data.get("optimal_decision_process", "")),
        expected_outcome_quality=float(data.get("expected_outcome_quality", 0.70)),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
