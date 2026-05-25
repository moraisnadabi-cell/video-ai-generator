"""
Hook Analyzer.

Heuristic detection of hook types from video metadata (title, description).
Correlates hook type with early retention metrics to produce pattern insights.

Hook taxonomy:
  question   — "Why does...", "What happens when...", "Are you..."
  number     — "5 ways...", "Top 10...", "3 secrets..."
  urgency    — "Stop doing this", "You need to know", "Right now"
  curiosity  — "Nobody knows this", "Hidden truth", "Secret method"
  emotional  — "Shocking", "Incredible", "This will change your life"
  challenge  — "I tried...", "30 day challenge", "Can I..."
  story      — "Story time", "The day I...", "This happened to me"
  educational— "How to...", "Tutorial", "Learn..."
  unknown    — default when no pattern matched
"""
from __future__ import annotations
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Hook patterns (ordered by specificity) ───────────────────────────────────

_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("number",      re.compile(r"^\d+\s|top\s*\d+|\d+\s+(ways|tips|secrets|reasons|steps|things|hacks)", re.I)),
    ("question",    re.compile(r"\?|^(why|how|what|when|where|who|are you|did you|can you|should you|is it|does)", re.I)),
    ("urgency",     re.compile(r"\b(stop|urgent|immediately|right now|today|must|warning|alert|danger|do this|don't do)\b", re.I)),
    ("curiosity",   re.compile(r"\b(nobody|no one|secret|hidden|unknown|they don't|won't believe|shocking truth|real reason)\b", re.I)),
    ("emotional",   re.compile(r"\b(shocking|incredible|amazing|devastating|heartbreaking|unbelievable|crazy|insane|mind.?blowing)\b", re.I)),
    ("challenge",   re.compile(r"\b(i tried|challenge|30.?day|tested|experiment|vs|versus)\b", re.I)),
    ("story",       re.compile(r"\b(story|storytime|this happened|the day i|how i|my experience|i was)\b", re.I)),
    ("educational", re.compile(r"\b(how to|tutorial|guide|learn|explained|step.by.step|beginners?|tips for)\b", re.I)),
]

# Expected early-retention impact per hook type (heuristic baseline)
_HOOK_BASELINE: Dict[str, float] = {
    "question":    75.0,   # Questions hold viewers waiting for the answer
    "number":      72.0,   # Lists set clear expectations
    "curiosity":   78.0,   # Curiosity gap is highly effective
    "urgency":     70.0,   # Urgency drives immediate attention
    "emotional":   68.0,   # Emotional hooks vary by execution
    "challenge":   65.0,   # Challenges appeal to specific audiences
    "story":       63.0,   # Story hooks are slower to pay off
    "educational": 60.0,   # Educational hooks have narrower audiences
    "unknown":     55.0,   # No detectable hook — baseline
}


# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class HookAnalysis:
    hook_types:        List[str]     # Detected hook type(s)
    primary_hook:      str           # Strongest detected hook
    expected_retention: float        # Expected early retention % (heuristic)
    actual_retention:  Optional[float]  # Measured early retention % (from curve)
    performance_delta: Optional[float]  # actual - expected (positive = outperforming)
    patterns_found:    List[str]     # Regex-matched evidence
    insights:          List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hook_types":         self.hook_types,
            "primary_hook":       self.primary_hook,
            "expected_retention": round(self.expected_retention, 1),
            "actual_retention":   round(self.actual_retention, 1) if self.actual_retention is not None else None,
            "performance_delta":  round(self.performance_delta, 1) if self.performance_delta is not None else None,
            "patterns_found":     self.patterns_found,
            "insights":           self.insights,
        }


# ── Core analysis ─────────────────────────────────────────────────────────────

def analyze(
    title: str,
    description: str = "",
    early_retention: Optional[float] = None,
) -> HookAnalysis:
    """
    Detect hook type from title/description and correlate with early retention.

    title:           Video title (primary signal)
    description:     Video description (secondary signal)
    early_retention: Measured retention at 15–30s from RetentionAnalysis
    """
    text = f"{title or ''} {description or ''}".strip()

    detected: List[str] = []
    evidence: List[str] = []

    for hook_type, pattern in _PATTERNS:
        match = pattern.search(text)
        if match and hook_type not in detected:
            detected.append(hook_type)
            evidence.append(f"{hook_type}: matched '{match.group(0).strip()}'")

    primary = detected[0] if detected else "unknown"
    expected = _HOOK_BASELINE.get(primary, _HOOK_BASELINE["unknown"])

    delta: Optional[float] = None
    if early_retention is not None:
        delta = early_retention - expected

    insights = _build_insights(
        hook_types=detected,
        primary=primary,
        expected=expected,
        actual=early_retention,
        delta=delta,
    )

    logger.debug(
        "[HookAnalyzer] title=%r primary=%s expected=%.1f actual=%s",
        title[:60], primary, expected,
        f"{early_retention:.1f}%" if early_retention is not None else "n/a",
    )

    return HookAnalysis(
        hook_types=detected or ["unknown"],
        primary_hook=primary,
        expected_retention=expected,
        actual_retention=early_retention,
        performance_delta=delta,
        patterns_found=evidence,
        insights=insights,
    )


# ── Insights builder ──────────────────────────────────────────────────────────

def _build_insights(
    hook_types: List[str],
    primary: str,
    expected: float,
    actual: Optional[float],
    delta: Optional[float],
) -> List[str]:
    out: List[str] = []

    if primary == "unknown":
        out.append("No identifiable hook detected in title/description. Adding a question, number, or curiosity hook may improve early retention.")
        return out

    hook_descriptions = {
        "question":    "Question hooks keep viewers watching for the answer.",
        "number":      "Number/list hooks set viewer expectations and reduce drop-off.",
        "curiosity":   "Curiosity-gap hooks are among the most effective retention drivers.",
        "urgency":     "Urgency hooks drive immediate attention but must deliver fast.",
        "emotional":   "Emotional hooks resonate strongly but depend on execution.",
        "challenge":   "Challenge hooks attract engaged niche audiences.",
        "story":       "Story hooks build connection but require a strong opening line.",
        "educational": "Educational hooks work best with specific, searchable titles.",
    }
    out.append(hook_descriptions.get(primary, "Hook detected."))

    if len(hook_types) > 1:
        out.append(f"Multiple hook types detected ({', '.join(hook_types)}) — layered approach can amplify effectiveness.")

    if delta is not None:
        if delta > 10:
            out.append(f"Hook is outperforming expectations by {delta:.1f}% — execution is matching the hook promise.")
        elif delta > 0:
            out.append(f"Hook is performing slightly above baseline (+{delta:.1f}%).")
        elif delta > -10:
            out.append(f"Hook is slightly underperforming baseline ({delta:.1f}%). Intro pacing may need tightening.")
        else:
            out.append(f"Hook is significantly underperforming baseline ({delta:.1f}%). The title promises more than the intro delivers.")

    return out
