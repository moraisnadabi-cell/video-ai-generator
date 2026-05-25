"""
Metrics Processor — derives computed metrics from raw platform data.

Pure functions: no I/O, no DB, no platform dependencies.
Designed for future ML pipeline compatibility.
"""
from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List


# ── Per-snapshot derived metrics ─────────────────────────────────────────────

def engagement_rate(views: int, likes: int, comments: int, shares: int) -> float:
    """(likes + comments + shares) / views * 100"""
    if not views:
        return 0.0
    return round((likes + comments + shares) / views * 100, 4)


def like_ratio(views: int, likes: int) -> float:
    if not views:
        return 0.0
    return round(likes / views * 100, 4)


def comment_ratio(views: int, comments: int) -> float:
    if not views:
        return 0.0
    return round(comments / views * 100, 4)


def share_ratio(views: int, shares: int) -> float:
    if not views:
        return 0.0
    return round(shares / views * 100, 4)


# ── Retention curve metrics ───────────────────────────────────────────────────

def retention_drop_rate(curve: List[Dict[str, Any]]) -> float:
    """Average percentual drop per data point across the retention curve."""
    if len(curve) < 2:
        return 0.0
    drops = [
        max(0.0, curve[i - 1].get("retention_percentage", 0) - curve[i].get("retention_percentage", 0))
        for i in range(1, len(curve))
    ]
    return round(sum(drops) / len(drops), 4) if drops else 0.0


def early_drop_rate(curve: List[Dict[str, Any]], threshold_second: int = 30) -> float:
    """Retention lost in the first `threshold_second` seconds."""
    if not curve:
        return 0.0
    start = curve[0].get("retention_percentage", 100.0)
    early = next(
        (p["retention_percentage"] for p in curve if p.get("timestamp_second", 0) >= threshold_second),
        start,
    )
    return round(max(0.0, start - early), 4)


# ── Time-series metrics (multi-snapshot) ─────────────────────────────────────

def view_velocity(snapshots: List[Dict[str, Any]]) -> float:
    """Average views gained per hour between the first and last snapshot."""
    if len(snapshots) < 2:
        return 0.0
    first, last = snapshots[0], snapshots[-1]
    view_delta = last.get("views", 0) - first.get("views", 0)
    t0: datetime = first["collected_at"]
    t1: datetime = last["collected_at"]
    hours = (t1 - t0).total_seconds() / 3600
    if hours <= 0:
        return 0.0
    return round(view_delta / hours, 4)


def growth_rate(old_value: float, new_value: float) -> float:
    """Percentage change between two values."""
    if not old_value:
        return 0.0
    return round((new_value - old_value) / old_value * 100, 4)


# ── Enrichment helper ─────────────────────────────────────────────────────────

def enrich(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Adds derived fields to a raw metrics dict in-place and returns it.
    Input keys: views, likes, comments, shares (all optional, default 0).
    Output adds: engagement_rate, like_ratio, comment_ratio, share_ratio.
    """
    v = int(raw.get("views",    0) or 0)
    l = int(raw.get("likes",    0) or 0)
    c = int(raw.get("comments", 0) or 0)
    s = int(raw.get("shares",   0) or 0)

    raw["engagement_rate"] = engagement_rate(v, l, c, s)
    raw["like_ratio"]      = like_ratio(v, l)
    raw["comment_ratio"]   = comment_ratio(v, c)
    raw["share_ratio"]     = share_ratio(v, s)
    return raw
