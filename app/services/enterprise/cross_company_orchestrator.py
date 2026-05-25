"""
Cross-Company Orchestration — Phase 20.

Models and orchestrates coordination between multiple companies/teams
within an enterprise ecosystem: resource sharing, joint initiative
planning, dependency mapping, and inter-entity value flow optimization.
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
class CompanyNode:
    node_id: str
    name: str
    role: str              # "orchestrator" | "contributor" | "consumer" | "partner"
    capability_score: float
    resource_capacity: float   # 0-1
    dependency_count: int
    value_output: float        # normalized 0-1


@dataclass
class OrchestrationPlan:
    plan_id: str
    ecosystem_name: str
    company_nodes: list[CompanyNode]
    coordination_topology: str   # "hub-spoke" | "mesh" | "hierarchical" | "federated"
    shared_initiatives: list[str]
    resource_allocation: dict
    dependency_resolution_order: list[str]
    bottleneck_nodes: list[str]
    value_flow_efficiency: float   # 0-1
    orchestration_risk: float      # 0-1
    recommendations: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "plan_id": self.plan_id,
            "ecosystem_name": self.ecosystem_name,
            "company_nodes": [n.__dict__ for n in self.company_nodes],
            "coordination_topology": self.coordination_topology,
            "shared_initiatives": self.shared_initiatives,
            "resource_allocation": self.resource_allocation,
            "dependency_resolution_order": self.dependency_resolution_order,
            "bottleneck_nodes": self.bottleneck_nodes,
            "value_flow_efficiency": self.value_flow_efficiency,
            "orchestration_risk": self.orchestration_risk,
            "recommendations": self.recommendations,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_plan(ecosystem_name: str, company_count: int) -> dict:
    rng = random.Random(hash(ecosystem_name) % 910)
    topologies = ["hub-spoke", "mesh", "hierarchical", "federated"]
    return {
        "coordination_topology": rng.choice(topologies),
        "shared_initiatives": [
            "Joint content distribution pipeline across all entities",
            "Unified analytics dashboard with cross-company visibility",
            "Shared talent pool and skill-exchange program",
        ],
        "resource_allocation": {
            "compute": round(rng.uniform(0.30, 0.70), 3),
            "human_capital": round(rng.uniform(0.25, 0.60), 3),
            "budget": round(rng.uniform(0.20, 0.55), 3),
        },
        "dependency_resolution_order": [f"Entity-{i+1}" for i in range(min(company_count, 4))],
        "bottleneck_nodes": [f"Entity-{rng.randint(1, max(1, company_count))}"],
        "value_flow_efficiency": round(rng.uniform(0.45, 0.82), 3),
        "orchestration_risk": round(rng.uniform(0.15, 0.55), 3),
        "recommendations": [
            "Establish a cross-entity governance council with quarterly OKR alignment",
            "Implement shared data layer to reduce redundant intelligence gathering",
            "Create a fast-path escalation protocol for inter-entity blockers",
        ],
        "confidence": round(rng.uniform(0.62, 0.84), 2),
    }


def _build_prompt(ecosystem_name: str, company_count: int, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an enterprise orchestration architect.

Design a cross-company orchestration plan for "{ecosystem_name}" with {company_count} entities.
Additional context: {extra}

Return ONLY a JSON object:
{{
  "coordination_topology": string ("hub-spoke"|"mesh"|"hierarchical"|"federated"),
  "shared_initiatives": [string, string, string],
  "resource_allocation": {{"compute": float, "human_capital": float, "budget": float}},
  "dependency_resolution_order": [string, ...],
  "bottleneck_nodes": [string],
  "value_flow_efficiency": float (0-1),
  "orchestration_risk": float (0-1),
  "recommendations": [string, string, string],
  "confidence": float (0.55-0.90)
}}

No markdown. Return only the JSON."""


async def orchestrate(
    ecosystem_name: str = "Enterprise Ecosystem",
    company_count: int = 4,
    context: dict | None = None,
) -> OrchestrationPlan:
    context = context or {}
    plan_id = str(uuid.uuid4())
    company_count = max(2, min(company_count, 10))

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(ecosystem_name, company_count, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.60,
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
            logger.warning("Cross-company orchestrator Groq failed: %s — template fallback", exc)

    tpl = _template_plan(ecosystem_name, company_count)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(plan_id) % 810)
    roles = ["orchestrator", "contributor", "consumer", "partner"]
    nodes = []
    for i in range(company_count):
        nodes.append(CompanyNode(
            node_id=str(uuid.uuid4()),
            name=f"Entity-{i+1}",
            role=roles[i % len(roles)],
            capability_score=round(rng.uniform(0.40, 0.95), 3),
            resource_capacity=round(rng.uniform(0.30, 0.90), 3),
            dependency_count=rng.randint(1, min(5, company_count - 1)),
            value_output=round(rng.uniform(0.35, 0.92), 3),
        ))

    return OrchestrationPlan(
        plan_id=plan_id,
        ecosystem_name=ecosystem_name,
        company_nodes=nodes,
        coordination_topology=str(data.get("coordination_topology", "hub-spoke")),
        shared_initiatives=list(data.get("shared_initiatives", [])),
        resource_allocation=dict(data.get("resource_allocation", {})),
        dependency_resolution_order=list(data.get("dependency_resolution_order", [])),
        bottleneck_nodes=list(data.get("bottleneck_nodes", [])),
        value_flow_efficiency=float(data.get("value_flow_efficiency", 0.60)),
        orchestration_risk=float(data.get("orchestration_risk", 0.30)),
        recommendations=list(data.get("recommendations", [])),
        confidence=float(data.get("confidence", 0.70)),
        source=source,
    )
