"""Recursively expands hypotheses up to a configurable depth."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from app.services.research.hypothesis_generation_engine import (
    GeneratedHypothesis,
    generate,
    generate_async,
)

MAX_DEPTH = 4
MAX_CHILDREN = 3


@dataclass
class HypothesisTree:
    root: GeneratedHypothesis
    children: list["HypothesisTree"]
    depth: int

    def flatten(self) -> list[GeneratedHypothesis]:
        out = [self.root]
        for child in self.children:
            out.extend(child.flatten())
        return out

    def to_dict(self) -> dict:
        return {
            "root": self.root.to_dict(),
            "depth": self.depth,
            "children": [c.to_dict() for c in self.children],
            "total_nodes": len(self.flatten()),
        }


def build_tree(
    domain: str,
    context: dict[str, Any],
    max_depth: int = MAX_DEPTH,
    breadth: int = MAX_CHILDREN,
) -> HypothesisTree:
    """Synchronous tree builder — uses template fallback when Groq unavailable."""
    def _recurse(parent_id: str | None, generation: int) -> list[HypothesisTree]:
        if generation >= max_depth:
            return []
        hypotheses = generate(domain, context, parent_id=parent_id, generation=generation, count=breadth)
        trees = []
        for h in hypotheses:
            children = _recurse(h.hypothesis_id, generation + 1)
            trees.append(HypothesisTree(root=h, children=children, depth=generation))
        return trees

    roots = generate(domain, context, parent_id=None, generation=0, count=1)
    root_h = roots[0]
    children = _recurse(root_h.hypothesis_id, 1)
    return HypothesisTree(root=root_h, children=children, depth=0)


async def build_tree_async(
    domain: str,
    context: dict[str, Any],
    max_depth: int = MAX_DEPTH,
    breadth: int = MAX_CHILDREN,
) -> HypothesisTree:
    """
    Async tree builder — root uses real data (Groq + analytics).
    Child nodes use sync generate to avoid N+1 Groq calls.
    """
    roots = await generate_async(domain, context, parent_id=None, generation=0, count=1)
    root_h = roots[0]

    def _recurse_sync(parent_id: str | None, generation: int) -> list[HypothesisTree]:
        if generation >= max_depth:
            return []
        hypotheses = generate(domain, context, parent_id=parent_id, generation=generation, count=breadth)
        trees = []
        for h in hypotheses:
            children = _recurse_sync(h.hypothesis_id, generation + 1)
            trees.append(HypothesisTree(root=h, children=children, depth=generation))
        return trees

    children = _recurse_sync(root_h.hypothesis_id, 1)
    return HypothesisTree(root=root_h, children=children, depth=0)
