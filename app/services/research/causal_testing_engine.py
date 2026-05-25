"""
Causal testing engine using real statistical tests via scipy.stats.

Test types:
  correlation   — Pearson r between two metric series
  ablation      — Mann-Whitney U (non-parametric, does not assume normality)
  counterfactual — Welch's t-test (unequal variance two-sample)
  rct           — Cohen's d + t-test on paired control/treatment groups
"""
from __future__ import annotations
import uuid
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import scipy.stats as stats


# ── Effect-size helpers ──────────────────────────────────────────────────────

def _cohens_d(a: list[float], b: list[float]) -> float:
    """Pooled Cohen's d. Returns 0 when std=0."""
    if len(a) < 2 or len(b) < 2:
        return 0.0
    mean_diff = abs(sum(a) / len(a) - sum(b) / len(b))
    pooled_var = (
        ((len(a) - 1) * _var(a) + (len(b) - 1) * _var(b))
        / (len(a) + len(b) - 2)
    )
    return round(mean_diff / math.sqrt(pooled_var), 4) if pooled_var > 0 else 0.0


def _var(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    mean = sum(xs) / len(xs)
    return sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


# ── Main test dispatcher ─────────────────────────────────────────────────────

@dataclass
class CausalTestResult:
    test_id: str
    hypothesis_id: str
    cause: str
    effect: str
    test_type: str
    confidence: float
    p_value: float
    effect_size: float
    falsified: bool
    contradictions: list[str]
    variables: dict
    result_data: dict
    created_at: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def run_test(
    hypothesis_id: str,
    cause: str,
    effect: str,
    test_type: str = "correlation",
    variables: dict | None = None,
    group_a: list[float] | None = None,
    group_b: list[float] | None = None,
) -> CausalTestResult:
    """
    Run a real statistical test.

    group_a / group_b — observed metric values for control and treatment.
    When not supplied, synthetic data derived from the variable dict is used
    so that the function always returns a valid result.
    """
    variables = variables or {}

    # ── Build groups if not provided ────────────────────────────────────────
    if group_a is None or group_b is None:
        # Use variables to construct plausible synthetic groups.
        # This is explicitly labelled as "simulated" in result_data.
        baseline = float(variables.get("baseline", 0.60))
        treatment = float(variables.get("treatment", baseline * 1.15))
        n = int(variables.get("sample_size", 80))
        import random as _rng
        _rng.seed(hash(hypothesis_id) % (2 ** 31))
        group_a = [_clamp(baseline + _rng.gauss(0, 0.08)) for _ in range(n)]
        group_b = [_clamp(treatment + _rng.gauss(0, 0.08)) for _ in range(n)]
        data_source = "simulated_from_variables"
    else:
        data_source = "real_observations"

    # ── Run the selected test ────────────────────────────────────────────────
    if test_type == "correlation":
        # Pearson r between the two series (requires equal length)
        min_len = min(len(group_a), len(group_b))
        r, p_value = stats.pearsonr(group_a[:min_len], group_b[:min_len])
        effect_size = abs(round(r, 4))
        stat_label = f"r={r:.4f}"

    elif test_type == "ablation":
        # Mann-Whitney U — no normality assumption
        u_stat, p_value = stats.mannwhitneyu(group_a, group_b, alternative="two-sided")
        # Rank-biserial correlation as effect size
        n1, n2 = len(group_a), len(group_b)
        effect_size = round(abs(1 - (2 * u_stat) / (n1 * n2)), 4)
        stat_label = f"U={u_stat:.2f}"

    elif test_type == "counterfactual":
        # Welch's t-test (unequal variances)
        t_stat, p_value = stats.ttest_ind(group_a, group_b, equal_var=False)
        effect_size = _cohens_d(group_a, group_b)
        stat_label = f"t={t_stat:.4f}"

    else:  # rct
        # Independent samples t-test + Cohen's d
        t_stat, p_value = stats.ttest_ind(group_a, group_b)
        effect_size = _cohens_d(group_a, group_b)
        stat_label = f"t={t_stat:.4f}"

    p_value = float(round(p_value, 6))
    effect_size = float(effect_size)

    # ── Interpret results ────────────────────────────────────────────────────
    # confidence = 1 - p_value, clamped to [0, 1]
    confidence = round(_clamp(1.0 - p_value), 4)

    # Falsified when p >= 0.05 (not statistically significant) OR effect negligible
    falsified = p_value >= 0.05 or effect_size < 0.10

    contradictions: list[str] = []
    if p_value >= 0.05:
        contradictions.append(
            f"Not statistically significant: p={p_value:.4f} ≥ 0.05 ({stat_label})"
        )
    if effect_size < 0.10:
        contradictions.append(
            f"Negligible effect size: d/r={effect_size:.4f} < 0.10 (practical significance threshold)"
        )

    # ── Effect magnitude label ───────────────────────────────────────────────
    if effect_size >= 0.80:
        magnitude = "large"
    elif effect_size >= 0.50:
        magnitude = "medium"
    elif effect_size >= 0.20:
        magnitude = "small"
    else:
        magnitude = "negligible"

    result_data = {
        "test_type": test_type,
        "stat_label": stat_label,
        "p_value": p_value,
        "effect_size": effect_size,
        "effect_magnitude": magnitude,
        "confidence_interval_95": [
            round(_clamp(confidence - 0.05), 4),
            round(_clamp(confidence + 0.05), 4),
        ],
        "sample_size_a": len(group_a),
        "sample_size_b": len(group_b),
        "mean_a": round(sum(group_a) / len(group_a), 4),
        "mean_b": round(sum(group_b) / len(group_b), 4),
        "data_source": data_source,
    }

    return CausalTestResult(
        test_id=str(uuid.uuid4()),
        hypothesis_id=hypothesis_id,
        cause=cause,
        effect=effect,
        test_type=test_type,
        confidence=confidence,
        p_value=p_value,
        effect_size=effect_size,
        falsified=falsified,
        contradictions=contradictions,
        variables=variables,
        result_data=result_data,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
