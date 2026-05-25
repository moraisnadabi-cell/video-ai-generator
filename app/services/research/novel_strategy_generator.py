"""Generates novel strategic hypotheses from frontier + blindspot signals."""
from __future__ import annotations
import uuid
from dataclasses import dataclass
from app.services.research.hypothesis_generation_engine import GeneratedHypothesis


@dataclass
class NovelStrategy:
    strategy_id: str
    domain: str
    title: str
    description: str
    novelty_score: float
    feasibility: float
    source: str   # frontier/blindspot/synthesis

    def to_dict(self) -> dict:
        return self.__dict__.copy()


_STRATEGY_TEMPLATES = {
    "frontier": [
        ("Recursive Self-Improvement Loop",
         "Implement a self-referential optimization cycle where each generation improves the next generation's search strategy.",
         0.95, 0.55),
        ("Cross-Domain Causal Bridge",
         "Transfer validated causal chains from domain A to domain B via embedding alignment.",
         0.88, 0.65),
    ],
    "blindspot": [
        ("Adversarial Hypothesis Injection",
         "Deliberately generate counter-hypotheses to stress-test existing confirmed beliefs.",
         0.82, 0.78),
        ("Failure Pattern Inversion",
         "Invert failure conditions to discover novel success strategies.",
         0.79, 0.80),
    ],
    "synthesis": [
        ("Meta-Strategy Compiler",
         "Combine top-ranked strategies from all domains into a unified meta-optimization framework.",
         0.91, 0.50),
    ],
}


def generate(domain: str, source: str = "frontier", count: int = 2) -> list[NovelStrategy]:
    templates = _STRATEGY_TEMPLATES.get(source, _STRATEGY_TEMPLATES["frontier"])
    strategies: list[NovelStrategy] = []
    for title, desc, novelty, feasibility in templates[:count]:
        strategies.append(
            NovelStrategy(
                strategy_id=str(uuid.uuid4()),
                domain=domain,
                title=title,
                description=desc,
                novelty_score=novelty,
                feasibility=feasibility,
                source=source,
            )
        )
    return strategies
