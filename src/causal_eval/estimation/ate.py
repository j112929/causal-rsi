from typing import Any

import numpy as np
from scipy.stats import norm

from causal_eval.core.schemas import EffectEstimate
from causal_eval.estimation.confidence import bootstrap_effect


def estimate_ate(
    control: Any,
    treatment: Any,
    metric: str = "task_quality",
    design: str = "paired",
    clusters: Any = None,
    treatment_clusters: Any = None,
    confidence: float = 0.95,
    bootstrap_samples: int = 2000,
    seed: int = 0,
) -> EffectEstimate:
    if design not in {"paired", "independent"}:
        raise ValueError("Unknown experimental design")
    c, t = np.asarray(control, dtype=float), np.asarray(treatment, dtype=float)
    if c.ndim != 1 or t.ndim != 1 or min(len(c), len(t)) < 2:
        raise ValueError("Need at least two observations per arm")
    if not np.isfinite(c).all() or not np.isfinite(t).all():
        raise ValueError("Nonfinite observations")
    paired = design == "paired"
    if paired and len(c) != len(t):
        raise ValueError("Paired observations must be aligned")
    if clusters is not None and len(clusters) != len(c):
        raise ValueError("Control cluster labels do not align")
    if treatment_clusters is not None and len(treatment_clusters) != len(t):
        raise ValueError("Treatment cluster labels do not align")
    if not paired and (clusters is None) != (treatment_clusters is None):
        raise ValueError("Independent cluster design requires labels for both arms")
    nclusters = (
        len(set(clusters) | set(treatment_clusters if treatment_clusters is not None else []))
        if clusters is not None
        else min(len(c), len(t))
    )
    if (
        paired
        and treatment_clusters is not None
        and (clusters is None or list(treatment_clusters) != list(clusters))
    ):
        raise ValueError("Paired task cluster labels must align across arms")
    if (
        not paired
        and clusters is not None
        and min(len(set(clusters)), len(set(treatment_clusters))) < 2
    ):
        raise ValueError("Need at least two task clusters in each independent arm")
    if nclusters < 2:
        raise ValueError("One task cluster cannot estimate task-population uncertainty")
    se, low, high = bootstrap_effect(
        c, t, paired, clusters, treatment_clusters, bootstrap_samples, confidence, seed
    )
    effect = float(t.mean() - c.mean())
    p = float(2 * norm.sf(abs(effect / se))) if se else (1.0 if effect == 0 else 0.0)
    return EffectEstimate(
        metric=metric,
        estimator=f"{design}_cluster_bootstrap" if clusters is not None else f"{design}_bootstrap",
        control_mean=float(c.mean()),
        treatment_mean=float(t.mean()),
        effect=effect,
        standard_error=se,
        ci_lower=low,
        ci_upper=high,
        sample_size=len(c) if paired else len(c) + len(t),
        assumptions=[
            "Randomized assignment or controlled paired intervention",
            "Consistency and no interference between isolated runs",
            "Task clusters independent; sampled tasks define target population",
        ],
        diagnostics={
            "n_control": len(c),
            "n_treatment": len(t),
            "task_clusters": nclusters,
            "confidence": confidence,
            "bootstrap_samples": bootstrap_samples,
            "p_value_approx": p,
            "constant_effect": se == 0,
            "warnings": ["Few task clusters; uncertainty may be unreliable"]
            if nclusters < 20
            else [],
            "identification": "Requires experimental provenance; traces alone do not identify effects",
        },
    )
