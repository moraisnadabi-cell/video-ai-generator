"""
Attention Allocation Engine — dynamic strategic signal prioritization.

Scores and ranks incoming intelligence signals by urgency and leverage,
amplifies high-value signals, and suppresses low-value noise.

Design:
  - Pure function: no DB access
  - Signal weighting: composite urgency × leverage × confidence
  - Adaptive thresholds: adjust based on cognitive load
  - Noise suppression: signals below dynamic threshold are filtered
  - Explainable: each allocation decision includes reasoning
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Safety constants ──────────────────────────────────────────────────────────
_BASE_ATTENTION_THRESHOLD  = 0.35    # minimum attention score to surface a signal
_OVERLOAD_THRESHOLD_RAISE  = 0.15    # raise threshold by this much under cognitive overload
_MAX_FOCUSED_SIGNALS       = 8       # cap on high-attention signals surfaced
_AMPLIFICATION_MULTIPLIER  = 1.25    # boost for signals above focus threshold
_SUPPRESSION_MULTIPLIER    = 0.40    # dampen signals below threshold


@dataclass
class AttentionSignal:
    signal_id:       str
    source:          str        # which intelligence layer produced it
    signal_type:     str        # alert | opportunity | risk | drift | trend
    raw_score:       float      # original score (0–1)
    attention_score: float      # post-weighting score
    urgency:         str        # critical | high | medium | low
    amplified:       bool
    suppressed:      bool
    rationale:       str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "signal_id":       self.signal_id,
            "source":          self.source,
            "signal_type":     self.signal_type,
            "raw_score":       round(self.raw_score, 3),
            "attention_score": round(self.attention_score, 3),
            "urgency":         self.urgency,
            "amplified":       self.amplified,
            "suppressed":      self.suppressed,
            "rationale":       self.rationale,
        }


@dataclass
class AttentionAllocation:
    channel_id:       str
    platform:         str
    focused_signals:  List[AttentionSignal] = field(default_factory=list)
    suppressed_signals: List[AttentionSignal] = field(default_factory=list)
    attention_threshold: float = _BASE_ATTENTION_THRESHOLD
    cognitive_load:   float = 0.0
    top_signal_id:    Optional[str] = None
    top_signal_type:  Optional[str] = None
    noise_ratio:      float = 0.0    # fraction suppressed / total
    explanation:      str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "channel_id":         self.channel_id,
            "platform":           self.platform,
            "focused_signals":    [s.to_dict() for s in self.focused_signals],
            "suppressed_signals": [s.to_dict() for s in self.suppressed_signals],
            "attention_threshold": round(self.attention_threshold, 3),
            "cognitive_load":     round(self.cognitive_load, 3),
            "top_signal_id":      self.top_signal_id,
            "top_signal_type":    self.top_signal_type,
            "noise_ratio":        round(self.noise_ratio, 3),
            "explanation":        self.explanation,
        }


# ── Scoring ───────────────────────────────────────────────────────────────────

_URGENCY_WEIGHTS = {"critical": 1.0, "high": 0.75, "medium": 0.50, "low": 0.25}
_TYPE_WEIGHTS    = {
    "alert":       1.00,
    "risk":        0.90,
    "opportunity": 0.80,
    "drift":       0.70,
    "trend":       0.60,
}


def _attention_score(
    raw_score: float,
    urgency: str,
    signal_type: str,
    confidence: float,
) -> float:
    uw = _URGENCY_WEIGHTS.get(urgency, 0.50)
    tw = _TYPE_WEIGHTS.get(signal_type, 0.50)
    return min(raw_score * uw * tw * confidence, 1.0)


# ── Public API ─────────────────────────────────────────────────────────────────

def allocate(
    channel_id: str,
    platform: str,
    signals: List[Dict[str, Any]],
    cognitive_load: float = 0.0,
    context: Optional[Dict[str, Any]] = None,
) -> AttentionAllocation:
    """
    Score and rank signals; return focused vs suppressed split.
    Returns AttentionAllocation (pure, no DB writes).

    Each signal dict: {signal_id, source, signal_type, raw_score, urgency, confidence}
    """
    ctx = context or {}

    # Adaptive threshold: raise under load to reduce noise
    threshold = _BASE_ATTENTION_THRESHOLD
    if cognitive_load > 0.70:
        threshold += _OVERLOAD_THRESHOLD_RAISE
    threshold = min(threshold, 0.80)

    scored: List[AttentionSignal] = []
    for sig in signals:
        sid       = sig.get("signal_id", "unknown")
        source    = sig.get("source", "unknown")
        stype     = sig.get("signal_type", "alert")
        raw       = float(sig.get("raw_score", 0.5))
        urgency   = sig.get("urgency", "medium")
        confidence = float(sig.get("confidence", 0.60))

        attn = _attention_score(raw, urgency, stype, confidence)

        amplified  = attn >= threshold * 1.20
        suppressed = attn < threshold

        if amplified:
            attn = min(attn * _AMPLIFICATION_MULTIPLIER, 1.0)
            rationale = f"Amplified: score {attn:.2f} ≥ focus threshold × 1.2. {urgency} urgency {stype}."
        elif suppressed:
            attn = attn * _SUPPRESSION_MULTIPLIER
            rationale = f"Suppressed: score {attn:.2f} < threshold {threshold:.2f}. Noise filtered."
        else:
            rationale = f"In-band: score {attn:.2f} within attention window."

        scored.append(AttentionSignal(
            signal_id=sid,
            source=source,
            signal_type=stype,
            raw_score=raw,
            attention_score=attn,
            urgency=urgency,
            amplified=amplified,
            suppressed=suppressed,
            rationale=rationale,
        ))

    scored.sort(key=lambda s: s.attention_score, reverse=True)

    focused    = [s for s in scored if not s.suppressed][:_MAX_FOCUSED_SIGNALS]
    suppressed_list = [s for s in scored if s.suppressed]

    top = focused[0] if focused else None
    noise_ratio = len(suppressed_list) / len(scored) if scored else 0.0

    return AttentionAllocation(
        channel_id=channel_id,
        platform=platform,
        focused_signals=focused,
        suppressed_signals=suppressed_list,
        attention_threshold=threshold,
        cognitive_load=cognitive_load,
        top_signal_id=top.signal_id if top else None,
        top_signal_type=top.signal_type if top else None,
        noise_ratio=noise_ratio,
        explanation=(
            f"Attention: {len(focused)} focused, {len(suppressed_list)} suppressed "
            f"(noise ratio {noise_ratio:.0%}). "
            f"Threshold: {threshold:.2f} (load={cognitive_load:.0%}). "
            + (f"Top: {top.signal_id} ({top.signal_type})." if top else "No high-priority signals.")
        ),
    )
