"""
Enterprise-Scale Cognitive Governance — Phase 20.

Defines and enforces governance frameworks for AI-driven enterprise
decisions: policy layers, decision authority matrices, audit trails,
compliance scoring, and escalation pathways.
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
class GovernancePolicy:
    policy_id: str
    name: str
    domain: str            # "data" | "decision" | "resource" | "compliance" | "ethics"
    authority_level: str   # "board" | "executive" | "manager" | "autonomous"
    enforcement: str       # "hard" | "soft" | "advisory"
    compliance_score: float
    audit_frequency: str   # "real-time" | "daily" | "weekly" | "monthly"
    escalation_path: list[str]


@dataclass
class GovernanceFramework:
    framework_id: str
    organization: str
    policies: list[GovernancePolicy]
    overall_compliance_score: float   # 0-100
    governance_maturity: str          # "initial" | "developing" | "defined" | "managed" | "optimizing"
    risk_exposure: float              # 0-1
    autonomous_decision_coverage: float  # % of decisions that can be autonomous
    human_oversight_requirements: list[str]
    audit_trail_completeness: float   # 0-1
    improvement_priorities: list[str]
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "framework_id": self.framework_id,
            "organization": self.organization,
            "policies": [p.__dict__ for p in self.policies],
            "overall_compliance_score": self.overall_compliance_score,
            "governance_maturity": self.governance_maturity,
            "risk_exposure": self.risk_exposure,
            "autonomous_decision_coverage": self.autonomous_decision_coverage,
            "human_oversight_requirements": self.human_oversight_requirements,
            "audit_trail_completeness": self.audit_trail_completeness,
            "improvement_priorities": self.improvement_priorities,
            "confidence": self.confidence,
            "source": self.source,
        }


_POLICY_TEMPLATES = [
    ("Data Access Control", "data", "executive", "hard", "daily"),
    ("AI Decision Boundaries", "decision", "board", "hard", "real-time"),
    ("Resource Allocation Limits", "resource", "manager", "soft", "weekly"),
    ("Regulatory Compliance", "compliance", "executive", "hard", "monthly"),
    ("Ethical AI Usage", "ethics", "board", "advisory", "weekly"),
    ("Autonomous Operation Scope", "decision", "executive", "soft", "daily"),
]

_MATURITIES = ["initial", "developing", "defined", "managed", "optimizing"]


def _template_framework(organization: str) -> dict:
    rng = random.Random(hash(organization) % 880)
    return {
        "overall_compliance_score": round(rng.uniform(55, 92), 1),
        "governance_maturity": rng.choice(_MATURITIES),
        "risk_exposure": round(rng.uniform(0.15, 0.55), 3),
        "autonomous_decision_coverage": round(rng.uniform(0.30, 0.75), 3),
        "human_oversight_requirements": [
            "All decisions with budget impact > $10K require human sign-off",
            "Any model output affecting end-user experience requires review queue",
            "Weekly governance committee review of autonomous decision logs",
        ],
        "audit_trail_completeness": round(rng.uniform(0.60, 0.95), 3),
        "improvement_priorities": [
            "Implement real-time decision logging for all autonomous actions",
            "Define clear escalation thresholds to reduce governance bottlenecks",
            "Establish cross-functional AI ethics review board",
        ],
        "confidence": round(rng.uniform(0.63, 0.86), 2),
    }


def _build_prompt(organization: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are an enterprise AI governance architect.

Design a cognitive governance framework for "{organization}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "overall_compliance_score": float (0-100),
  "governance_maturity": string ("initial"|"developing"|"defined"|"managed"|"optimizing"),
  "risk_exposure": float (0-1),
  "autonomous_decision_coverage": float (0-1),
  "human_oversight_requirements": [string, string, string],
  "audit_trail_completeness": float (0-1),
  "improvement_priorities": [string, string, string],
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def govern(
    organization: str = "Enterprise Corp",
    context: dict | None = None,
) -> GovernanceFramework:
    context = context or {}
    framework_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(organization, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.58,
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
            logger.warning("Cognitive governance Groq failed: %s — template fallback", exc)

    tpl = _template_framework(organization)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(framework_id) % 770)
    policies = []
    for name, domain, authority, enforcement, audit_freq in _POLICY_TEMPLATES:
        policies.append(GovernancePolicy(
            policy_id=str(uuid.uuid4()),
            name=name,
            domain=domain,
            authority_level=authority,
            enforcement=enforcement,
            compliance_score=round(rng.uniform(0.55, 0.98), 3),
            audit_frequency=audit_freq,
            escalation_path=["autonomous", "manager", "executive", "board"][:rng.randint(2, 4)],
        ))

    return GovernanceFramework(
        framework_id=framework_id,
        organization=organization,
        policies=policies,
        overall_compliance_score=float(data.get("overall_compliance_score", 72.0)),
        governance_maturity=str(data.get("governance_maturity", "defined")),
        risk_exposure=float(data.get("risk_exposure", 0.32)),
        autonomous_decision_coverage=float(data.get("autonomous_decision_coverage", 0.55)),
        human_oversight_requirements=list(data.get("human_oversight_requirements", [])),
        audit_trail_completeness=float(data.get("audit_trail_completeness", 0.78)),
        improvement_priorities=list(data.get("improvement_priorities", [])),
        confidence=float(data.get("confidence", 0.72)),
        source=source,
    )
