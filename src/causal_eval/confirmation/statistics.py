from typing import Any

import numpy as np
from scipy.stats import t

METRICS = ("full_ate", "snapshot_ate", "effect_difference")


def interval(values: np.ndarray, bounds: tuple[float, float], confidence: float = 0.95) -> dict:
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    n = len(values)
    if n < 2:
        return {
            "available": False,
            "reason": "Fewer than two independent eligible questions",
            "n_questions": n,
        }
    mean = float(values.mean())
    se = float(values.std(ddof=1) / np.sqrt(n))
    # The fallback keeps zero-event samples from reporting a zero-width population CI.
    informative = min(
        int(np.count_nonzero(values)),
        int(np.count_nonzero((values > bounds[0]) & (values < bounds[1]))),
    )
    fallback = informative < 10 or se < 1e-14
    if fallback:
        half = (bounds[1] - bounds[0]) * float(np.sqrt(np.log(2 / (1 - confidence)) / (2 * n)))
        method = "bounded_hoeffding_fallback"
    else:
        half = float(t.ppf((1 + confidence) / 2, n - 1)) * se
        method = "cluster_t"
    return {
        "available": True,
        "estimate": mean,
        "se": se,
        "ci95": [max(bounds[0], mean - half), min(bounds[1], mean + half)],
        "n_questions": n,
        "method": method,
        "conservative_fallback": fallback,
        "claim": "pointwise pilot precision; no equivalence proof",
    }


def joint_analysis(
    full: np.ndarray,
    snapshot: np.ndarray,
    full_cost: np.ndarray,
    snapshot_cost: np.ndarray,
    comparable: bool = True,
    samples: int = 10000,
    seed: int = 20261208,
) -> dict[str, Any]:
    full, snapshot = np.asarray(full, float), np.asarray(snapshot, float)
    if full.ndim != 1 or snapshot.shape != full.shape or len(full) < 2:
        raise ValueError("Aligned independent question contrasts are required")
    n = len(full)
    rng = np.random.default_rng(seed)
    draws = rng.integers(n, size=(samples, n))
    result: dict[str, Any] = {
        "method": "hybrid_cluster_t",
        "unit": "question",
        "bootstrap_seed": seed,
        "bootstrap_samples": samples,
        "full_ate": interval(full, (-1, 1)),
        "snapshot_ate": interval(snapshot, (-1, 1)),
    }
    result["effect_difference"] = (
        interval(snapshot - full, (-2, 2))
        if comparable
        else {
            "available": False,
            "reason": "Pre-boundary populations or schedules are not comparable",
        }
    )
    result["joint_percentile_comparison"] = {}
    for name, values in zip(METRICS, [full, snapshot, snapshot - full], strict=True):
        if name == "effect_difference" and not comparable:
            continue
        # A shared question index draw preserves every method/prefix/branch covariance.
        eligible = np.isfinite(values)
        numerator = np.nan_to_num(values)[draws].sum(axis=1)
        denominator = eligible[draws].sum(axis=1)
        if not np.all(denominator > 0):
            result["joint_percentile_comparison"][name] = {
                "available": False,
                "reason": "Empty eligible bootstrap draw",
            }
            continue
        dist = numerator / denominator
        result["joint_percentile_comparison"][name] = {
            "estimate": float(np.nanmean(values)),
            "ci95": np.quantile(dist, [0.025, 0.975]).tolist(),
            "se": float(dist.std(ddof=1)),
            "method": "joint_question_percentile",
            "not_selected_primary": True,
        }
    c, treat = np.asarray(full_cost, float), np.asarray(snapshot_cost, float)
    if (
        c.shape != (n,)
        or treat.shape != (n,)
        or not np.isfinite(c).all()
        or not np.isfinite(treat).all()
        or np.any(c <= 0)
        or np.any(treat < 0)
    ):
        result["cost"] = {
            "available": False,
            "reason": "Finite aligned costs and positive reference costs required",
        }
        return result
    mean_c = float(c.mean())
    mean_t = float(treat.mean())
    ratio = mean_t / mean_c
    influence = (treat - ratio * c) / mean_c
    se = float(influence.std(ddof=1) / np.sqrt(n))
    q = float(t.ppf(0.975, n - 1))
    if se < 1e-14:
        result["cost"] = {
            "available": False,
            "ratio": ratio,
            "reference_total": float(c.sum()),
            "snapshot_total": float(treat.sum()),
            "reason": "Degenerate observed cost ratio; no population zero-width CI claim",
        }
        return result
    b_c = c[draws].mean(axis=1)
    b_t = treat[draws].mean(axis=1)
    delta = treat - c
    delta_se = float(delta.std(ddof=1) / np.sqrt(n))
    result["cost"] = {
        "available": True,
        "n_questions": n,
        "reference_total": float(c.sum()),
        "snapshot_total": float(treat.sum()),
        "mean_difference": float(delta.mean()),
        "difference_ci95": [float(delta.mean()) - q * delta_se, float(delta.mean()) + q * delta_se],
        "ratio": ratio,
        "ratio_ci95": [max(0, ratio - q * se), ratio + q * se],
        "bootstrap_difference_ci95": np.quantile(b_t - b_c, [0.025, 0.975]).tolist(),
        "bootstrap_ratio_ci95": np.quantile(b_t / b_c, [0.025, 0.975]).tolist(),
        "method": "paired_question_t_and_ratio_influence_t",
        "billing": "usage-priced estimate, not invoice",
        "cache_caveat": "Namespacing and order randomization do not guarantee disabled provider cache",
    }
    return result
