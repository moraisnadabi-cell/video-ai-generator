"""
Multi-Region Intelligence Mesh — Phase 21.

Models a globally distributed intelligence mesh across multiple geographic
regions: node topology, inter-region latency, data sovereignty constraints,
regional capacity, and optimal routing strategies.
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

_REGIONS = [
    ("us-east-1",    "North America East", "New York",    45),
    ("us-west-2",    "North America West", "Oregon",      68),
    ("eu-west-1",    "Europe West",        "Ireland",     82),
    ("eu-central-1", "Europe Central",     "Frankfurt",   78),
    ("ap-southeast-1","Asia Pacific SE",   "Singapore",  165),
    ("ap-northeast-1","Asia Pacific NE",   "Tokyo",      155),
    ("sa-east-1",    "South America",      "São Paulo",  145),
]


@dataclass
class RegionNode:
    node_id: str
    region_code: str
    region_name: str
    city: str
    base_latency_ms: int
    current_load: float       # 0-1
    capacity: float           # 0-1
    intelligence_density: float  # 0-1, cognitive node density
    data_sovereignty: list[str]  # compliance constraints
    active: bool


@dataclass
class MeshTopology:
    topology_id: str
    mesh_name: str
    region_nodes: list[RegionNode]
    total_regions: int
    average_inter_region_latency_ms: float
    mesh_coverage_pct: float      # % of global internet users reachable
    routing_strategy: str         # "latency-optimized" | "cost-optimized" | "resilience-first"
    hot_spots: list[str]
    cold_regions: list[str]
    recommended_expansions: list[str]
    global_intelligence_score: float  # 0-1
    confidence: float
    source: str

    def to_dict(self) -> dict:
        return {
            "topology_id": self.topology_id,
            "mesh_name": self.mesh_name,
            "region_nodes": [n.__dict__ for n in self.region_nodes],
            "total_regions": self.total_regions,
            "average_inter_region_latency_ms": self.average_inter_region_latency_ms,
            "mesh_coverage_pct": self.mesh_coverage_pct,
            "routing_strategy": self.routing_strategy,
            "hot_spots": self.hot_spots,
            "cold_regions": self.cold_regions,
            "recommended_expansions": self.recommended_expansions,
            "global_intelligence_score": self.global_intelligence_score,
            "confidence": self.confidence,
            "source": self.source,
        }


def _template_topology(mesh_name: str) -> dict:
    rng = random.Random(hash(mesh_name) % 970)
    strategies = ["latency-optimized", "cost-optimized", "resilience-first"]
    return {
        "average_inter_region_latency_ms": round(rng.uniform(55, 185), 1),
        "mesh_coverage_pct": round(rng.uniform(72, 96), 1),
        "routing_strategy": rng.choice(strategies),
        "hot_spots": ["us-east-1", "eu-west-1"],
        "cold_regions": ["sa-east-1"],
        "recommended_expansions": [
            "Add af-south-1 (Cape Town) to cover sub-Saharan Africa — 380M users",
            "Deploy me-south-1 (Bahrain) for Middle East latency reduction",
            "Establish in-west (Mumbai) as primary APAC fallback node",
        ],
        "global_intelligence_score": round(rng.uniform(0.58, 0.88), 3),
        "confidence": round(rng.uniform(0.65, 0.88), 2),
    }


def _build_prompt(mesh_name: str, context: dict) -> str:
    extra = json.dumps(context, ensure_ascii=False) if context else "{}"
    return f"""You are a global distributed systems architect.

Design a multi-region intelligence mesh for "{mesh_name}".
Additional context: {extra}

Return ONLY a JSON object:
{{
  "average_inter_region_latency_ms": float,
  "mesh_coverage_pct": float (0-100),
  "routing_strategy": string ("latency-optimized"|"cost-optimized"|"resilience-first"),
  "hot_spots": [string],
  "cold_regions": [string],
  "recommended_expansions": [string, string, string],
  "global_intelligence_score": float (0-1),
  "confidence": float (0.55-0.92)
}}

No markdown. Return only the JSON."""


async def build_mesh(
    mesh_name: str = "Global Intelligence Mesh",
    active_regions: list[str] | None = None,
    context: dict | None = None,
) -> MeshTopology:
    context = context or {}
    topology_id = str(uuid.uuid4())

    api_key = os.getenv("GROQ_API_KEY", "")
    llm_data: dict = {}
    source = "template"

    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
            prompt = _build_prompt(mesh_name, context)
            resp = client.chat.completions.create(
                model=_GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.58,
                max_tokens=500,
            )
            raw = resp.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            llm_data = json.loads(raw)
            source = "llm"
        except Exception as exc:
            logger.warning("Multi-region mesh Groq failed: %s — template fallback", exc)

    tpl = _template_topology(mesh_name)
    data = {**tpl, **{k: v for k, v in llm_data.items() if v is not None}}

    rng = random.Random(hash(topology_id) % 850)
    active_set = set(active_regions or [r[0] for r in _REGIONS])
    nodes = []
    for code, name, city, latency in _REGIONS:
        nodes.append(RegionNode(
            node_id=str(uuid.uuid4()),
            region_code=code,
            region_name=name,
            city=city,
            base_latency_ms=latency,
            current_load=round(rng.uniform(0.25, 0.85), 3),
            capacity=round(rng.uniform(0.60, 0.98), 3),
            intelligence_density=round(rng.uniform(0.40, 0.92), 3),
            data_sovereignty=rng.sample(["GDPR", "LGPD", "CCPA", "PDPA", "PIPL"], rng.randint(1, 3)),
            active=code in active_set,
        ))

    return MeshTopology(
        topology_id=topology_id,
        mesh_name=mesh_name,
        region_nodes=nodes,
        total_regions=len([n for n in nodes if n.active]),
        average_inter_region_latency_ms=float(data.get("average_inter_region_latency_ms", 115.0)),
        mesh_coverage_pct=float(data.get("mesh_coverage_pct", 84.0)),
        routing_strategy=str(data.get("routing_strategy", "latency-optimized")),
        hot_spots=list(data.get("hot_spots", [])),
        cold_regions=list(data.get("cold_regions", [])),
        recommended_expansions=list(data.get("recommended_expansions", [])),
        global_intelligence_score=float(data.get("global_intelligence_score", 0.72)),
        confidence=float(data.get("confidence", 0.74)),
        source=source,
    )
