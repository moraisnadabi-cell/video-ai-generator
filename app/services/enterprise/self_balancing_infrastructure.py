"""
Self-Balancing Enterprise Cognitive Infrastructure — Phase 20.

Models and manages self-balancing mechanisms for enterprise cognitive
infrastructure: load distribution, resource rebalancing triggers,
health monitoring, auto-scaling policies, and resilience scoring.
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
class InfraNode:
    node_id: str
    name: str
    node_type: str         # "compute" | "storage" | "intelligence" | "coordination"
    current_load: float    # 0-1
    capacity: float        # 0-1
    health_score: float    # 0-1
    auto_scale_enabled: bool
    rebalance_threshold: float  # triggers rebalance when load > this
    last_rebalance_ago_min: int


@dataclass
class BalancingReport:
    report_id: str
    infrastructure_name: str
    nodes: list[InfraNode]
    overall_health: float          # 0-1
    load_variance: float           # coefficient of variation across nodes
    rebalance_recommended: bool
    rebalance_urgency: str         # "immediate" | "soon" | "planned" | "none"
    overloaded_nodes: list[str]
    underutilized_nodes: list[str]
    auto_scaling_actions: list[str]
    resilience_score: float        # 0-1
    single_points_of_failure: list[str]
    recommendations: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "infrastructure_name": self.infrastructure_name,
            "nodes": [n.__dict__ for n in self.nodes],
            "overall_health": self.overall_health,
            "load_variance": self.load_variance,
            "rebalance_recommended": self.rebalance_recommended,
            "rebalance_urgency": self.rebalance_urgency,
            "overloaded_nodes": self.overloaded_nodes,
            "underutilized_nodes": self.underutilized_nodes,
            "auto_scaling_actions": self.auto_scaling_actions,
            "resilience_score": self.resilience_score,
            "single_points_of_failure": self.single_points_of_failure,
            "recommendations": self.recommendations,
            "confidence": self.confidence,
            "source": self.source,
        }


_NODE_TEMPLATES = [
    ("Intelligence-Core",   "intelligence",  0.78, 0.85),
    ("Compute-Primary",     "compute",       0.65, 0.90),
    ("Compute-Secondary",   "compute",       0.42, 0.90),
    ("Storage-Layer",       "storage",       0.55, 0.95),
    ("Coordination-Hub",    "coordination",  0.88, 0.80),
    ("Edge-Processing",     "compute",       0.35, 0.70),
]


def _template_report(infrastructure_name: str) -> dict:
    rng = random.Random(hash(infrastructure_name) % 310)
    health = round(rng.uniform(0.58, 0.92), 3)
    rebal = health < 0.75
    urgency = "immediate" if health < 0.60 else "soon" if health < 0.72 else "planned" if rebal else "none"
    return {
        "overall_health": health,
        "load_variance": round(rng.uniform(0.08, 0.42), 3),
        "rebalance_recommended": rebal,
        "rebalance_urgency": urgency,
        "overloaded_nodes": ["Intelligence-Core", "Coordination-Hub"] if rebal else [],
        "underutilized_nodes": ["Edge-Processing"] if rebal else [],
        "auto_scaling_actions": [
            "Spin up Compute-Tertiary node to absorb Intelligence-Core overflow",
            "Migrate 30% of Coordination-Hub traffic to Edge-Processing",
            "Increase Storage-Layer IOPS limit by 25% for peak window",
        ],
        "resilience_score": round(rng.uniform(0.55, 0.90), 3),
        "single_points_of_failure": ["Coordination-Hub — no hot standby configured"],
        "recommendations": [
            "Deploy Coordination-Hub replica with automatic failover < 30s",
            "Set auto-scale trigger at 75% load (currently manual)",
            "Implement circuit breaker on Intelligence-Core for overload protection",
        ],
        "confidence": round(rng.uniform(0.65, 0.88), 2),
    }


def _build_prompt(infrastructure_name: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an enterprise infrastructure resilience architect.

Assess self-balancing status for "{infrastructure_name}" cognitive infrastructure.
Additional context: {extra}

Return ONLY a JSON object:
{{
  "overall_health": float (0-1),
  "load_variance": float (0-1),
  "rebalance_recommended": bool,
  "rebalance_urgency": string ("immediate"|"soon"|"planned"|"none"),
  "overloaded_nodes": [string],
  "underutilized_nodes": [string],
  "auto_scaling_actions": [string, string, string],
  "resilience_score": float (0-1),
  "single_points_of_failure": [string],
  "recommendations": [string, string, string],
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def assess_balance(
    infrastructure_name: str = "Enterprise Cognitive Infrastructure",
    context: dict | None = None,
) -> BalancingReport:
    context = context or {}
    report_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(infrastructure_name, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.55,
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
            logger.warning("Self-balancing infra Groq failed: %s — template fallback", exc)

    tpl = _template_report(infrastructure_name)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(report_id) % 280)
    nodes = []
    for name, ntype, base_load, capacity in _NODE_TEMPLATES:
        load = round(base_load * rng.uniform(0.85, 1.20), 3)
        nodes.append(InfraNode(
            node_id=str(uuid.uuid4()),
            name=name,
            node_type=ntype,
            current_load=min(load, 1.0),
            capacity=capacity,
            health_score=round(max(0, 1.0 - (load - 0.70) * 1.5) if load > 0.70 else rng.uniform(0.80, 0.98), 3),
            auto_scale_enabled=rng.choice([True, True, False]),
            rebalance_threshold=round(rng.uniform(0.70, 0.85), 2),
            last_rebalance_ago_min=rng.randint(5, 720),
        ))

    return BalancingReport(
        report_id=report_id,
        infrastructure_name=infrastructure_name,
        nodes=nodes,
        overall_health=float(data.get("overall_health", 0.72)),
        load_variance=float(data.get("load_variance", 0.22)),
        rebalance_recommended=bool(data.get("rebalance_recommended", False)),
        rebalance_urgency=str(data.get("rebalance_urgency", "planned")),
        overloaded_nodes=list(data.get("overloaded_nodes", [])),
        underutilized_nodes=list(data.get("underutilized_nodes", [])),
        auto_scaling_actions=list(data.get("auto_scaling_actions", [])),
        resilience_score=float(data.get("resilience_score", 0.72)),
        single_points_of_failure=list(data.get("single_points_of_failure", [])),
        recommendations=list(data.get("recommendations", [])),
        confidence=float(data.get("confidence", 0.74)),
        source=source,
    )
