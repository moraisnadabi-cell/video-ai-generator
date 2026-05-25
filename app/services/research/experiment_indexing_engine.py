"""Indexes experiment records for fast retrieval by keyword and domain."""
from __future__ import annotations
from dataclasses import dataclass, field
from collections import defaultdict


@dataclass
class IndexEntry:
    keyword: str
    archive_id: str
    relevance_score: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class ExperimentIndexingEngine:
    def __init__(self) -> None:
        self._index: dict[str, list[IndexEntry]] = defaultdict(list)

    def index_record(self, archive_id: str, tags: list[str], domain: str, confidence: float) -> int:
        keywords = list({domain} | set(tags))
        for kw in keywords:
            self._index[kw].append(
                IndexEntry(keyword=kw, archive_id=archive_id, relevance_score=confidence)
            )
        return len(keywords)

    def search(self, keyword: str, limit: int = 20) -> list[IndexEntry]:
        entries = self._index.get(keyword, [])
        return sorted(entries, key=lambda e: e.relevance_score, reverse=True)[:limit]

    def stats(self) -> dict:
        return {
            "total_keywords": len(self._index),
            "total_entries": sum(len(v) for v in self._index.values()),
            "top_keywords": sorted(
                [(kw, len(v)) for kw, v in self._index.items()],
                key=lambda x: x[1], reverse=True
            )[:10],
        }


_indexer = ExperimentIndexingEngine()


def get_indexer() -> ExperimentIndexingEngine:
    return _indexer
