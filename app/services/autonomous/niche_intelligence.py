"""
Niche Intelligence Engine.

Clusters videos into content niches based on title keywords and
analyses which niches are rising, stable, or saturated.

All functions are pure — no DB access.

Input:
  video_performances: [{viral_score, title, hook_type, completion_rate,
                        engagement_rate, published_at}]
  platform: str
  channel_id: str
"""
from __future__ import annotations
import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Simple keyword → niche mapping (order matters — first match wins)
_NICHE_KEYWORDS: Dict[str, List[str]] = {
    "fitness":       ["treino", "exercício", "academia", "musculação", "fitness", "workout", "gym"],
    "cooking":       ["receita", "cozinha", "comida", "alimento", "comer", "cook", "recipe", "food"],
    "finance":       ["dinheiro", "investimento", "renda", "financ", "lucro", "money", "invest", "finance"],
    "tech":          ["tecnologia", "tech", "software", "app", "código", "programação", "code", "programming"],
    "lifestyle":     ["lifestyle", "vida", "rotina", "moda", "beleza", "day in", "vlog", "fashion"],
    "education":     ["aprender", "estudo", "dica", "como", "tutorial", "learn", "tip", "how to"],
    "entertainment": ["engraçado", "humor", "comédia", "diversão", "funny", "comedy", "prank", "meme"],
    "motivation":    ["motivação", "inspiração", "sucesso", "motivat", "inspir", "success", "mindset"],
    "travel":        ["viagem", "viajando", "turismo", "destino", "travel", "trip", "adventure"],
    "gaming":        ["jogo", "game", "gaming", "jogando", "play", "gamer"],
}


@dataclass
class NicheData:
    niche:           str
    avg_viral_score: float
    video_count:     int
    trend:           str   # rising | stable | declining

    def to_dict(self) -> Dict[str, Any]:
        return {
            "niche": self.niche,
            "avg_viral_score": self.avg_viral_score,
            "video_count": self.video_count,
            "trend": self.trend,
        }


@dataclass
class NicheIntelligenceResult:
    niches_detected:  int
    top_niches:       List[NicheData]
    saturated_niches: List[str]
    emerging_niches:  List[str]
    scalable_formats: List[Dict[str, Any]]
    insights:         List[str]


def _safe_mean(vals: List[float]) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0.0


def _linear_slope(values: List[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(values) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, values))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den if den else 0.0


def _classify_niche(title: str) -> str:
    t = (title or "").lower()
    for niche, keywords in _NICHE_KEYWORDS.items():
        for kw in keywords:
            if kw in t:
                return niche
    return "general"


def _sort_by_date(videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def _key(v: Dict[str, Any]):
        pa = v.get("published_at")
        if pa is None:
            return datetime.min.replace(tzinfo=timezone.utc)
        return pa
    return sorted(videos, key=_key)


def _niche_trend(sorted_vids: List[Dict[str, Any]]) -> str:
    scores = [float(v.get("viral_score", 0)) for v in sorted_vids if v.get("viral_score") is not None]
    if len(scores) < 2:
        return "stable"
    slope = _linear_slope(scores)
    if slope > 0.3:
        return "rising"
    elif slope < -0.3:
        return "declining"
    return "stable"


def _scalable_formats(niche_videos: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    formats: List[Dict[str, Any]] = []
    for niche, vids in niche_videos.items():
        if len(vids) < 2:
            continue
        # Group by hook type within niche
        by_hook: Dict[str, List[float]] = defaultdict(list)
        for v in vids:
            ht = v.get("hook_type", "unknown")
            vs = v.get("viral_score")
            if vs is not None:
                by_hook[ht].append(float(vs))
        avgs = {h: _safe_mean(vals) for h, vals in by_hook.items() if vals}
        if not avgs:
            continue
        best_hook = max(avgs, key=avgs.__getitem__)
        formats.append({
            "niche": niche,
            "hook_style": best_hook,
            "avg_viral_score": round(avgs[best_hook], 1),
            "scalability": "high" if avgs[best_hook] >= 65 else ("medium" if avgs[best_hook] >= 45 else "low"),
        })
    formats.sort(key=lambda x: x["avg_viral_score"], reverse=True)
    return formats[:5]


def analyse(
    video_performances: List[Dict[str, Any]],
    platform: str,
    channel_id: str,
) -> NicheIntelligenceResult:
    p = platform.lower()
    insights: List[str] = []

    if not video_performances:
        return NicheIntelligenceResult(
            niches_detected=0,
            top_niches=[],
            saturated_niches=[],
            emerging_niches=[],
            scalable_formats=[],
            insights=["No video data available for niche intelligence."],
        )

    # Assign niches
    niche_videos: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for v in video_performances:
        niche = _classify_niche(v.get("title", ""))
        niche_videos[niche].append(v)

    # Build niche stats
    niche_data: List[NicheData] = []
    for niche, vids in niche_videos.items():
        sorted_vids = _sort_by_date(vids)
        scores = [float(v.get("viral_score", 0)) for v in vids if v.get("viral_score") is not None]
        avg_vs = _safe_mean(scores)
        trend  = _niche_trend(sorted_vids)
        niche_data.append(NicheData(
            niche=niche,
            avg_viral_score=round(avg_vs, 1),
            video_count=len(vids),
            trend=trend,
        ))

    niche_data.sort(key=lambda x: x.avg_viral_score, reverse=True)
    top_niches = niche_data[:5]

    # Saturated = high video count but declining or low viral score
    saturated = [
        nd.niche for nd in niche_data
        if nd.video_count >= 5 and (nd.trend == "declining" or nd.avg_viral_score < 35)
    ]

    # Emerging = rising trend even with small sample
    emerging = [
        nd.niche for nd in niche_data
        if nd.trend == "rising" and nd.video_count < 5
    ]

    scalable = _scalable_formats(niche_videos)

    # Insights
    insights.append(f"{len(niche_data)} niche(s) detected across {len(video_performances)} video(s).")
    if top_niches:
        insights.append(
            f"Top niche: '{top_niches[0].niche}' "
            f"({top_niches[0].avg_viral_score:.0f}/100 avg, {top_niches[0].trend})."
        )
    if saturated:
        insights.append(f"Saturated niche(s) to reduce: {', '.join(saturated[:3])}.")
    if emerging:
        insights.append(f"Emerging niche(s) to explore: {', '.join(emerging[:3])}.")

    logger.info(
        "[NicheIntelligence] channel=%s platform=%s niches=%d saturated=%d emerging=%d",
        channel_id, p, len(niche_data), len(saturated), len(emerging),
    )

    return NicheIntelligenceResult(
        niches_detected=len(niche_data),
        top_niches=top_niches,
        saturated_niches=saturated,
        emerging_niches=emerging,
        scalable_formats=scalable,
        insights=insights,
    )
